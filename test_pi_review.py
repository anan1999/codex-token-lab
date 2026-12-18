import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pi_review as review


class PiReviewTest(unittest.TestCase):
    def test_matched_schedule(self):
        rows = list(review.schedule())
        self.assertEqual(len(rows), 12)
        for v in review.VARIANTS:
            pair = [engine for _, variant, engine in rows if variant == v]
            self.assertEqual(pair[:2], pair[2:][::-1])
            self.assertEqual(set(pair[:2]), set(review.ENGINES))

    def test_format_and_wrong_answers_fail_without_erasing_counts(self):
        self.assertTrue(review.score(json.dumps(review.case.EXPECTED)))
        self.assertFalse(review.score('no'))
        self.assertFalse(review.score(json.dumps(dict(review.case.EXPECTED, retries=True))))
        self.assertFalse(review.score('{"x":0,"x":0}'))
        for usage in ({}, {"input_tokens": True, "output_tokens": 5}):
            with self.assertRaises(ValueError):
                review.check_usage(usage)

    def test_same_prompt_and_counters(self):
        usage = {"input_tokens": 7, "output_tokens": 1}
        events = [{"type": "item.completed", "item": {"type": "agent_message", "text": "{}"}},
                  {"type": "turn.completed", "usage": usage}]
        proc = subprocess.CompletedProcess([], 0, "\n".join(map(json.dumps, events)).encode())
        with patch("subprocess.run", return_value=proc) as native, patch.object(
                review.benchmark, "run_adapter", return_value=(0, usage, "{}", "")) as adapter:
            runs = [review.measure(engine, "Test", Path("."), {}, "inspect", 1) for engine in review.ENGINES]
        self.assertEqual(native.call_args.kwargs["input"].decode(), adapter.call_args.args[2])
        self.assertEqual(runs[0], runs[1])
        self.assertFalse(runs[0]["correct"])
        self.assertEqual(runs[0]["usage"], usage)

    def test_inconclusive_stops_once_and_never_persists_text(self):
        with TemporaryDirectory() as temp, patch.object(review, "preflight", return_value="fixture"), \
             patch.object(review, "measure", side_effect=ValueError("private")) as call:
            root = Path(temp) / "output"
            with self.assertRaises(SystemExit):
                review.record({"inspect": "private"}, root, {})
            self.assertEqual(call.call_count, 1)
            data = (root / "results.json").read_text()
            self.assertNotIn("private", data)
            self.assertIsNone(json.loads(data)[0]["correct"])
            with self.assertRaises(FileExistsError):
                review.record({}, root, {})

    def test_public_batch_rejects_drift_and_private_fields(self):
        import check_pi_review as audit
        rows = json.loads(audit.DATA.read_text(encoding="utf-8"))
        inputs = {variant: variant for variant in review.VARIANTS}
        for row in rows:
            row["prompt_sha256"] = review.case.digest(row["variant"])
        audit.validate(rows, inputs)
        for edit in (dict(final="private"), dict(synthetic=True), dict(harness="other"),
                     dict(prompt_sha256="a"*64), dict(usage={"input_tokens": 1, "output_tokens": False})):
            with self.assertRaises(ValueError):
                audit.validate([dict(rows[0], **edit), *rows[1:]], inputs)

    def test_decline_non_subscription_profile_before_launch(self):
        with patch("subprocess.run", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                review.preflight(dict(id="pi", synthetic=True))

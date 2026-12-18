"""Offline tests for the public skillctl history experiment."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import skill_review as review


class ReviewTests(unittest.TestCase):
    def test_every_arm_occupies_each_position_once(self):
        arms = {"snapshots", "inspect", "git-diff"}
        self.assertEqual(len(review.ORDER), 3)
        for group in (*review.ORDER, *zip(*review.ORDER)):
            self.assertEqual(set(group), arms)

    def test_review_must_identify_behavior_and_all_changes(self):
        expected = review.EXPECTED
        self.assertTrue(review.correct(dict(expected, verbs=expected["verbs"][::-1])))
        for key, value in (("verbs", expected["verbs"] + ["adopt"]),
                           ("modified", []), ("added", ["SKILL.md"]),
                           ("retries", 0), ("native_harness", True),
                           ("installs_immediately", True)):
            with self.subTest(key=key):
                self.assertFalse(review.correct({**expected, key: value}))

    def test_single_turn_only(self):
        answer = dict(type="item.completed", item=dict(type="agent_message",
                                                       text=json.dumps(review.EXPECTED)))
        usage = dict(type="turn.completed", usage=dict(input_tokens=150, output_tokens=25))
        encode = lambda *events: "\n".join(map(json.dumps, events))
        passed, counts = review.parse_events(encode(answer, usage))
        self.assertTrue(passed)
        self.assertIsNone(counts["cached_input_tokens"])
        for events in [(answer,), (answer, usage, usage), (answer, answer, usage),
                       (answer, dict(usage, usage={"input_tokens": 1})),
                       (answer, dict(usage, usage={"input_tokens": True, "output_tokens": 2})),
                       (dict(answer, item={"type": "command_execution"}), answer, usage)]:
            with self.assertRaises(ValueError):
                review.parse_events(encode(*events))

    def test_timeout_stops_without_retry_and_keeps_unknown(self):
        login = subprocess.CompletedProcess([], 0, b"Logged in using ChatGPT", b"")
        with TemporaryDirectory() as temp, patch.dict("os.environ", {}, clear=True), \
                patch("skill_review.subprocess.run",
                      side_effect=[login, subprocess.TimeoutExpired("codex", 90)]) as run:
            directory = Path(temp) / "batch"
            with self.assertRaises(SystemExit):
                review.run({"snapshots": "sample"}, directory)
            self.assertEqual(run.call_count, 2)  # Login check plus one model invocation.
            row, = json.loads((directory / "results.json").read_text())
            self.assertIsNone(row["correct"])
            self.assertEqual(row["usage"], {})
            self.assertEqual(row["exit_code"], 124)

    def test_api_overrides_block_live_mode(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": "example"}), \
                patch("skill_review.subprocess.run", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                review.run({}, Path("unused"))

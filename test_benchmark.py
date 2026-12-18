import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import benchmark as lab


class LabTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        settings = patch.multiple(lab, ROOT=self.root, RUNS=self.root / "runs")
        settings.start()
        self.addCleanup(settings.stop)

    def invoke(self, *args):
        buffer = io.StringIO()
        with patch("sys.argv", ["benchmark.py", *args]), contextlib.redirect_stdout(buffer):
            lab.main()
        return buffer.getvalue()

    def test_demo_is_local_and_filters_plan(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(dict(id="a"*32, task="private", skills=[
            dict(name="example", sha256="b"*64, role="private")])))
        with patch("subprocess.run", side_effect=AssertionError):
            output = self.invoke("--plan", str(plan), "--offline-demo")
        self.assertNotIn("private", output)
        self.assertEqual([plan], list(self.root.iterdir()))
        rows = json.loads(output)
        self.assertEqual(len({r["run_id"] for r in rows}), 4)
        self.assertTrue(all(r["synthetic"] and r["plan_id"] == "a"*32 for r in rows))
        self.assertEqual(rows[0]["skills"], [{"name": "example", "sha256": "b"*64}])

    def test_invalid_arguments_precede_calls(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(dict(id="a"*32, skills=[dict(name="example")])))
        with patch("subprocess.run", side_effect=AssertionError), contextlib.redirect_stderr(io.StringIO()):
            for args in (["--plan", str(plan)], ["--max-runs", "1"], ["--timeout", "0"],
                         ["--tasks", "session-resume", "--variants", "baseline"]):
                with self.assertRaises(SystemExit) as error:
                    self.invoke(*args)
                self.assertEqual(error.exception.code, 2)

    def test_timeouts_are_unknown_and_never_retried_or_overwritten(self):
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("codex", 1)) as run:
            for _ in range(2):
                self.invoke("--tasks", "log-triage", "--variants", "baseline", "--timeout", "1")
            self.assertEqual(run.call_count, 2)
        rows = json.loads((self.root / "results.json").read_text())
        self.assertEqual(len({r["batch_id"] for r in rows}), 2)
        for row in rows:
            self.assertIsNone(row["correct"])
            self.assertEqual(row["exit_code"], 124)
            self.assertFalse(row["synthetic"])
            self.assertTrue((self.root / "runs" / row["run_id"] / "result.json").exists())

    def adapter(self, **overrides):
        script = self.root / "fixture.py"
        script.write_text("""
import json, os, sys
job = json.load(sys.stdin.buffer)
assert job["kind"] == "benchmark" and job["schema"] == "agentctl.job.v1"
answer = dict(schema="agentctl.result.v1", status="completed", job_id=job["job_id"],
              harness=job["harness"], actual_model=job["model"], actual_effort=job["effort"],
              final="CHECKOUT_REGION line 1790")
answer.update(json.loads(sys.argv[1]))
with open(os.environ["AGENTCTL_RESULT_FILE"], "w") as output:
    json.dump(answer, output)
""", encoding="utf-8")
        cfg = self.root / "adapter.json"
        cfg.write_text(json.dumps(dict(schema="harness.adapter.v1", id="fixture", synthetic=True,
                                       capabilities=["benchmark", "tokens"],
                                       argv=[sys.executable, str(script), json.dumps(overrides)])))
        return ["--adapter", str(cfg), "--tasks", "log-triage", "--variants", "baseline"]

    def test_adapter_is_graded_locally_and_unknown_usage_stays_unknown(self):
        self.invoke(*self.adapter())
        self.invoke(*self.adapter(final="wrong", quality_passed=True, input_tokens=0))
        a, b = json.loads((self.root / "results.json").read_text())
        self.assertTrue(a["correct"] and a["synthetic"])
        self.assertEqual(a["harness"], "fixture")
        self.assertIsNone(a["usage"]["input_tokens"])
        self.assertFalse(b["correct"])
        self.assertEqual(b["usage"]["input_tokens"], 0)

    def test_paired_harness_budgets_and_distinct_runs(self):
        flags = self.adapter()
        other = self.root / "other.json"
        other.write_text(json.dumps(dict(json.loads(Path(flags[1]).read_text()), id="second")))
        flags += ["--against-adapter", str(other)]
        with patch("subprocess.run", side_effect=AssertionError), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.invoke(*flags, "--max-runs", "1")
        self.invoke(*flags, "--max-runs", "2")
        a, b = json.loads((self.root / "results.json").read_text())
        self.assertEqual(a["batch_id"], b["batch_id"])
        self.assertNotEqual(a["run_id"], b["run_id"])
        self.assertEqual([a["harness"], b["harness"]], ["fixture", "second"])

    def test_invalid_or_unmatched_evidence_never_passes(self):
        for fields in (dict(job_id="other"), dict(harness="other"), dict(actual_model=None),
                       dict(actual_effort="high"), dict(input_tokens=True), dict(status="failed")):
            with self.assertRaises(SystemExit) as error:
                self.invoke(*self.adapter(**fields))
            self.assertEqual(error.exception.code, 1)
        rows = json.loads((self.root / "results.json").read_text())
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r["exit_code"] and r["correct"] is None for r in rows))

    def test_plan_mismatch_and_prepare_never_execute(self):
        flags = self.adapter()
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(dict(id="a"*32, harness="different", skills=[])))
        with patch("subprocess.run", side_effect=AssertionError), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.invoke(*flags, "--plan", str(plan))
            with self.assertRaises(SystemExit):
                self.invoke(*flags, "--offline-demo")
            plan.write_text(json.dumps(dict(id="a"*32, harness="fixture", skills=[], synthetic=False)))
            with self.assertRaises(SystemExit):
                self.invoke(*flags, "--plan", str(plan))
            self.invoke(*flags, "--prepare-only")
        self.assertFalse((self.root / "results.json").exists())

    def test_preparation_preserves_prior_files(self):
        for _ in range(2):
            self.invoke("--prepare-only", "--tasks", "bugfix", "--variants", "baseline")
        self.assertEqual(len(list((self.root / "runs").iterdir())), 2)
        self.assertFalse((self.root / "results.json").exists())

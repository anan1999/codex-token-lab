import contextlib
import io
import json
from pathlib import Path
import subprocess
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

    def test_preparation_preserves_prior_files(self):
        for _ in range(2):
            self.invoke("--prepare-only", "--tasks", "bugfix", "--variants", "baseline")
        self.assertEqual(len(list((self.root / "runs").iterdir())), 2)
        self.assertFalse((self.root / "results.json").exists())

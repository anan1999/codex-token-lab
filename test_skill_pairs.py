import copy
import json
from pathlib import Path
import tempfile
import unittest

import skill_pairs as pairs


def sample():
    doc = dict(schema=pairs.SCHEMA, batch="a"*32, started_ms=1704067200000,
               runner="b"*64, source="codex-subscription", model="gpt-test", effort="low", cases=[])
    for i in range(2):
        c = dict(project="demo/repo", revision="e"*40, skill="test-skill", task="task-"+str(i),
                 skill_hash="f"*64, question=pairs.digest(i), rubric="c"*64, arms={})
        doc["cases"].append(c)
        for j, name in enumerate(pairs.ARMS):
            arm = dict(status="ok", checks=[True]*4, input_tokens=100-j*20,
                       output_tokens=5, cached_input_tokens=30, prompt=pairs.digest([i,j]))
            c["arms"][name] = arm
            arm["binding"] = pairs.binding(doc, c, name)
    return doc


class PairTests(unittest.TestCase):
    def test_helper_compares_with_control_without_recounting_calls(self):
        doc = sample()
        result = pairs.results(doc)
        a, b, direct = result["groups"]
        self.assertEqual((direct["variant"], direct["equal_quality_savings"]), ("helper_vs_skill", 40))
        self.assertEqual([a["saved_tokens"], b["saved_tokens"]], [40, 80])
        self.assertEqual((b["quality"], b["equal_quality_savings"]), ("unchanged", 80))
        self.assertEqual(result["measured_tokens"], 510)
        self.assertEqual(result["measured_calls"], 6)

    def test_single_regression_survives_higher_aggregate(self):
        doc = sample()
        doc["cases"][0]["arms"]["baseline"]["checks"] = [True, False, False, True]
        doc["cases"][1]["arms"]["skill"]["checks"][0] = False
        a, b, _ = pairs.results(doc)["groups"]
        self.assertGreater(a["score"], a["baseline_score"])
        self.assertEqual((a["quality"], a["regressions"]), ("regressed", ["task-1"]))
        self.assertIsNone(a["equal_quality_savings"])
        self.assertEqual(b["quality"], "improved")

    def test_partial_coverage_and_unknown_usage(self):
        doc = sample()
        for case in doc["cases"]:
            case["arms"]["skill"].update(status="timeout", checks=None, input_tokens=None,
                                          output_tokens=None, cached_input_tokens=None)
        g = pairs.results(doc)["groups"][0]
        self.assertEqual(g["quality"], "inconclusive")
        self.assertIsNone(g["saved_tokens"])
        self.assertEqual(len(g["incomplete"]), 2)
        doc["cases"][0]["arms"]["skill"]["input_tokens"] = 0
        with self.assertRaises(ValueError):
            pairs.validate(doc)

    def test_require_matching_case_model_and_counters(self):
        for field, bad in [("input_tokens", True), ("output_tokens", 0), ("checks", [1]*4),
                           ("prompt", "a"*64), ("cached_input_tokens", 101), ("raw", "secret")]:
            doc = sample()
            doc["cases"][0]["arms"]["baseline"][field] = bad
            with self.assertRaises(ValueError):
                pairs.validate(doc)
        for field in ("effort", "model", "runner", "source"):
            doc = sample()
            doc[field] = dict(effort="high", model="gpt-new", runner="d"*64, source="mock")[field]
            with self.assertRaises(ValueError):
                pairs.validate(doc)
        doc = sample()
        doc["cases"][1] = copy.deepcopy(doc["cases"][0])
        with self.assertRaises(ValueError):
            pairs.validate(doc)

    def test_invalid_file_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"data.json"
            path.write_text('{"batch":"x",' + json.dumps(sample())[1:])
            with self.assertRaises(ValueError):
                pairs.load(path)

    def test_reject_tool_use_and_multiple_turns(self):
        from paired_run import grade
        answer = json.dumps(dict(a="yes", b="no", c="A", d="B"))
        events = [dict(type="turn.started"), dict(type="item.completed",
                  item=dict(type="agent_message", text=answer)),
                  dict(type="turn.completed", usage=dict(input_tokens=80, output_tokens=10))]
        key = ["yes", "no", "A", "C"]
        stream = lambda rows: "\n".join(map(json.dumps, rows)).encode()
        self.assertEqual(grade(stream(events), key)["checks"], [True]*3+[False])
        with self.assertRaises(ValueError):
            grade(stream(events*2), key)
        with self.assertRaises(ValueError):
            grade(stream([dict(type="item.completed", item=dict(type="command_execution"))]+events), key)

    def test_failure_stops_without_retry_and_keeps_planned_rows(self):
        import paired_run
        from unittest.mock import patch
        doc = sample()
        calls = []
        for c in doc["cases"]:
            for name, arm in c["arms"].items():
                arm.update(status="unrun", checks=None, input_tokens=None, output_tokens=None, cached_input_tokens=None)
                calls.append((c["task"], name, arm, "prompt", []))
        with tempfile.TemporaryDirectory() as tmp, patch.object(paired_run, "measure", return_value={"status":"quota"}) as call:
            directory = Path(tmp)/"new"
            with self.assertRaises(SystemExit):
                paired_run.execute(doc, calls, directory, None)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(pairs.results(pairs.load(directory/"results.json"))["groups"][0]["quality"], "inconclusive")

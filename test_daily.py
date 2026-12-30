import json
from pathlib import Path
import tempfile
import unittest

from daily_report import load_report, validate


class TestDaily(unittest.TestCase):
    def setUp(self):
        self.row = dict(id="a"*64, via="hook", model="gpt-6-luna", level="standard",
                        project="demo/one", recommended=["safe-change"], state="stopped",
                        started_ms=100, elapsed_ms=10, input_tokens=None, output_tokens=None)
        self.doc = dict(schema="agentctl.daily.v1", harness="codex", projects=["demo/one"], turns=[self.row])

    def test_invalid_private_and_duplicate_evidence(self):
        for extra in [dict(prompt="private"), dict(elapsed_ms=True), dict(input_tokens=0),
                      dict(project="../evil"), dict(output_tokens=2), dict(state="passed"),
                      dict(recommended=["../../skill"]), dict(via="exec"), dict(model="arbitrary value")]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                validate(dict(self.doc, turns=[dict(self.row, **extra)]))
        with self.assertRaises(ValueError):
            validate(dict(self.doc, turns=[self.row, self.row]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"report.json"
            path.write_text('{"schema":"agentctl.daily.v1",' + json.dumps(self.doc)[1:])
            with self.assertRaises(ValueError):
                load_report(path)

    def test_missing_usage_and_incomplete_turns_remain_visible(self):
        from daily_audit import summarize
        self.assertIsNone(summarize(validate(self.doc))["projects"]["demo/one"]["reported_tokens"])
        self.doc["turns"].extend([
            dict(self.row, id="b"*64, via="exec", recommended=[], input_tokens=30, output_tokens=4),
            dict(self.row, id="c"*64, state="started", elapsed_ms=None),
            dict(self.row, id="d"*64, state="interrupted"),
        ])
        group = summarize(validate(self.doc))["projects"]["demo/one"]
        self.assertEqual((group["turns"], group["hook"], group["exec"]), (4, 3, 1))
        self.assertEqual((group["started"], group["stopped"], group["interrupted"]), (1, 2, 1))
        self.assertEqual((group["reported_tokens"], group["unmeasured_turns"]), (34, 3))

    def test_v4_evidence_requires_a_consistent_lifecycle(self):
        doc = self.desktop_doc()
        row = doc["turns"][0]
        row["desktop"]["status"] = "partial"
        row["state"] = "interrupted"
        with self.assertRaises(ValueError):
            validate(dict(doc, schema="agentctl.daily.v3"))
        doc["schema"] = "agentctl.daily.v4"
        validate(doc)
        row["state"] = "stopped"
        with self.assertRaises(ValueError):
            validate(doc)
        row["desktop"]["status"] = "reconciled"
        validate(doc)
        row["desktop"]["usage"] = None
        with self.assertRaises(ValueError):
            validate(doc)

    def test_partial_separate_from_reconciled_and_coverage(self):
        from daily_audit import summarize
        doc = self.desktop_doc()
        doc["schema"] = "agentctl.daily.v4"
        row = doc["turns"][0]
        row["desktop"]["status"] = "reconciled"
        doc["turns"].append(dict(row, id="b"*64, state="interrupted",
                                 desktop=dict(row["desktop"], status="partial")))
        group = summarize(validate(doc))["projects"]["demo/one"]
        self.assertEqual((group["partial_tokens"], group["reported_tokens"]), (107, 107))
        self.assertEqual((group["reconciled_turns"], group["completed_coverage_percent"]), (1, 100))

    def desktop_doc(self):
        sample = dict(status="verified", events=2, reads=["real-read"],
                      usage=dict(input_tokens=100, cached_input_tokens=80, output_tokens=7,
                                 reasoning_output_tokens=4, total_tokens=107))
        return dict(self.doc, schema="agentctl.daily.v2", turns=[dict(self.row, desktop=sample)])

    def test_desktop_validation(self):
        doc = self.desktop_doc()
        validate(doc)
        row = doc["turns"][0]
        for bad in [dict(reads=["../secret"]), dict(prompt="private"), dict(status="pending"),
                    dict(events=False), dict(events=0), dict(usage=None)]:
            with self.assertRaises(ValueError):
                validate(dict(doc, turns=[dict(row, desktop=dict(row["desktop"], **bad))]))
        for bad in [dict(total_tokens=187), dict(cached_input_tokens=101),
                    dict(output_tokens=False), dict(reasoning_output_tokens=8)]:
            sample = dict(row["desktop"], usage=dict(row["desktop"]["usage"], **bad))
            with self.assertRaises(ValueError):
                validate(dict(doc, turns=[dict(row, desktop=sample)]))
        with self.assertRaises(ValueError):
            validate(dict(doc, turns=[dict(row, input_tokens=100, output_tokens=7)]))
        with self.assertRaises(ValueError):
            validate(dict(doc, schema="agentctl.daily.v1"))

    def test_mixed_coverage_and_iso_week(self):
        from daily_audit import summarize
        doc = self.desktop_doc()
        row = doc["turns"][0]
        row.update(started_ms=1609459200000, via="desktop", level="unknown", recommended=[])
        pending = dict(row["desktop"], status="pending", usage=None)
        doc["turns"].extend([dict(row, id="b"*64, desktop=pending),
                             dict(self.row, id="c"*64, via="exec", recommended=[], input_tokens=13,
                                  output_tokens=1, started_ms=row["started_ms"])])
        report = summarize(validate(doc))
        group = report["projects"]["demo/one"]
        self.assertEqual(report["days_utc"]["2021-01-01"]["demo/one"], group)
        self.assertEqual(report["weeks_utc"]["2020-W53"]["demo/one"], group)
        self.assertEqual(group["reported_tokens"], 121)
        self.assertEqual(group["cache_percent"], 80)
        self.assertEqual(group["unmeasured_turns"], 1)
        self.assertEqual(group["desktop_status"], {"verified": 1, "pending": 1})

    def recovery(self):
        doc = self.desktop_doc()
        name = "project-" + "c"*24
        doc.update(schema="agentctl.daily.v3", projects=[name])
        row = doc["turns"][0]
        row.update(project=name, via="recovered", recommended=[], model=None, level="unknown")
        row["desktop"]["reads"] = []
        return doc

    def test_anonymous_and_recovered_contract(self):
        doc = validate(self.recovery())
        with self.assertRaises(ValueError):
            validate(dict(doc, schema="agentctl.daily.v2"))
        row = doc["turns"][0]
        for change in [dict(project="project-secret"), dict(project="project-"+"x"*24),
                       dict(recommended=["private-skill"]), dict(model="gpt-6"),
                       dict(desktop=dict(row["desktop"], reads=["secret"]))]:
            with self.assertRaises(ValueError):
                validate(dict(doc, turns=[dict(row, **change)]))

    def test_recovered_totals_are_a_subset(self):
        from daily_audit import summarize
        doc = self.recovery()
        row = doc["turns"][0]
        doc["turns"].append(dict(row, id="c"*64, desktop=dict(row["desktop"], status="missing", usage=None)))
        group, = summarize(validate(doc))["projects"].values()
        self.assertTrue(group["anonymous"])
        self.assertEqual(group["reported_tokens"], 107)
        self.assertEqual((group["recovered_verified"], group["recovered_tokens"]), (1, 107))
        self.assertEqual((group["unmeasured_turns"], group["recovered"], group["hook"]), (1, 2, 0))

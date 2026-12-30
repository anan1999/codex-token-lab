"""Offline evidence and integration checks. This file never starts an inference."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import paired_run
from skill_pairs import load, results


def verify(agent, skill, report):
    doc = load(report)
    plan, _ = paired_run.plan(agent, skill)
    for k in ("schema", "model", "effort", "source", "runner"):
        if doc[k] != plan[k]:
            raise ValueError("Different trial protocol")
    if len(doc["cases"]) != len(plan["cases"]):
        raise ValueError("Missing planned case")
    for row, expected in zip(doc["cases"], plan["cases"]):
        if (any(row[k] != v for k, v in expected.items() if k != "arms")
                or {k: a["prompt"] for k, a in row["arms"].items()} !=
                   {k: a["prompt"] for k, a in expected["arms"].items()}):
            raise ValueError("Changed task, skill or prompt")
    return results(doc)


def exercise(agent, skill, path):
    def run(*argv):
        return json.loads(subprocess.check_output([sys.executable, "-B", "-X", "utf8", *argv],
                                                  cwd=root, timeout=45))
    summary = results(load(path))
    with TemporaryDirectory() as folder:
        root = Path(folder)
        cli = [agent/"agentctl.py", "--home", root/"state", "--json", "daily"]
        for fresh in (True, False):
            result = run(*cli, "import-pairs", path)
            if result["imported"] is not fresh or result["evidence"] != summary:
                raise ValueError("Journal disagreement")
        week = run(*cli, "weekly", "--week", result["week"])["current"]
        if week["comparisons"] != [summary] or week["total"] is not None:
            raise ValueError("Trial usage leaked into normal usage")
        reader = run(skill/"skill_manage.py", "pairs", "--report", path)
        for g in reader["groups"]:
            del g["local_version"]
        if reader != summary:
            raise ValueError("Reader disagreement")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agentctl", type=Path)
    parser.add_argument("skillctl", type=Path)
    parser.add_argument("--report", type=Path, help="Check a trusted private batch against its exact inputs")
    args = parser.parse_args()
    agent, skill = args.agentctl.resolve(), args.skillctl.resolve()
    if args.report:
        path = args.report.resolve()
        verified = verify(agent, skill, path)
        if exercise(agent, skill, path) != verified:
            raise ValueError("Comparison mismatch")
        print(json.dumps(verified, indent=2))
    else:
        # Temporary contract fixture, never an empirical measurement.
        from test_skill_pairs import sample
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"fixture.json"
            path.write_text(json.dumps(sample()), encoding="utf8")
            exercise(agent, skill, path)
        print("Offline contract fixture passed. No model calls.")


if __name__ == "__main__":
    main()

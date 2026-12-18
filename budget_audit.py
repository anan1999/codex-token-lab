"""Audit protected dispatch receipts locally, without invoking a model."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from budget_report import ROUTES, validate
from harness_v1 import read_json


def audit(rows):
    seen = set()
    groups = {}
    periods = {}
    for raw in rows:
        row = validate(raw)
        if row["id"] in seen:
            raise ValueError("Duplicate dispatch")
        seen.add(row["id"])
        group = groups.setdefault(row["harness"], dict(source=ROUTES[row["harness"]],
                                  preview=0, stopped=0, completed=0, reserved_cents=0,
                                  reported_tokens=None, reasons={}))
        group[row["status"]] += 1
        group["reserved_cents"] += row["reserved_cents"]
        if row["status"] == "completed":
            group["reported_tokens"] = (group["reported_tokens"] or 0) + row["input_tokens"] + row["output_tokens"]
        elif row["status"] == "stopped":
            reasons = group["reasons"]
            reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
        if row["reserved_cents"]:
            periods.setdefault(row["expires_at"], []).append(row["remaining_cents"])
    for balances in periods.values():
        previous = 10000
        for amount in sorted(balances, reverse=True):
            if amount > previous - 3:
                raise ValueError("Conflicting reservations in one grant period")
            previous = amount
    if not seen:
        raise ValueError("Expected at least one dispatch")
    return dict(schema="token-lab.budget.v1", receipts=len(seen), harnesses=groups,
                stopped=any(g["stopped"] for g in groups.values()),
                scope="Reported tokens from completed calls only. Holds are not charges. No quality verdict.")


def exercise(agentctl, skillctl):
    """Only invoke the two supplied trusted checkouts with isolated, unfunded state."""
    def call(script, *args, code=0):
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", script, *args],
                           timeout=30, capture_output=True, cwd=root)
        if p.returncode != code:
            raise ValueError("Unexpected exit from " + script.name)
        return json.loads(p.stdout)

    agent = agentctl.resolve() / "agentctl.py"
    skill = skillctl.resolve() / "skill_manage.py"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        task = root / "task.txt"
        task.write_text("Summarize the supplied paragraph.", encoding="utf-8")
        args = ["--home", root / "home", "auto", "--task-file", task]
        planned = call(agent, *args)
        blocked = call(agent, *args, "--text-only", "--execute", "--answer", root / "answer", code=1)
        path = root / "receipt.json"
        path.write_text(json.dumps(blocked), encoding="utf-8")
        check = call(skill, "budget", "--receipt", path, code=1)
        result = audit([planned, blocked])
        if (planned["harness"] != "codex" or planned["status"] != "preview"
                or blocked["reason"] != "grant_unknown" or (root / "answer").exists()
                or check["dispatch_id"] != blocked["id"] or check["reason"] != blocked["reason"]
                or check["ok"] is not False or not result["stopped"]):
            raise ValueError("Integration did not stop as expected")
        return dict(offline_check="passed", report=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path, nargs="*")
    parser.add_argument("--exercise", nargs=2, type=Path, metavar=("AGENTCTL", "SKILLCTL"))
    args = parser.parse_args()
    try:
        if args.exercise and args.receipts:
            parser.error("Choose --exercise or receipt paths")
        result = exercise(*args.exercise) if args.exercise else audit(read_json(p) for p in args.receipts)
    except (OSError, ValueError, KeyError, RecursionError, subprocess.TimeoutExpired) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return int(result.get("stopped", False))


if __name__ == "__main__":
    sys.exit(main())

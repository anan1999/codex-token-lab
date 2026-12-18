"""Offline audit of this published batch using pinned, trusted local checkouts."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from published_runner import published_source
import skill_review as case

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "cases" / "skillctl-review"
DATA = FOLDER / "runs.json"
AGENT = "7290269ab73f862ceb89116bca7b79fc7f3d2784"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(rows, prompts):
    schedule = [(n, v) for n, order in enumerate(case.ORDER, 1) for v in order]
    require(len(rows) == len(schedule), "Incomplete batch")
    fingerprint = case.digest(published_source(case))
    batch = rows[0]["batch_id"]
    require(re.fullmatch("[0-9a-f]{32}", batch), "Invalid batch")
    for row, (n, variant) in zip(rows, schedule):
        expected = dict(schema="codex-token-lab.result.v1", batch_id=batch, task=case.TASK,
                        variant=variant, repeat=n, model=case.MODEL, effort="low",
                        synthetic=False, plan_id=None, skills=[], benchmark_sha256=fingerprint,
                        prompt_sha256=case.digest(prompts[variant]),
                        run_id=f"{batch}__{case.TASK}__{variant}__{n}", exit_code=0, correct=True)
        require(set(row) == set(expected) | {"usage", "elapsed_seconds"}, "Unexpected record fields")
        require(all(type(row[k]) is type(v) and row[k] == v for k, v in expected.items()),
                f"Unexpected metadata or review result for {variant} repeat {n}")
        seconds = row["elapsed_seconds"]
        require(type(seconds) in (int, float) and 0 <= seconds < float("inf"), "Invalid duration")
        usage = row["usage"]
        require(set(usage) == set(case.FIELDS) and
                all(type(n) is int and n >= 0 for n in usage.values()), "Invalid token counts")
        require(usage["input_tokens"] >= usage["cached_input_tokens"] and
                usage["output_tokens"] >= usage["reasoning_output_tokens"], "Invalid subset")


def check_report(rows, agent):
    require(case.git(agent, "rev-parse", "HEAD").decode().strip() == AGENT
            and not case.git(agent, "status", "--porcelain"), "Use a clean agentctl v0.5.0 clone")
    totals = {}
    for name in case.ORDER[0]:
        usage = [row["usage"] for row in rows if row["variant"] == name]
        totals[name] = tuple(sum(u[key] for u in usage) for key in case.FIELDS)
    report = (FOLDER / "README.md").read_text(encoding="utf-8")
    for name, (inputs, cached, outputs, reasoning) in totals.items():
        line = f"| {name} | 3/3 | {inputs:,} | {cached:,} | {outputs:,} | {inputs+outputs:,} |"
        require(line in report, f"Stale totals for {name}")
    with TemporaryDirectory() as home:
        for a, b in (("snapshots", "inspect"), ("snapshots", "git-diff"), ("git-diff", "inspect")):
            result = json.loads(subprocess.check_output([
                sys.executable, "-B", "-X", "utf8", agent / "agentctl.py", "--home", home,
                "--json", "compare", DATA, "--token-lab", "--task", case.TASK, "--baseline", a,
                "--candidate", b, "--min-pairs", "3", "--max-regressions", "0"], timeout=30))
            metrics = result["token_lab"]["input_tokens"]
            delta = totals[a][0] - totals[b][0]
            pct = 100 * delta / totals[a][0]
            require(result["paired_counts"]["both_pass"] == 3 and metrics["comparable_pairs"] == 3
                    and metrics["change_percent"] == round(-pct, 2), "Comparison mismatch")
            line = f"| {a} → {b} | {delta:,} | {delta/3:,.0f} | {pct:.2f}% |"
            require(line in report, f"Stale comparison for {a} and {b}")
            print(line)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skillctl", type=Path)
    parser.add_argument("agentctl", type=Path)
    args = parser.parse_args()
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    validate(rows, case.inputs(args.skillctl))
    check_report(rows, args.agentctl.resolve())

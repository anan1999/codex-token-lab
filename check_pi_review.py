"""Audit a fixed public batch. Uses no model or authentication."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from published_runner import published_source
import pi_review as run
import skill_review as case

AGENT = "68afc055e5fce110fa386517870b667f834fef49"
ROOT = Path(__file__).resolve().parent / "cases/pi-codex-review"
DATA = ROOT / "runs.json"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(rows, prompts):
    schedule = list(run.schedule())
    require(isinstance(rows, list) and len(rows) == len(schedule), "Incomplete batch")
    batch = rows[0]["batch_id"]
    require(re.fullmatch("[a-f0-9]{32}", batch), "Invalid batch ID")
    for row, (repeat, variant, engine) in zip(rows, schedule):
        expected = dict(schema="codex-token-lab.result.v1", task=case.TASK, batch_id=batch,
                        run_id=f"{batch}__{case.TASK}__{variant}__{repeat}__{engine}",
                        benchmark_sha256=case.digest(published_source(run)), prompt_sha256=case.digest(prompts[variant]),
                        harness=engine, repeat=repeat, variant=variant, model=run.MODEL, effort=run.EFFORT,
                        plan_id=None, skills=[], synthetic=False, exit_code=0, correct=True)
        require(set(row) == set(expected) | {"elapsed_seconds", "usage"}, "Unexpected public fields")
        require(all(type(row[k]) is type(v) and row[k] == v for k, v in expected.items()),
                "Changed schedule, fingerprint, verdict or conditions")
        require(type(row["elapsed_seconds"]) in (int, float) and math.isfinite(row["elapsed_seconds"])
                and row["elapsed_seconds"] >= 0, "Invalid timing")
        require(run.check_usage(row["usage"]) == row["usage"], "Unexpected token fields")


def totals(rows, variant, engine):
    selected = [r["usage"] for r in rows if r["harness"] == engine and variant in ("all", r["variant"])]
    inputs = sum(u["input_tokens"] for u in selected)
    return inputs, inputs + sum(u["output_tokens"] for u in selected)


def report(rows, agent):
    require(case.git(agent, "rev-parse", "HEAD").decode().strip() == AGENT
            and not case.git(agent, "status", "--porcelain"), "Use the pinned clean agentctl checkout")
    article = (ROOT / "README.md").read_text(encoding="utf-8")
    for variant in (*run.VARIANTS, "all"):
        x, total_x = totals(rows, variant, "codex")
        y, total_y = totals(rows, variant, "pi")
        delta = 100*(y-x)/x
        change = 100*(total_y-total_x)/total_x
        line = (f"| {variant} | {x:,} | {y:,} | {delta:.2f}% | "
                f"{total_x:,} | {total_y:,} | {change:.2f}% |")
        require(line in article, "Stale article table")
        print(line)
        if variant == "all":
            require(f"{total_x-total_y:,} tokens ({-change:.2f}%)" in article, "Stale headline")
            continue
        with TemporaryDirectory() as home:
            result = json.loads(subprocess.check_output([
                sys.executable, "-B", "-X", "utf8", agent / "agentctl.py", "--home", home, "--json",
                "compare", DATA, "--token-lab", "--task", case.TASK, "--harness-variant", variant,
                "--baseline", "codex", "--candidate", "pi", "--min-pairs", "2", "--max-regressions", "0"
            ], timeout=30))
        require(result["paired_counts"]["both_pass"] == 2 and
                result["token_lab"]["input_tokens"] == {"comparable_pairs": 2, "change_percent": round(delta, 2)},
                "agentctl comparison disagrees")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skillctl", type=Path)
    parser.add_argument("agentctl", type=Path)
    opts = parser.parse_args()
    records = json.loads(DATA.read_text(encoding="utf-8"))
    validate(records, run.prompts(opts.skillctl))
    report(records, opts.agentctl)

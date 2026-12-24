"""Summarize native Codex lifecycle evidence separately from scored benchmarks."""
import argparse
import json
from pathlib import Path

from daily_report import load_report


def summarize(doc):
    projects = {}
    for turn in doc["turns"]:
        group = projects.setdefault(turn["project"], dict(
            turns=0, hook=0, exec=0, started=0, stopped=0, interrupted=0,
            measured_turns=0, reported_tokens=None, elapsed_ms=None))
        group["turns"] += 1
        group[turn["via"]] += 1
        group[turn["state"]] += 1
        if turn["input_tokens"] is not None:
            group["measured_turns"] += 1
            group["reported_tokens"] = (group["reported_tokens"] or 0) + turn["input_tokens"] + turn["output_tokens"]
        if turn["elapsed_ms"] is not None:
            group["elapsed_ms"] = (group["elapsed_ms"] or 0) + turn["elapsed_ms"]
    for row in projects.values():
        row["unmeasured_turns"] = row["turns"] - row["measured_turns"]
    return dict(schema="token-lab.daily.v1", projects=projects,
                scope="Elapsed time sums observed durations. Tokens cover measured turns only. Stop is not a pass.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        result = summarize(load_report(args.report))
    except (OSError, ValueError, RecursionError):
        parser.error("Invalid or unavailable daily report")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

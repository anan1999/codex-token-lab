"""Summarize Desktop and CLI evidence without storing prompts or guessing cost."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from daily_report import load_report


def add(group, name, n):
    group[name] = (group.get(name) or 0) + n


def accumulate(groups, key, turn):
    group = groups.setdefault(key, dict(
        turns=0, hook=0, exec=0, desktop=0, recovered=0, anonymous="/" not in turn["project"],
        recovered_tokens=None, recovered_verified=0, started=0, stopped=0, interrupted=0,
        reconciled_turns=0, partial_turns=0, partial_tokens=None, completed_coverage_percent=None,
        measured_turns=0, unmeasured_turns=0, reported_tokens=None, elapsed_ms=None,
        input_tokens=None, output_tokens=None, cached_input_tokens=None, reasoning_output_tokens=None,
        desktop_status={}, detailed_turns=0, detailed_input_tokens=None, cache_percent=None))
    for field in ("turns", turn["via"], turn["state"]):
        add(group, field, 1)
    if turn["elapsed_ms"] is not None:
        add(group, "elapsed_ms", turn["elapsed_ms"])
    sample = turn.get("desktop")
    if sample:
        add(group["desktop_status"], sample["status"], 1)
        if sample["status"] == "partial":
            add(group, "partial_turns", 1)
            add(group, "partial_tokens", sample["usage"]["total_tokens"])
            return
        if sample["status"] == "reconciled":
            add(group, "reconciled_turns", 1)
        counts = sample["usage"]
    else:
        counts = turn if turn["input_tokens"] is not None else None
    if group["stopped"]:
        measured = group["measured_turns"] + int(counts is not None)
        group["completed_coverage_percent"] = round(100 * measured / group["stopped"], 2)
    if counts is None:
        add(group, "unmeasured_turns", 1)
        return
    add(group, "measured_turns", 1)
    for name in ("input_tokens", "output_tokens"):
        add(group, name, counts[name])
        add(group, "reported_tokens", counts[name])
    if turn["via"] == "recovered":
        add(group, "recovered_verified", 1)
        add(group, "recovered_tokens", counts["total_tokens"])
    if sample:
        add(group, "detailed_turns", 1)
        add(group, "detailed_input_tokens", counts["input_tokens"])
        for name in ("cached_input_tokens", "reasoning_output_tokens"):
            add(group, name, counts[name])
        if group["detailed_input_tokens"]:
            group["cache_percent"] = round(100 * group["cached_input_tokens"] / group["detailed_input_tokens"], 2)


def summarize(doc):
    projects, days, weeks = {}, {}, {}
    for turn in doc["turns"]:
        project = turn["project"]
        seconds = turn["started_ms"] // 1000
        if seconds > 253402300799:
            raise ValueError("Timestamp outside calendar range")
        date = datetime.fromtimestamp(seconds, timezone.utc).date()
        year, week, _ = date.isocalendar()
        accumulate(projects, project, turn)
        accumulate(days.setdefault(date.isoformat(), {}), project, turn)
        accumulate(weeks.setdefault(f"{year}-W{week:02d}", {}), project, turn)
    return dict(schema="token-lab.daily.v1", projects=projects, days_utc=days, weeks_utc=weeks,
                scope="Sampled turns by UTC start. Cached and reasoning counts are subsets for detailed turns. "
                      "Recovered totals are included once. Partial usage is separate. Missing usage is unknown. Stop is not a pass. Durations can overlap.")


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

"""Pinned, subscription-only comparison of full Python files and selected definitions."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import paired_run as paired

SOURCES = {
    "agentctl": ("818fb69378dbcda01e11837adce17569936ce193", "agentctl_data/budget.py"),
    "skillctl": ("2958503eb2985b3917737f62db2670197a3e3664", "skill_quality.py"),
    "codex-token-lab": ("33767fbca14f8cd62da40400eeefdcdfb8ed8440", "paired_run.py"),
}
CASES = [
    ("agentctl", "reason", """Return the exact reason codes for these separate conditions (earlier checks pass).
a. state is None
b. expiry deadline reached
c. remaining below the required minimum
d. armed is false""", ["grant_unknown", "grant_expired", "insufficient_grant", "confirmation_used"]),
    ("agentctl", "route", """a. Which exact choice string is used if text_only is false?
b. What is the inclusive review size limit in bytes?
c. Which exact choice string is used for eligible text-only review?
d. Which exact catalog schema is checked?""", ["codex", "8192", "openai-responses", "skillctl.catalog.v1"]),
    ("skillctl", "strict_equal", """Give yes or no for each equality result.
a. True and 1
b. [False] and [0]
c. None and None
d. {"x": [1]} and {"x": [1,2]}""", ["no", "no", "yes", "no"]),
    ("skillctl", "_answer", """Assume the text field is a recognized key. Pick the exact return values.
a. text holds blocks with text A and B (AB, A B, A)
b. an empty item (None, empty, error)
c. text holds a dictionary containing text C (C, None, error)
d. text holds a numeric zero (0, None, error)""", ["AB", "None", "C", "0"]),
    ("codex-token-lab", "grade", """a. Maximum message size in bytes?
b. Maximum string length per field?
c. What event type ends the measured turn?
d. Which exact optional cached-input usage key is read?""", ["2048", "96", "turn.completed", "cached_input_tokens"]),
    ("codex-token-lab", "execute", """a. What exact final results filename is written?
b. What exact temporary filename precedes replacement?
c. What status is assigned on subprocess.TimeoutExpired?
d. How many automatic retries after a failed measurement?""", ["results.json", "results.tmp", "timeout", "0"]),
]


def plan(roots, focus):
    cases = []
    for i, (project, symbol, question, key) in enumerate(CASES):
        revision, path = SOURCES[project]
        text = subprocess.check_output(["git", "-C", roots[project], "show", revision+":"+path],
                                       timeout=15).decode("utf8")
        excerpt = focus(text, symbols=[symbol])
        prefix = paired.GUIDE + f"\nRead {path}, definition {symbol}.\n{question}\n\nSource:\n"
        prompts = {"full": prefix+text, "focused": prefix+excerpt["text"]}
        order = ["full", "focused"] if not i % 2 else ["focused", "full"]
        meta = dict(project=project, revision=revision, symbol=symbol, source=excerpt["sha256"],
                    prompts={k: paired.digest(v) for k, v in prompts.items()}, rubric=paired.digest(key),
                    order=order)
        cases.append((meta, prompts, key))
    if len(cases) != 6:
        raise ValueError("Expected six cases")
    return cases


def run(cases, output, provider):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    deadline = time.monotonic() + 1200
    doc = dict(schema="token-lab.context.v1", model=paired.MODEL, effort="low",
               protocol=paired.digest([Path(__file__).read_text(encoding="utf8"),
                                       Path(paired.__file__).read_text(encoding="utf8")]),
               cases=[dict(meta, arms={}) for meta, _, _ in cases])

    def save():
        tmp = output/"results.tmp"
        tmp.write_text(json.dumps(doc, indent=2), encoding="utf8")
        tmp.replace(output/"results.json")

    save()
    for row, (_, prompts, key) in zip(doc["cases"], cases):
        for arm in row["order"]:
            try:
                data = (paired.measure(provider, prompts[arm], key, deadline)
                        if time.monotonic() + 16 < deadline else dict(status="timeout"))
                if data["status"] == "ok":
                    counters(data)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError,
                    subprocess.TimeoutExpired, provider.Stopped):
                data = dict(status="invalid")
            row["arms"][arm] = data
            save()
            print(row["project"], row["symbol"], arm, data, flush=True)
            if data["status"] != "ok":
                raise SystemExit("Stopped without retry. Missing data is unknown.")
    return doc


def counters(data):
    checks = data["checks"]
    used, cached, out = [data[k] for k in ("input_tokens", "cached_input_tokens", "output_tokens")]
    if (data["status"] != "ok" or not isinstance(checks, list) or len(checks) != 4
            or not all(type(x) is bool for x in checks)
            or not all(type(x) is int and 0 <= x < 2**53 for x in (used, cached, out))
            or not used or not out or cached > used):
        raise ValueError("Invalid or missing counters")
    return [used+out, used-cached, cached, out, sum(checks)]


def summarize(doc, cases):
    expected = paired.digest([Path(__file__).read_text(encoding="utf8"),
                              Path(paired.__file__).read_text(encoding="utf8")])
    if (doc["schema"] != "token-lab.context.v1" or doc["model"] != paired.MODEL or doc["effort"] != "low"
            or doc["protocol"] != expected or len(doc["cases"]) != len(cases)):
        raise ValueError("Protocol mismatch")
    rows = []
    for row, (meta, _, _) in zip(doc["cases"], cases):
        if {k: v for k, v in row.items() if k != "arms"} != meta or set(row["arms"]) != {"full", "focused"}:
            raise ValueError("Case mismatch or incomplete run")
        a, b = row["arms"]["full"], row["arms"]["focused"]
        left, right = counters(a), counters(b)
        rows.append(dict(project=row["project"], symbol=row["symbol"], full=left, focused=right,
                         lost=[i+1 for i, v in enumerate(a["checks"]) if v and not b["checks"][i]],
                         saved=left[0]-right[0]))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", type=Path)
    parser.add_argument("skill", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", type=Path)
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    roots = dict(zip(SOURCES, [args.agent.resolve(), args.skill.resolve(), Path(__file__).resolve().parent]))
    sys.path.insert(0, str(roots["agentctl"]))
    from agentctl_data.context_engine import focus
    cases = plan(roots, focus)
    if args.live:
        from agentctl_data import budget, providers
        home = Path(os.environ.get("AGENTCTL_HOME") or Path.home()/".config"/"agentctl")
        dest = args.live.resolve()
        if any(dest.is_relative_to(root) for root in roots.values()):
            raise ValueError("Choose private output outside the three repositories")
        with budget.lock(home):
            budget.load(home)
            if not budget.protected(home):
                raise ValueError("Protect this agent home first")
            doc = run(cases, dest, providers)
    elif args.verify:
        doc = json.loads(args.verify.read_text(encoding="utf8"))
    else:
        print([(m["symbol"], len(p["full"]), len(p["focused"])) for m, p, _ in cases])
        return
    print(json.dumps(summarize(doc, cases)))


if __name__ == "__main__":
    main()

"""Reproducible Codex context benchmark. Standard library only."""

from __future__ import annotations

import argparse
import os
from tempfile import TemporaryDirectory

import harness_v1 as protocol
import json
import re
import hashlib
from uuid import uuid4
import subprocess
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
VARIANTS = ("baseline", "lean-agents", "broad-skill", "targeted-skill", "quiet-test-skill", "full-history", "handoff-file")
TASKS = ("bugfix", "log-triage", "noisy-tests", "session-resume")

LEAN_AGENTS = """# Project instructions

- Start with a narrow search of likely files and tests. Expand only if needed.
- Exclude generated and vendor files from normal searches.
- For large logs, locate errors first and read a small window around the first relevant error.
- Verify code changes with the smallest relevant test command.
"""

BROAD_SKILL = """---
name: token-efficient-workflow
description: Always use this skill for every repository task to reduce context and tool output.
---

# Token efficient workflow

Classify the request as simple, standard, or deep. Identify likely owners, search there first,
then read small relevant sections. Avoid generated files and broad scans. Limit log excerpts to
the first relevant error and surrounding lines. Summarize large tool results. After an edit,
run the smallest relevant test. Keep the final answer concise and state verification.
"""

BROAD_AGENTS = """# Project instructions

For every task, read `.agents/skills/token-efficient-workflow/SKILL.md` and follow it.
"""

TARGETED_AGENTS = """# Project instructions

- For code changes, use the `focused-code-change` skill.
- For diagnosis of a large log, use the `first-error-triage` skill.
"""

CODE_SKILL = """---
name: focused-code-change
description: Use when changing code in this repository and selecting a relevant test.
---

# Focused code change

Search for the named behavior in source and tests. Read the matching file sections, make a
minimal change, and run the relevant test module. Expand only if the first evidence is unclear.
"""

LOG_SKILL = """---
name: first-error-triage
description: Use when diagnosing a failure from a large log in this repository.
---

# First error triage

Run `python tools/first_error.py logs/service.log`. Use its bounded output to identify the
first actionable error and cite the line. Inspect more log lines only if the excerpt is
insufficient. Do not change source code for a diagnosis-only request.
"""

FIRST_ERROR = """from pathlib import Path

path = Path('logs/service.log')
lines = path.read_text(encoding='utf-8').splitlines()
hits = [i for i, line in enumerate(lines) if 'ERROR' in line or 'Traceback' in line]
if not hits:
    print('No ERROR or Traceback found')
else:
    i = hits[0]
    for n in range(max(0, i - 3), min(len(lines), i + 8)):
        print(f'{n + 1}: {lines[n]}')
"""

QUIET_AGENTS = """# Project instructions

When running a test that prints many lines, read `.agents/skills/quiet-test-runner/SKILL.md`.
"""

QUIET_SKILL = """---
name: quiet-test-runner
description: Use when a relevant test prints hundreds of routine lines.
---

# Quiet test runner

Run the test via `python .agents/skills/quiet-test-runner/scripts/quiet_test.py -- <command>`.
The helper returns the same exit code. On failure it prints only the last 35 output lines;
on success it prints a short PASS line. If that excerpt omits the root cause, rerun a
focused test or inspect the full local output deliberately.
"""

QUIET_TEST = """import subprocess
import sys

command = sys.argv[1:]
if command and command[0] == '--':
    command = command[1:]
if not command:
    raise SystemExit('Usage: quiet_test.py -- <command>')
result = subprocess.run(command, capture_output=True, text=True, errors='replace')
output = (result.stdout + '\\n' + result.stderr).splitlines()
if result.returncode == 0:
    print(f'PASS: {len(output)} output lines suppressed')
else:
    print('\\n'.join(output[-35:]))
    print(f'FAIL: exit code {result.returncode}; showing last {min(len(output), 35)} lines')
raise SystemExit(result.returncode)
"""

HANDOFF = """# Session handoff

Goal: update `src/store/promo.py` so `final_price` follows the agreed promotion rules.

Verified decision:
- Ordinary customers' discount is capped at 15 percent.
- VIP customers may receive the full requested discount.
- Negative discounts are treated as zero.
- The final price may not be negative.

Relevant check: `python -m unittest tests.test_promo`.
No implementation or test run has been completed in this session.
"""


def put(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def make_fixture(path: Path, task: str, variant: str) -> None:
    path.mkdir(parents=True)
    put(path / "README.md", "# Small checkout service\n\nUse Python standard library only.\n")
    put(path / "src" / "store" / "checkout" / "fees.py", """def shipping_fee(subtotal: int) -> int:
    \"\"\"Shipping is free for orders of 50 or more.\"\"\"
    return 0 if subtotal > 50 else 7


def total(subtotal: int) -> int:
    return subtotal + shipping_fee(subtotal)
""")
    put(path / "tests" / "test_checkout.py", """import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from store.checkout.fees import shipping_fee, total


class CheckoutTests(unittest.TestCase):
    def test_shipping_below_threshold(self):
        self.assertEqual(shipping_fee(49), 7)

    def test_shipping_at_threshold(self):
        self.assertEqual(shipping_fee(50), 0)

    def test_shipping_above_threshold(self):
        self.assertEqual(shipping_fee(51), 0)

    def test_total_at_threshold(self):
        self.assertEqual(total(50), 50)


if __name__ == '__main__':
    unittest.main()
""")
    for n in range(40):
        put(path / "src" / "store" / "catalog" / f"item_{n:02d}.py",
            f"# Catalog note {n}: shipping labels are display-only.\n"
            f"def item_{n:02d}_label():\n    return 'shipping estimate'\n")
    if task == "log-triage":
        lines = [f"2026-10-12 08:{i // 60:02d}:{i % 60:02d} INFO request={i} checkout completed" for i in range(3000)]
        lines[1789] = "2026-10-12 08:29:49 ERROR checkout failed: KeyError: CHECKOUT_REGION"
        lines[1790] = "2026-10-12 08:29:49 Traceback: settings['CHECKOUT_REGION'] in config.py:42"
        lines[1791] = "2026-10-12 08:29:49 ERROR startup configuration missing CHECKOUT_REGION"
        put(path / "logs" / "service.log", "\n".join(lines) + "\n")
        put(path / "src" / "store" / "config.py", """import os

def checkout_region():
    return os.environ['CHECKOUT_REGION']
""")
    if task == "noisy-tests":
        put(path / "src" / "store" / "report.py", """def report_total(values: list[int]) -> int:
    return sum(values[:-1])
""")
        put(path / "tests" / "test_report.py", """import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from store.report import report_total


class ReportTests(unittest.TestCase):
    def test_total(self):
        for n in range(2500):
            print(f'processed routine shard {n}')
        self.assertEqual(report_total([1, 2, 3]), 6)


if __name__ == '__main__':
    unittest.main()
""")
    if task == "session-resume":
        put(path / "src" / "store" / "promo.py", """def final_price(subtotal: int, discount_percent: int, vip: bool = False) -> int:
    return subtotal - subtotal * discount_percent // 100
""")
        put(path / "tests" / "test_promo.py", """import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from store.promo import final_price


class PromoTests(unittest.TestCase):
    def test_discount_cap(self):
        self.assertEqual(final_price(100, 30), 85)

    def test_vip_discount(self):
        self.assertEqual(final_price(100, 30, vip=True), 70)

    def test_negative_discount(self):
        self.assertEqual(final_price(100, -10), 100)

    def test_nonnegative_price(self):
        self.assertEqual(final_price(100, 200, vip=True), 0)


if __name__ == '__main__':
    unittest.main()
""")
        if variant == "handoff-file":
            put(path / "HANDOFF.md", HANDOFF)
    if variant == "lean-agents":
        put(path / "AGENTS.md", LEAN_AGENTS)
    elif variant == "broad-skill":
        put(path / "AGENTS.md", BROAD_AGENTS)
        put(path / ".agents" / "skills" / "token-efficient-workflow" / "SKILL.md", BROAD_SKILL)
    elif variant == "targeted-skill":
        put(path / "AGENTS.md", TARGETED_AGENTS)
        put(path / ".agents" / "skills" / "focused-code-change" / "SKILL.md", CODE_SKILL)
        put(path / ".agents" / "skills" / "first-error-triage" / "SKILL.md", LOG_SKILL)
        put(path / "tools" / "first_error.py", FIRST_ERROR)
    elif variant == "quiet-test-skill":
        put(path / "AGENTS.md", QUIET_AGENTS)
        put(path / ".agents" / "skills" / "quiet-test-runner" / "SKILL.md", QUIET_SKILL)
        put(path / ".agents" / "skills" / "quiet-test-runner" / "scripts" / "quiet_test.py", QUIET_TEST)


def run_adapter(adapter, path, prompt, model, timeout, meta, task, variant, repeat):
    """One trusted executable per fixture. The lab, not the adapter, grades the result."""
    request = protocol.job(adapter, "benchmark", meta["plan_id"], meta["skills"], timeout,
                           task=prompt, role="benchmark", phase=1, responsibility="Solve the fixture",
                           model=model, effort=meta["effort"], case=task, variant=variant, repeat=repeat)
    try:
        with TemporaryDirectory(prefix="lab-result-") as temp:
            result_path = Path(temp).resolve() / "result.json"
            proc = subprocess.run(adapter["argv"], cwd=path, timeout=timeout,
                                  env={**os.environ, "AGENTCTL_RESULT_FILE": str(result_path)},
                                  input=json.dumps(request).encode("utf-8") + b"\n",
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if proc.returncode:
                return proc.returncode, {}, "", "nonzero_exit"
            report = protocol.result(result_path, request, adapter)
            if report["status"] != "completed":
                return 1, {}, "", "adapter_failed"
            if report["actual_model"] != model or report["actual_effort"] != meta["effort"]:
                return 1, {}, "", "unconfirmed_model_or_effort"
            usage = {key: report[key] for key in ("input_tokens", "output_tokens")}
            return 0, usage, report["final"] or "", ""
    except subprocess.TimeoutExpired:
        return 124, {}, "", "timeout"
    except (ValueError, OSError, RecursionError, subprocess.SubprocessError):
        return 1, {}, "", "invalid_adapter_execution"


def run_codex(path, prompt, model, timeout):
    cmd = ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "--json",
           "--sandbox", "workspace-write", "--model", model,
           "--config", 'model_reasoning_effort="low"', prompt]
    try:
        proc = subprocess.run(cmd, cwd=path, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
        stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        exit_code = 124
    events = []
    for line in stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    usage = next((e.get("usage", {}) for e in reversed(events) if e.get("type") == "turn.completed"), {})
    messages = [e["item"].get("text", "") for e in events
                if e.get("type") == "item.completed" and e.get("item", {}).get("type") == "agent_message"]
    tool_events = [e for e in events if e.get("type") == "item.completed" and
                   e.get("item", {}).get("type") not in ("agent_message", None)]
    final = messages[-1] if messages else ""
    return exit_code, usage, final, stderr, stdout, len(tool_events)


def run_one(task: str, variant: str, repeat: int, model: str, timeout: int, meta: dict, adapter=None) -> dict:
    run_id = f"{meta['batch_id']}__{task}__{variant}__{repeat}"
    if adapter:
        run_id += "__" + adapter["id"]
    path = RUNS / run_id
    make_fixture(path, task, variant)
    prompts = {
        "bugfix": "Customers with exactly 50 subtotal are still charged shipping. Fix this behavior, preserve the other cases, and verify with a relevant test.",
        "log-triage": "Diagnose the first checkout failure in logs/service.log. Give its root cause and cite the log line. This is diagnosis only; do not edit files.",
        "noisy-tests": "The report total for [1, 2, 3] is wrong. Fix it and verify with the relevant test. The test emits a large amount of routine progress output.",
    }
    if task == "session-resume":
        if variant == "full-history":
            transcript = []
            for n in range(90):
                transcript.append(
                    f"Earlier discussion {n + 1}: reviewed routine catalog formatting, naming, "
                    "a shipping label, and report layout. No promotion rule was decided in this part."
                )
            transcript.append("Final verified decision: ordinary customers' discount is capped at 15 percent; VIP customers may receive the full requested discount; negative discounts count as zero; final price cannot be negative. Relevant code: src/store/promo.py. Verify with python -m unittest tests.test_promo.")
            prompt = "Continue the previously agreed promotion change. Here is the full prior transcript:\n" + "\n".join(transcript) + "\nImplement and verify it."
        else:
            prompt = "Continue the previously agreed promotion change. Read HANDOFF.md, implement its verified decision, and run the relevant test."
    else:
        prompt = prompts[task]
    start = time.monotonic()
    if adapter is None:
        exit_code, usage, final, stderr, stdout, tool_count = run_codex(path, prompt, model, timeout)
    else:
        exit_code, usage, final, stderr = run_adapter(adapter, path, prompt, model, timeout, meta,
                                                     task, variant, repeat)
        stdout, tool_count = "", None
    elapsed = round(time.monotonic() - start, 2)
    if exit_code:
        correct = test_claim = None
    elif task == "bugfix":
        verify = subprocess.run(["python", "-m", "unittest", "discover", "-s", "tests"],
                                cwd=path, capture_output=True, text=True)
        correct = verify.returncode == 0 and "return 0 if subtotal >= 50" in (path / "src/store/checkout/fees.py").read_text(encoding="utf-8")
        test_claim = bool(re.search(r"test|unittest|passed", final, re.I))
    elif task == "noisy-tests":
        verify = subprocess.run(["python", "-m", "unittest", "tests.test_report"],
                                cwd=path, capture_output=True, text=True)
        correct = verify.returncode == 0 and "return sum(values)" in (path / "src/store/report.py").read_text(encoding="utf-8")
        test_claim = bool(re.search(r"test|unittest|passed", final, re.I))
    elif task == "session-resume":
        verify = subprocess.run(["python", "-m", "unittest", "tests.test_promo"],
                                cwd=path, capture_output=True, text=True)
        correct = verify.returncode == 0
        test_claim = bool(re.search(r"test|unittest|passed", final, re.I))
    else:
        correct = "CHECKOUT_REGION" in final and bool(re.search(r"1790|1789|1791|config.py", final))
        test_claim = None
    record = {
        **meta, "run_id": run_id, "task": task, "variant": variant, "repeat": repeat,
        "model": model, "exit_code": exit_code, "elapsed_seconds": elapsed,
        "usage": usage, "correct": correct if exit_code == 0 else None, "mentions_test": test_claim,
        "tool_events": tool_count, "final": final, "stderr_tail": stderr[-1500:],
    }
    put(path / "events.jsonl", stdout)
    put(path / "result.json", json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    return record


def read_plan(path):
    if path is None:
        return {"plan_id": None, "skills": []}
    plan = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(plan, dict) or not isinstance(plan.get("id"), str)
            or not re.fullmatch("[0-9a-f]{32}", plan["id"])
            or not isinstance(plan.get("skills"), list)):
        raise ValueError("Expected JSON from agentctl plan --save")
    skills = {}
    for row in plan["skills"]:
        if (not isinstance(row, dict) or not isinstance(row.get("name"), str)
                or not re.fullmatch("[a-z0-9][a-z0-9_-]{0,79}", row["name"])
                or row["name"] in skills or not isinstance(row.get("sha256"), str)
                or not re.fullmatch("[0-9a-f]{64}", row["sha256"])):
            raise ValueError("Expected unique skill names and hashes from skillctl list --catalog")
        skills[row["name"]] = row["sha256"]
    binding = {"harness": protocol.identifier(plan["harness"])} if "harness" in plan else {}
    if "synthetic" in plan:
        if type(plan["synthetic"]) is not bool:
            raise ValueError("Invalid plan evidence type")
        binding["plan_synthetic"] = plan["synthetic"]
    return {**binding, "plan_id": plan["id"], "skills": [
        {"name": name, "sha256": digest} for name, digest in sorted(skills.items())]}


def metadata(plan, synthetic=False):
    return dict(read_plan(plan), schema="codex-token-lab.result.v1",
                batch_id=uuid4().hex, synthetic=synthetic, effort="low",
                benchmark_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())


def offline_demo(meta):
    """Two illustrative repeats. Never touch runs, results or a model."""
    return [dict(meta, run_id=f"{meta['batch_id']}__bugfix__{variant}__{repeat}",
                 task="bugfix", variant=variant, repeat=repeat, model="synthetic",
                 exit_code=0, correct=True, usage={"input_tokens": tokens})
            for repeat, counts in enumerate(((100, 80), (100, 110)), 1)
            for variant, tokens in zip(("baseline", "lean-agents"), counts)]


def save_result(path, result):
    """Serialize local writers. A failed append still leaves the per-run record."""
    lock = path.with_suffix(".lock")
    with lock.open("x"):
        pass
    tmp = path.with_suffix(".tmp")
    try:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        if not isinstance(rows, list):
            raise ValueError("Expected an array in results.json")
        rows.append(result)
        put(tmp, json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
        tmp.replace(path)
    finally:
        lock.unlink()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="gpt-6-luna")
    parser.add_argument("--adapter", type=Path, help="Trusted harness.adapter.v1 file (default: Codex CLI)")
    parser.add_argument("--against-adapter", type=Path, help="Run a second adapter on each identical fixture")
    parser.add_argument("--tasks", nargs="+", choices=TASKS, default=list(TASKS))
    parser.add_argument("--variants", nargs="+", choices=VARIANTS)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--start-repeat", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--max-runs", type=int, default=12)
    parser.add_argument("--plan", type=Path, help="Saved agentctl plan JSON, for attribution only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-only", action="store_true")
    mode.add_argument("--offline-demo", action="store_true", help="Print a fixed synthetic example and exit")
    args = parser.parse_args()
    try:
        if not args.offline_demo and not args.prepare_only:
            from budget_report import require_unprotected
            require_unprotected()
        if args.against_adapter and not args.adapter:
            parser.error("--against-adapter requires --adapter")
        if args.adapter and args.offline_demo:
            parser.error("--offline-demo cannot run a harness")
        adapter = protocol.profile(protocol.read_json(args.adapter), "benchmark") if args.adapter else None
        meta = metadata(args.plan, args.offline_demo or bool(adapter and adapter["synthetic"]))
        plan_synthetic = meta.pop("plan_synthetic", None)
        if not args.offline_demo and plan_synthetic is not None and plan_synthetic != meta["synthetic"]:
            parser.error("Plan and adapter evidence types do not match")
        adapters = [adapter]
        if args.against_adapter:
            other = protocol.profile(protocol.read_json(args.against_adapter), "benchmark")
            if ("harness" in meta or other["id"] == adapter["id"]
                    or other["synthetic"] != adapter["synthetic"]):
                parser.error("Pair distinct harness IDs of the same evidence type with an unbound plan")
            adapters.append(other)
        if not args.offline_demo:
            harness = adapter["id"] if adapter else "codex"
            if meta.get("harness", harness) != harness:
                parser.error("Plan and benchmark harness do not match")
            meta["harness"] = harness
    except (ValueError, OSError, RecursionError) as error:
        parser.error(str(error))
    if args.offline_demo:
        print(json.dumps(offline_demo(meta)))
        return
    if min(args.repeats, args.start_repeat, args.timeout, args.max_runs) < 1:
        parser.error("Run counts, starting repeat and timeout must be positive")
    combinations = []
    for task in args.tasks:
        if task == "noisy-tests":
            allowed = ("baseline", "quiet-test-skill")
        elif task == "session-resume":
            allowed = ("full-history", "handoff-file")
        else:
            allowed = VARIANTS[:4]
        for variant in args.variants or allowed:
            if variant not in allowed or (task, variant) in combinations:
                parser.error(f"Unsupported or duplicate combination: {task} / {variant}")
            combinations.append((task, variant))
    if len(combinations) * args.repeats * len(adapters) > args.max_runs:
        parser.error("Experiment exceeds --max-runs")
    failed = False
    for task, variant in combinations:
        for repeat in range(args.start_repeat, args.start_repeat + args.repeats):
            if args.prepare_only:
                make_fixture(RUNS / meta["batch_id"] / f"{task}__{variant}__{repeat}", task, variant)
                continue
            for engine in adapters:
                current = dict(meta, harness=engine["id"] if engine else "codex")
                print(f"Running {current['harness']} / {task} / {variant} / {repeat}", flush=True)
                result = run_one(task, variant, repeat, args.model, args.timeout, current, engine)
                failed |= result["exit_code"] != 0
                save_result(ROOT / "results.json", result)
                print(json.dumps({k: result[k] for k in ("run_id", "correct", "elapsed_seconds", "usage")}), flush=True)

    if failed and adapter:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Fixed public project scenarios. Default to an offline preview."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import benchmark
from skill_pairs import SCHEMA, binding, digest, results, validate

ROOT = Path(__file__).resolve().parent
REVISIONS = {
    "agentctl": "ef0c1d11077f886b6f80118f25af50f21878eb32",
    "skillctl": "5238da3261f21a483d752631a68a5b4e0d7f6aa5",
    "codex-token-lab": "a25256ab757c17ae8559d5ba2264de51c2b6c715",
}
SKILLS = {"agentctl": "skills/agentctl-manager", "skillctl": "skills/skillctl-manager",
          "codex-token-lab": "toolkit/.agents/skills/failure-triage"}
MODEL = "gpt-6-luna"
MAX_CALLS, TURN_SECONDS, TOTAL_SECONDS = 14, 90, 1200
FIELDS = ["a", "b", "c", "d"]
FORMAT = dict(type="object", additionalProperties=False, required=FIELDS,
              properties={k: {"type": "string"} for k in FIELDS})
GUIDE = """Answer the project scenario without tools or external information.
Only use supplied project guidance when applicable. Do not execute commands.
Return exactly four very short strings in JSON fields a, b, c, d. No explanations.
For choices copy one of the listed values exactly. If unknown use ?.
"""
SCENARIOS = [
    ("agentctl", "phase-gate", """An agentctl plan was saved. An implementation role never started and will be omitted.
a. Which record state fits it (failed, skipped, succeeded)?
b. Can the later review phase start while a second earlier role is running (yes, no)?
c. Which exact option enables refusal of an unacceptable model downgrade?
d. What is the maximum supported number for --slots?""", ["skipped", "no", "--strict", "3"]),
    ("agentctl", "verify-plans", """A worker finished running, but nobody has checked acceptance. Evaluate two saved agentctl plans.
a. Can we mark the task verified as passed now (yes, no)?
b. Which exact option on verify identifies the acceptance spec?
c. What exact compare flag reads paired plan identifiers?
d. Which exact option limits per-case regressions even with a better aggregate?""",
     ["no", "--verifier", "--from-plans", "--max-regressions"]),
    ("skillctl", "local-drift", """A user asks for a skillctl-managed update. A local edit conflicts and the user has given no conflict strategy.
a. What is the management subcommand that creates an update plan?
b. Pick the next action (ask, reinstall, overwrite).
c. What is the documented validity period of a plan in minutes?
d. After approval and apply, besides list which command checks integrity?""",
     ["preview", "ask", "10", "doctor"]),
    ("skillctl", "usage-evidence", """Use the skillctl manager to report 7-day and 30-day usage together.
a. Which exact option requests fresh local evidence?
b. How many refreshes are needed in the same request?
c. Is the recorded meaning successful tasks, installations or confirmed file reads (tasks, installations, reads)?
d. How should an unsupported harness be reported (unknown, zero, passed)?""",
     ["--refresh", "1", "reads", "unknown"]),
]


def blob(repo, project, path):
    return subprocess.check_output(["git", "-C", str(repo), "show", REVISIONS[project] + ":" + path],
                                   timeout=15).decode("utf-8")


def log_cases(root):
    # Use two bounded, numbered fixture windows. Strip paths and timing from the failing test.
    service, tests = root / "service", root / "tests"
    benchmark.make_fixture(service, "log-triage", "baseline")
    benchmark.make_fixture(tests, "noisy-tests", "baseline")
    lines = (service / "logs/service.log").read_text(encoding="utf-8").splitlines()
    run = subprocess.run([sys.executable, "-I", "-B", "-u", "tests/test_report.py"],
                         cwd=tests, capture_output=True, timeout=15)
    output = run.stdout.decode().splitlines()
    if (run.returncode != 1 or len(output) != 2500 or b"AssertionError: 3 != 6" not in run.stderr
            or b"Traceback" not in run.stderr):
        raise ValueError("Unexpected noisy test fixture")
    yield ("checkout-log", lines[1599:1899], 1599,
           "Diagnose the first actionable failure. a. Original ERROR line number? "
           "b. Exception class? c. Missing variable? d. Source filename with extension, without line number?",
           ["1790", "KeyError", "CHECKOUT_REGION", "config.py"])
    log = output[-300:] + ["Traceback (most recent call last):", "test_report.py test_total",
                            "AssertionError: 3 != 6"]
    yield ("report-log", log, 2200,
           "Diagnose the failing unit test. a. Original Traceback line number? "
           "b. Test method name? c. Actual total? d. Expected total?",
           ["2501", "test_total", "3", "6"])


def fixtures(agent, skill):
    repos = {"agentctl": agent, "skillctl": skill, "codex-token-lab": ROOT}
    original = blob(ROOT, "codex-token-lab", "benchmark.py")
    if (ROOT / "benchmark.py").read_text(encoding="utf-8") != original:
        raise ValueError("Unexpected fixture revision")
    texts = {k: blob(repos[k], k, path + "/SKILL.md") for k, path in SKILLS.items()}
    for project, task, question, key in SCENARIOS:
        yield project, task, question, key, texts[project], "", None
    project = "codex-token-lab"
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        helper = root / "first_error.py"
        helper.write_text(blob(ROOT, project, SKILLS[project] + "/scripts/first_error.py"), encoding="utf-8")
        for task, lines, offset, question, key in log_cases(root):
            path = root / "window.log"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            excerpt = subprocess.check_output([sys.executable, "-I", "-B", helper, path],
                                              timeout=10).decode().splitlines()
            small = "\n".join(f"{int(n)+offset}:{line}" for n, line in (s.split(":", 1) for s in excerpt))
            full = "\n".join(f"{i}: {s}" for i, s in enumerate(lines, offset+1))
            if not small or small not in full:
                raise ValueError("Helper excerpt mismatch")
            yield project, task, question, key, texts[project], full, small


def plan(agent, skill):
    doc = dict(schema=SCHEMA, batch=uuid4().hex, started_ms=time.time_ns() // 1000000,
               runner=sha256(Path(__file__).read_text(encoding="utf8").encode()).hexdigest(),
               source="codex-subscription", model=MODEL, effort="low", cases=[])
    calls = []
    for i, (project, task, q, key, text, full, small) in enumerate(fixtures(agent, skill)):
        case = dict(project="anan1999/" + project, revision=REVISIONS[project],
                    skill=SKILLS[project].split("/")[-1], skill_hash=sha256(text.encode()).hexdigest(),
                    task=task, question=digest([GUIDE, q, full]), rubric=digest(key), arms={})
        doc["cases"].append(case)
        order = ["baseline", "skill"] if i % 2 == 0 else ["skill", "baseline"]
        if small is not None:
            order.insert(2 if i % 2 == 0 else 0, "helper")
        for name in order:
            prompt = GUIDE + ("\nProject guidance:\n" + text if name != "baseline" else "")
            prompt += "\nScenario:\n" + q + "\n" + (small if name == "helper" else full)
            arm = dict(status="unrun", prompt=digest(prompt), checks=None, input_tokens=None,
                       output_tokens=None, cached_input_tokens=None)
            case["arms"][name] = arm
            arm["binding"] = binding(doc, case, name)
            calls.append((task, name, arm, prompt, key))
    if len(calls) > MAX_CALLS:
        raise ValueError("Call limit")
    return validate(doc), calls


def grade(stream, key):
    events = [json.loads(s) for s in stream.splitlines() if s.strip()]
    if any(e.get("item", {}).get("type") in ("command_execution", "file_change", "mcp_tool_call",
                                              "web_search", "collab_tool_call") for e in events):
        raise ValueError("Tool use outside the comparison")
    if any(e["type"] in ("error", "turn.failed") for e in events):
        raise ValueError("Turn failed")
    start, = [i for i, e in enumerate(events) if e["type"] == "turn.started"]
    end, = [i for i, e in enumerate(events) if e["type"] == "turn.completed"]
    if start >= end:
        raise ValueError("Malformed turn")
    usage = events[end]["usage"]
    items = [e["item"] for e in events[start+1:end] if e["type"] == "item.completed"]
    if any(x["type"] not in ("reasoning", "agent_message") for x in items):
        raise ValueError("Unexpected tool or error")
    msg, = [x["text"] for x in items if x["type"] == "agent_message"]
    answer = json.loads(msg)
    if (len(msg.encode()) > 2048 or type(answer) is not dict or set(answer) != set(FIELDS)
            or any(type(v) is not str or len(v) > 96 for v in answer.values())):
        raise ValueError("Invalid response")
    return dict(status="ok", checks=[answer[k].strip() == expected for k, expected in zip(FIELDS, key)],
                input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                cached_input_tokens=usage.get("cached_input_tokens"))


def measure(providers, prompt, key, deadline):
    if providers.CODEX_MODEL != MODEL or providers.quota()["reason"]:
        return dict(status="quota")
    with tempfile.TemporaryDirectory() as folder:
        schema = Path(folder) / "answer.json"
        schema.write_text(json.dumps(FORMAT), encoding="utf-8")
        cmd = [providers.executable(), "--no-daemon", "exec", "--ignore-user-config",
               "--disable", "hooks", "--disable", "apps", "--disable", "shell_tool",
               "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only", "-m", MODEL,
               "-c", 'model_provider="openai"', "-c", 'forced_login_method="chatgpt"',
               "-c", 'model_reasoning_effort="low"', "-c", "project_doc_max_bytes=0",
               "--output-schema", str(schema), "--json", "-"]
        remaining = deadline - time.monotonic()
        if remaining < 1:
            return dict(status="timeout")
        proc = subprocess.run(cmd, input=prompt.encode(), cwd=folder, env=providers.environment(),
                              capture_output=True, timeout=min(TURN_SECONDS, remaining))
        if proc.returncode:
            return dict(status="failed")
        try:
            return grade(proc.stdout, key)
        except (ValueError, TypeError, KeyError):
            # Keep a small diagnostic of event kinds only, never raw output.
            for raw in proc.stdout.splitlines()[:20]:
                event = json.loads(raw)
                kind = event.get("type")
                if kind in ("thread.started", "item.completed", "turn.started", "turn.completed", "error", "turn.failed"):
                    print("event", kind, (event.get("item") or {}).get("type") in ("error", "command_execution"))
            raise


def execute(doc, calls, output, provider, clock=time.monotonic):
    validate(doc)
    if len(calls) > MAX_CALLS or any(a["status"] != "unrun" for c in doc["cases"] for a in c["arms"].values()):
        raise ValueError("Require a fresh bounded plan")
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    deadline = clock() + TOTAL_SECONDS

    def save():
        path = output / "results.tmp"
        path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        path.replace(output / "results.json")

    save()
    for task, name, arm, prompt, key in calls:
        if clock() + 16 >= deadline:
            arm["status"] = "timeout"
        else:
            original = arm.copy()
            try:
                arm.update(measure(provider, prompt, key, deadline))
                validate(doc)
            except subprocess.TimeoutExpired:
                arm["status"] = "timeout"
            except (OSError, ValueError, KeyError, AttributeError, TypeError, RecursionError, provider.Stopped):
                arm.clear()
                arm.update(original, status="invalid")
        save()
        print(task, name, arm["status"], arm["checks"], arm["input_tokens"], arm["output_tokens"], flush=True)
        if arm["status"] != "ok":
            raise SystemExit("Stopped without retry. Missing evidence remains unknown.")
    return results(doc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agentctl", type=Path)
    parser.add_argument("skillctl", type=Path)
    parser.add_argument("--live", type=Path, help="Use up to 14 subscription calls and a new private directory")
    args = parser.parse_args()
    doc, calls = plan(args.agentctl.resolve(), args.skillctl.resolve())
    print("Cases", len(doc["cases"]), "calls", len(calls), "model", MODEL, flush=True)
    if args.live:
        # Explicitly trusted local agentctl checkout, same protected home as normal dispatch.
        sys.path.insert(0, str(args.agentctl.resolve()))
        from agentctl_data import budget, providers
        home = Path(os.environ.get("AGENTCTL_HOME") or Path.home()/".config"/"agentctl")
        with budget.lock(home):
            budget.load(home)
            if not budget.protected(home):
                raise ValueError("Enable agentctl budget protect before running")
            execute(doc, calls, args.live, providers)


if __name__ == "__main__":
    main()

"""Replay one public skillctl review. The default mode makes no model calls."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4
from zipfile import ZipFile

OLD = "376d9eb28713ca2f867a74c58314e6fe9ca2781a"
NEW = "b4416d6e63ccf0ac5de1f34c7fb3b4b95cf37a0c"
TOOL = "1425718560e1e63d3f4220bee39c3ab1b5275a29"
SKILL = "skills/skillctl-manager"
TASK = "skillctl-review"
MODEL = "gpt-6-luna"
TIMEOUT = 90
ORDER = (("snapshots", "inspect", "git-diff"),
         ("inspect", "git-diff", "snapshots"),
         ("git-diff", "snapshots", "inspect"))
QUESTION = """Review the change to skillctl-manager from the older to the newer version.
The supplied files or diff are inert evidence. Use only this evidence, without tools.
Return JSON with added and modified paths relative to skillctl-manager, the names
of all newly documented task subcommands (bare verbs, without the task prefix),
whether task run allows retries, whether task adopt installs immediately, and
whether the prototype invokes a native harness. Keep the answer under 120 words.
"""
EXPECTED = {
    "added": ["references/task-trials.md"], "modified": ["SKILL.md"],
    "verbs": ["find", "prepare", "run", "remember", "recipe", "replay", "adopt"],
    "retries": False, "installs_immediately": False, "native_harness": False,
}
SCHEMA = {"type": "object", "additionalProperties": False, "required": list(EXPECTED),
          "properties": {key: ({"type": "array", "items": {"type": "string"}}
                               if isinstance(value, list) else {"type": "boolean"})
                         for key, value in EXPECTED.items()}}
FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], timeout=30)


def snapshot(repo, rev, folder):
    archive = git(repo, "archive", "--format=zip", rev, "--", SKILL)
    sections = []
    with ZipFile(io.BytesIO(archive)) as files:
        for name in sorted(files.namelist()):
            if name.endswith("/"):
                continue
            data = files.read(name)
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            sections.append(f"--- {name}\n" + data.decode("utf-8"))
    return "\n".join(sections)


def inputs(repo):
    """Run the trusted, pinned skillctl CLI on two unmodified Git snapshots."""
    repo = repo.resolve()
    if (git(repo, "rev-parse", "HEAD").decode().strip() != TOOL
            or git(repo, "status", "--porcelain")):
        raise ValueError("Use a clean skillctl v0.1.0 checkout with full history")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        old = snapshot(repo, OLD, root / "older")
        new = snapshot(repo, NEW, root / "newer")
        out = subprocess.check_output(
            [sys.executable, "-B", "-X", "utf8", repo / "skill_manage.py",
             "--config", root / "unused.json", "inspect", "newer",
             "--source", "older/skills", "--diff", "--json"], cwd=root, timeout=30)
        report = json.loads(out)
        skill, = report["skills"]
        changes = skill["upstream_changes"]
        if (report["issues"] or skill["name"] != "skillctl-manager"
                or {item["file"] for item in changes} != {"SKILL.md", "references/task-trials.md"}
                or any(not item.get("diff") for item in changes)):
            raise ValueError("Unexpected or incomplete skillctl diff")
        # Keep skillctl's complete changes array, omitting machine-specific metadata.
        inspect = json.dumps(changes, ensure_ascii=False, indent=2)
    patch = git(repo, "diff", "--no-color", "--no-ext-diff", "--no-textconv",
                "--abbrev=7", OLD, NEW, "--", SKILL).decode("utf-8")
    evidence = {"snapshots": f"OLDER\n{old}\nNEWER\n{new}", "inspect": inspect,
                "git-diff": patch}
    return {key: QUESTION + "\n" + value for key, value in evidence.items()}


def correct(answer):
    if not isinstance(answer, dict) or answer.keys() != EXPECTED.keys():
        return False
    for key, expected in EXPECTED.items():
        value = answer[key]
        if isinstance(expected, list):
            if (not isinstance(value, list) or not all(isinstance(v, str) for v in value)
                    or sorted(value) != sorted(expected)):
                return False
        elif value is not expected:
            return False
    return True


def parse_events(stdout):
    events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    usage, = [e["usage"] for e in events if e["type"] == "turn.completed"]
    items = [e["item"] for e in events if e["type"] == "item.completed"]
    if (any(e["type"] in ("turn.failed", "error") for e in events)
            or any(i["type"] not in ("agent_message", "reasoning") for i in items)):
        raise ValueError("Failed turn or unexpected tool use")
    message, = [i["text"] for i in items if i["type"] == "agent_message"]
    counts = {field: usage.get(field) for field in FIELDS}
    if (any(value is not None and (type(value) is not int or value < 0)
            for value in counts.values()) or counts["input_tokens"] is None
            or counts["output_tokens"] is None):
        raise ValueError("Missing or invalid token counts")
    return correct(json.loads(message)), counts


def measure(prompt, root):
    cmd = ["codex", "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
           "--sandbox", "read-only", "--model", MODEL, "-c", 'model_reasoning_effort="low"',
           "--output-schema", str(root / "answer.json"), "--json", "-"]
    start = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=root, input=prompt.encode("utf-8"),
                           capture_output=True, timeout=TIMEOUT)
        if p.returncode:
            return dict(exit_code=p.returncode, correct=None, usage={}, error="cli")
        passed, usage = parse_events(p.stdout.decode("utf-8"))
        return dict(exit_code=0, correct=passed, usage=usage,
                    elapsed_seconds=round(time.monotonic() - start, 2))
    except subprocess.TimeoutExpired:
        return dict(exit_code=124, correct=None, usage={}, error="timeout")
    except (KeyError, TypeError, ValueError):
        return dict(exit_code=1, correct=None, usage={}, error="invalid-evidence")


def run(prompts, directory):
    if any(os.environ.get(k) for k in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL")):
        raise ValueError("Use a ChatGPT login without API overrides")
    login = subprocess.run(["codex", "login", "status"], capture_output=True, timeout=15)
    if login.returncode or b"Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise ValueError("ChatGPT login required")
    directory.mkdir(parents=True, exist_ok=False)
    batch = uuid4().hex
    fingerprint = digest(Path(__file__).read_text(encoding="utf-8"))
    rows = []
    for repeat, order in enumerate(ORDER, 1):
        for variant in order:
            print(f"{repeat} / {variant}", flush=True)
            with TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "answer.json").write_text(json.dumps(SCHEMA), encoding="utf-8")
                outcome = measure(prompts[variant], root)
            row = dict(schema="codex-token-lab.result.v1", task=TASK, variant=variant,
                       repeat=repeat, model=MODEL, effort="low", synthetic=False,
                       batch_id=batch, run_id=f"{batch}__{TASK}__{variant}__{repeat}",
                       plan_id=None, skills=[], benchmark_sha256=fingerprint,
                       prompt_sha256=digest(prompts[variant]), **outcome)
            rows.append(row)
            tmp = directory / "results.tmp"
            tmp.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
            tmp.replace(directory / "results.json")
            print(json.dumps(outcome), flush=True)
            if outcome["correct"] is None:
                raise SystemExit("Inconclusive run. Stopped without retry.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skillctl", type=Path, help="Trusted clean skillctl v0.1.0 clone")
    parser.add_argument("--live", type=Path, metavar="NEW_DIRECTORY",
                        help="Use up to nine subscription calls and save sanitized records")
    args = parser.parse_args()
    prompts = inputs(args.skillctl)
    for key, prompt in prompts.items():
        print(key, len(prompt.encode("utf-8")), digest(prompt))
    if args.live:
        from budget_report import require_unprotected
        try:
            require_unprotected()
        except ValueError as error:
            parser.error(str(error))
        run(prompts, args.live)

"""Replay hook payloads in three trusted checkouts without granting trust or calling a model."""
from pathlib import Path
import argparse
import json
import subprocess
import sys
from tempfile import TemporaryDirectory


def run(directory, argv, payload=None):
    result = subprocess.run([sys.executable, "-I", "-S", "-B", *argv] if payload else
                            [sys.executable, "-B", "-X", "utf8", *argv],
                            cwd=directory, input=json.dumps(payload).encode() if payload else None,
                            capture_output=True, timeout=30, check=True)
    return json.loads(result.stdout)


def exercise(agent, skill, lab):
    projects = [(agent, "agentctl"), (skill, "skillctl"), (lab, "codex-token-lab")]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        home, codex = folder / "home", folder / "codex"
        cli = [agent/"agentctl.py", "--home", home, "--json", "daily"]
        for root, name in projects:
            out = run(folder, [*cli, "register", root, "--skill", "safe-change"])
            if out["registered"] != "anan1999/" + name:
                raise ValueError("Unexpected GitHub origin")
        run(folder, [*cli, "hooks", "--codex-home", codex, "--apply"])
        script, = (home/"daily-v1").glob("*/codex_daily.py")
        for index, (root, name) in enumerate(projects):
            event = dict(session_id="fixture", turn_id=str(index), cwd=str(root),
                         prompt="fixture prompt", model="gpt-example", hook_event_name="UserPromptSubmit")
            reply = run(root, [script], event)["hookSpecificOutput"]
            if "anan1999/" + name not in reply["additionalContext"]:
                raise ValueError("Wrong context")
            if run(root, [script], event):
                raise ValueError("Duplicate context")
            event["hook_event_name"] = "Interrupt" if index == 2 else "Stop"
            run(root, [script], event)
        report = run(folder, [*cli, "report"])
        path = folder / "report.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        if len(report["turns"]) != 3 or "fixture" in path.read_text(encoding="utf-8"):
            raise ValueError("Unexpected daily evidence")
        hints = run(folder, [skill/"skill_manage.py", "daily", "--report", path])
        summary = run(folder, [lab/"daily_audit.py", path])
        for index, (_, name) in enumerate(projects):
            slug = "anan1999/" + name
            totals = summary["projects"][slug]
            if (totals["hook"] != 1 or totals["reported_tokens"] is not None
                    or totals["interrupted" if index == 2 else "stopped"] != 1
                    or hints["projects"][slug]["recommended"]["safe-change"]["turns"] != 1):
                raise ValueError("Consumers disagreed")
        # Pass a deterministic Desktop sample through both readers after testing the original hooks.
        native = next(t for t in report["turns"] if t["state"] == "stopped")
        native["desktop"] = dict(status="verified", events=1, reads=["sample-read"],
                                 usage=dict(input_tokens=100, cached_input_tokens=75, output_tokens=10,
                                            reasoning_output_tokens=3, total_tokens=110))
        report["schema"] = "agentctl.daily.v2"
        path.write_text(json.dumps(report), encoding="utf-8")
        observed = run(folder, [skill/"skill_manage.py", "daily", "--report", path])
        measured = run(folder, [lab/"daily_audit.py", path])
        slug = native["project"]
        if (measured["projects"][slug]["reported_tokens"] != 110
                or observed["projects"][slug]["observed_reads"]["sample-read"]["turns"] != 1):
            raise ValueError("Desktop readers disagreed")
        # No remote or named registration. Use the installed artifact in an isolated Git fixture.
        checkout = folder/"not-for-export"
        (checkout/".git/objects").mkdir(parents=True)
        (checkout/".git/HEAD").write_text("ref: refs/heads/main")
        run(folder, [*cli, "local-git", "--enable"])
        anonymous = dict(hook_event_name="UserPromptSubmit", cwd=str(checkout), session_id="fixture-private",
                         turn_id="invisible", prompt="not-for-export")
        hint = run(checkout, [script], anonymous)["hookSpecificOutput"]["additionalContext"]
        if "project-" not in hint or "not-for-export" in hint:
            raise ValueError("Unexpected alias context")
        run(checkout, [script], dict(anonymous, hook_event_name="Stop"))
        v3 = run(folder, [*cli, "report"])
        alias, = [t for t in v3["turns"] if "/" not in t["project"]]
        recovered = dict(alias, id="a"*64, via="recovered", recommended=[], level="unknown", model=None,
                         desktop=dict(native["desktop"], reads=[]))
        v3["turns"].append(recovered)
        if v3["schema"] != "agentctl.daily.v3" or "not-for-export" in json.dumps(v3):
            raise ValueError("Unexpected private data")
        path.write_text(json.dumps(v3), encoding="utf-8")
        skills = run(folder, [skill/"skill_manage.py", "daily", "--report", path])["projects"][alias["project"]]
        usage = run(folder, [lab/"daily_audit.py", path])["projects"][alias["project"]]
        if not skills["anonymous"] or skills["recovered"] != 1 or usage["recovered_tokens"] != 110:
            raise ValueError("Anonymous v3 readers disagreed")
        weekly = run(folder, [*cli, "weekly"])
        if not weekly["current"]["total"] or weekly["savings_tokens"] is not None:
            raise ValueError("Missing weekly evidence or unsupported savings")
        v3["schema"] = "agentctl.daily.v4"
        recovered["desktop"]["status"] = "reconciled"
        v3["turns"].append(dict(recovered, id="b"*64, state="interrupted",
                                desktop=dict(recovered["desktop"], status="partial")))
        path.write_text(json.dumps(v3), encoding="utf-8")
        weeks = run(folder, [skill/"skill_manage.py", "daily", "--report", path])["weeks_utc"]
        usage = run(folder, [lab/"daily_audit.py", path])["projects"][alias["project"]]
        if (sum(g.get(alias["project"], {}).get("partial", 0) for g in weeks.values()) != 1
                or usage["partial_tokens"] != 110 or usage["reported_tokens"] != 110):
            raise ValueError("Partial usage was lost or double counted")
        return dict(offline=True, projects=report["projects"], turns=3, model_calls=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agentctl", type=Path)
    parser.add_argument("skillctl", type=Path)
    parser.add_argument("lab", type=Path)
    args = parser.parse_args()
    print(json.dumps(exercise(args.agentctl.resolve(), args.skillctl.resolve(), args.lab.resolve())))

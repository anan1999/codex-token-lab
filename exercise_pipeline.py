"""Check the published policy with either fixed synthetic counters or a trusted local study."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import context_gate
import context_study as study


def exercise(agent, skill, report):
    sys.path.insert(0, str(agent))
    from agentctl_data.context_engine import focus
    lab = Path(__file__).resolve().parent
    roots = dict(zip(study.SOURCES, (agent, skill, lab)))
    cases = study.plan(roots, focus)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        cli = [agent/"agentctl.py", "--home", root/"state", "--json", "daily"]
        env = dict(os.environ, CODEX_HOME=str(root/"codex"), CODEX_THREAD_ID="fixture")

        def call(cmd, cwd=root, data=b"", status=0):
            proc = subprocess.run([sys.executable, "-B", "-X", "utf8", *cmd], input=data,
                                  cwd=cwd, capture_output=True, timeout=45, env=env)
            if proc.returncode != status:
                raise ValueError(f"Unexpected exit {proc.returncode} in {cmd[0].name}")
            return json.loads(proc.stdout)

        synthetic = report is None
        if synthetic:
            rows = []
            for meta, _, _ in cases:
                arms = {}
                for i, k in enumerate(("full", "focused")):
                    checks = [True]*4
                    if i and meta["symbol"] == "_answer":
                        checks[1] = False
                    arms[k] = dict(status="ok", input_tokens=100-20*i, cached_input_tokens=20,
                                   output_tokens=7, checks=checks)
                rows.append(dict(meta, arms=arms))
            doc = dict(schema="token-lab.context.v1", model=study.paired.MODEL, effort="low", cases=rows,
                       protocol=study.paired.digest([(lab/f).read_text(encoding="utf8")
                                                     for f in ("context_study.py", "paired_run.py")]))
            report = root/"fixture.json"
            report.write_text(json.dumps(doc), encoding="utf8")
        gate = context_gate.read_study(report)
        if gate != call([skill/"skill_manage.py", "context-gate", "--report", report],
                        status=int(not gate["all_pass"])):
            raise ValueError("Skill gate disagrees")
        for fresh in (True, False):
            result = call([*cli, "import-context", report])
            if result["imported"] != fresh or result["gate"] != gate:
                raise ValueError("Study import mismatch")
        week = call([*cli, "weekly"])["current"]
        if week["context_studies"] != [gate] or week["total"] is not None:
            raise ValueError("Study double counted or mixed with production")
        call([*cli, "hooks", "--apply"])
        digest = call([*cli, "doctor"])["digest"]
        call([*cli, "runtime", "--mode", "compact", "--apply", "--expect", "0"])
        for project, (rev, path) in study.SOURCES.items():
            repo = root/project
            (repo/".git").mkdir(parents=True)
            (repo/".git/config").write_text('[remote "origin"]\n url = https://github.com/anan1999/'+project+'.git\n')
            call([*cli, "register", repo])
            data = subprocess.check_output(["git", "-C", roots[project], "show", rev+":"+path], timeout=15)
            source = repo/"sample.py"
            source.write_bytes(data)
            call([*cli, "remember", "test", "--source", source], repo, b"verified fixture")
            if call([*cli, "recall", "test", "--source", source], repo)["status"] != "matched":
                raise ValueError("Memory lookup failed")
            source.write_text("changed")
            if call([*cli, "recall", "test", "--source", source], repo)["status"] != "changed":
                raise ValueError("Stale memory")
            for r in gate["decisions"]:
                if r["project"] != "anan1999/"+project:
                    continue
                args = [*cli, "context", "--symbol", r["symbol"], "--limit", "65536"]
                excerpt = call(args, repo, data)
                if (excerpt["eligible"] != (r["verdict"] == "eligible")
                        or (excerpt["text"] == data.decode()) == excerpt["eligible"]
                        or not call([*args, "--known-excerpt", excerpt["excerpt_sha256"]], repo, data)["reused"]):
                    raise ValueError("Evidence scope mismatch")
            event = dict(session_id="fixture", turn_id=project, cwd=str(repo),
                         hook_event_name="UserPromptSubmit", prompt="Check a Python function")
            entry = root/"state/daily-v1/runtime_v2.py"
            out = subprocess.check_output([sys.executable, "-I", "-S", "-B", entry, digest], cwd=repo,
                                          env=env, input=json.dumps(event).encode(), timeout=15)
            note = json.loads(out)["hookSpecificOutput"]["additionalContext"]
            if "daily context" not in note or "daily recall" not in note or "Estimated scope" in note:
                raise ValueError("Missing compact hints")
        if (call([*cli, "route", "extract"])["harness"] != "local" or
                call([*cli, "route", "review", "--offline"])["harness"] is not None):
            raise ValueError("Offline route escaped")
        if call([*cli, "doctor"])["observed_policy"]["revision"] != 1:
            raise ValueError("Policy observation mismatch")
        call([*cli, "runtime", "--rollback", "--expect", "1", "--apply"])
        if call([*cli, "doctor"])["next_action"] != "verify_policy_on_next_submit":
            raise ValueError("Policy rollback was incorrectly reported as observed")
        return dict(synthetic=synthetic, projects=3, model_calls=0, cases=len(cases),
                    blocked=[r["symbol"] for r in gate["decisions"] if r["verdict"] != "eligible"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", type=Path)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    print(json.dumps(exercise(args.agent.resolve(), args.skill.resolve(),
                              args.report.resolve() if args.report else None)))

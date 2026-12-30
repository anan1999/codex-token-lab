"""Offline integration check for installed hooks and both skill choice CLIs."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import check_pairs
import paired_run
from skill_pairs import binding, load

TASKS = {"agentctl": "Check agentctl fallback limits",
         "skillctl": "檢查 skillctl 技能使用量",
         "codex-token-lab": "排查測試失敗日誌"}


def exercise(agent, skill, report=None):
    lab = Path(__file__).resolve().parent
    roots = {"agentctl": agent, "skillctl": skill, "codex-token-lab": lab}
    if report:
        check_pairs.verify(agent, skill, report)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        home = root / "codex"
        skills = home / "skills"
        env = dict(os.environ, CODEX_HOME=str(home), CODEX_THREAD_ID="trial")
        cli = [agent / "agentctl.py", "--home", root / "state", "--json", "daily"]

        def run(argv, data="", cwd=root):
            raw = subprocess.check_output([sys.executable, "-I", "-S", "-B", *argv] if argv[0] == script
                                          else [sys.executable, "-B", "-X", "utf8", *argv],
                                          cwd=cwd, input=data.encode(), env=env, timeout=30)
            return json.loads(raw)

        script = None
        run([*cli, "hooks", "--apply"])
        script, = (root / "state/daily-v1").glob("*/codex_daily.py")
        if not report:
            from test_skill_pairs import sample
            doc = sample()
            doc.update(started_ms=int(time.time()*1000), cases=[])
        for project, path in paired_run.SKILLS.items():
            name = Path(path).name
            guide = skills / name / "SKILL.md"
            guide.parent.mkdir(parents=True)
            text = (roots[project] / path / "SKILL.md").read_text(encoding="utf8")
            guide.write_text(text, encoding="utf8")
            if project == "codex-token-lab":
                helper = guide.parent / "scripts/first_error.py"
                helper.parent.mkdir()
                helper.write_bytes((lab / path / "scripts/first_error.py").read_bytes())
            if not report:
                for case in sample()["cases"]:
                    case.update(skill=name, project="anan1999/"+project,
                                skill_hash=sha256(text.encode()).hexdigest())
                    for arm, trial in case["arms"].items():
                        trial["binding"] = binding(doc, case, arm)
                    doc["cases"].append(case)
        if not report:
            report = root / "fixture.json"
            report.write_text(json.dumps(doc), encoding="utf8")
        measured = load(report)["runner"] == sha256((lab/"paired_run.py").read_text(encoding="utf8").encode()).hexdigest()
        run([*cli, "import-pairs", report])
        for project, task in TASKS.items():
            name = Path(paired_run.SKILLS[project]).name
            slug = "anan1999/"+project
            # A fixture origin keeps this test independent of fork remotes and CI credentials.
            repo = root / project
            (repo / ".git").mkdir(parents=True)
            (repo / ".git/config").write_text('[remote "origin"]\n url = https://github.com/'+slug+'.git\n')
            run([*cli, "register", repo, "--skill", name])
            for i, prompt in enumerate([task, "translate the greeting"]):
                choice = run([*cli, "suggest"], prompt, repo)["choice"]
                reader = run([skill / "skill_manage.py", "pairs", "--report", report, "--skills", skills,
                              "--suggest-for", slug], prompt)
                expected = name if not i else None
                helper = "first_error.py" if measured and not i and project == "codex-token-lab" else None
                if choice != reader or choice["selected"] != expected or choice["helper"] != helper:
                    raise ValueError(f"Routing mismatch for {project} case {i}: {choice} / {reader}")
                event = dict(session_id="trial", turn_id=project+str(i), cwd=str(repo),
                             prompt=prompt, hook_event_name="UserPromptSubmit")
                note = run([script], json.dumps(event), repo)["hookSpecificOutput"]["additionalContext"]
                if (name in note) != bool(expected) or ("first_error.py" in note) != bool(helper) or prompt in note:
                    raise ValueError("Hook recommendation mismatch")
        info = run([*cli, "doctor"])
        week = run([*cli, "weekly"])["current"]
        if (info["next_action"] != "submit_verified" or week["choices"] !=
                dict(observed=6, selected=3, helper=int(measured))):
            raise ValueError("Runtime or weekly attribution mismatch")
        return dict(projects=list(TASKS), choices=week["choices"], source="report" if measured else "fixture",
                    model_calls=0, version=info["observed_version"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", type=Path)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    print(json.dumps(exercise(args.agent.resolve(), args.skill.resolve(),
                              args.report.resolve() if args.report else None)))

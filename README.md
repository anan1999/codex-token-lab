# Codex Token Lab

[Do skills improve answers or save tokens?](cases/skill-pairs/README.md) · Six project scenarios, 14 subscription calls and a separate log-helper comparison.

[Daily Codex audit](DAILY.md) · Inspect measured Desktop and CLI usage by project, UTC day and ISO week.

[Audit protected dispatches](BUDGET.md) offline. Track reported tokens, stops and local reservations separately across Codex and OpenAI Responses.

Codex Token Lab compares short project instructions, routed skills, log helpers, and cross-session handoffs on small, controlled Codex tasks. It measures task correctness alongside token use. The [pilot results](RESULTS.md) varied by task, so use them to choose what to test on your own workload. The [research inventory](RESEARCH.md) documents the approaches behind the experiments.

## Live Pi vs Codex review

[Read the six paired reviews](cases/pi-codex-review/README.md) · [Inspect the measured records](cases/pi-codex-review/runs.json)

Both sides passed 6/6 on one public skillctl change. Pi used **30,493 total tokens** and Codex CLI used **123,207**. Pi disabled tools and discovery. The 75.25% difference describes this text-only setup. A different system context or a tool-heavy task can change the result.

## Try another harness

[Run a matched harness comparison](HARNESS.md) or [try the offline integration](https://github.com/anan1999/agentctl/blob/main/docs/harness-v1.md). Pass local adapter profiles explicitly. Existing Codex commands keep their default engine.

## Real project case study

[Reviewing a real skillctl update](cases/skillctl-review/README.md) took **37.03% fewer input tokens** when we supplied the changed lines instead of both complete skill folders. A scoped Git diff saved 36.98%. All nine live Codex reviews passed the same checks. The case includes per-run counts and a reproducible offline audit.

## Offline integration

Run `python benchmark.py --offline-demo` to print four **synthetic** records. This fixed example makes no model calls and writes no files. Add `--plan plan.json` to link a saved [agentctl](https://github.com/anan1999/agentctl) plan with [skillctl](https://github.com/anan1999/skillctl) fingerprints. Only the plan ID and selected skill names and hashes are copied. The benchmark keeps its own controlled fixtures and does not execute skills from the plan.

[Follow the offline walkthrough](https://github.com/anan1999/agentctl/blob/main/docs/integration.md) to compare two variants. Each invocation has a new batch ID. Keep comparisons within one batch. Every v1 record identifies the benchmark script, model, effort, task, variant and repeat. A nonzero exit leaves correctness unknown. Treat fixture checks separately from independent review.

## Scope

This repository compares a plain Codex run with a short `AGENTS.md`, a broad always-on skill,
conditionally routed skills with a bounded log helper, a quiet-test helper, and a separate
cross-session handoff. It measures token use **and** task correctness. These are small
controlled fixtures; results are not a universal claim about every repository or model.

The reusable configuration lives under `toolkit/`. Its short project guidance is the first
thing to try. The log skill is optional because a capable Codex run may already isolate the
error efficiently.

## Use inside Codex

1. Ask Codex to merge [`toolkit/AGENTS.example.md`](toolkit/AGENTS.example.md) into your
   project's `AGENTS.md`. Keep your existing repository rules and remove guidance that does
   not apply.
2. For large log files, ask Codex to copy
   [`toolkit/.agents/skills/failure-triage`](toolkit/.agents/skills/failure-triage)
   into your project's `.agents/skills/`. The bundled Python helper uses only the standard
   library; it runs from Codex when that skill is selected.
3. For long work that crosses sessions, copy
   [`toolkit/.agents/skills/session-handoff`](toolkit/.agents/skills/session-handoff)
   into the same skills directory and invoke it when you need a checkpoint. The
   [handoff template](toolkit/HANDOFF.example.md) shows the intended content.
4. Work normally in Codex. There is no separate agent service or replacement CLI.

Always inspect a downloaded script before adding it to a project. See [RESULTS.md](RESULTS.md)
for cases where extra instructions cost more than they save.

## Reproduce

Requirements: Python 3.10+, an authenticated Codex installation, and access to the selected
model. The benchmark invokes Codex; it does not replace Codex or run a separate agent.

```shell
python benchmark.py --model gpt-6-luna
```

For a second pass in reverse variant order:

```shell
python benchmark.py --model gpt-6-luna --tasks bugfix log-triage --variants targeted-skill broad-skill lean-agents baseline --start-repeat 2
```

The script creates an isolated folder per run under `runs/`, records Codex JSON events locally,
checks the resulting answer or code, and appends to `results.json` without replacing earlier runs. Each batch uses unique run folders. The default limit is 12 calls with a 180-second timeout per Codex call. Set `--max-runs` and `--timeout` explicitly for larger experiments. These local results and raw
events may contain environment details and are intentionally ignored by Git. `RESULTS.md`
contains the reviewed, shareable measurements.

The default command runs 12 Codex tasks and consumes account usage. For a small first check,
run `python benchmark.py --tasks log-triage --variants baseline lean-agents`.

## Measurements

- `input_tokens`: all input tokens reported by Codex, including cached input.
- `cached_input_tokens`: the cached subset of input tokens.
- `output_tokens` and `reasoning_output_tokens`: output measurements from Codex.
- `correct`: task-specific correctness check.
- `elapsed_seconds`: wall time, including tool calls.

Within a task, hold the model, reasoning effort, base fixture and local Codex setup fixed. The session-resume prompts differ by design. For other tasks,
the variant controls only project instructions, skills, and one bounded log helper. Since model
behavior varies, use repeated runs before making strong claims. Compare token use only among
variants that completed the task correctly.

[Check skill suggestions in all three projects without calling a model](DAILY.md).

[Six project questions used 18.90% fewer tokens with one lost check. See the benchmark and fallback.](cases/context/README.md)

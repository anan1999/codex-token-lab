# Daily Codex evidence

Read a private UTF-8 [agentctl report](https://github.com/anan1999/agentctl/blob/main/docs/daily.md) offline. No API key, model or running service is needed.

```sh
anan-agentctl daily report --limit 100 > daily.json
python daily_audit.py daily.json
skillctl daily --report daily.json
```

The audit groups sampled turns by project. It separates native hooks from protected CLI observations. A stopped turn is not a scored success. Missing usage stays unknown. The reported token sum covers only measured turns. Elapsed time sums observed durations, which may overlap. No prompts, answers or paths belong in the report. Keep even sanitized reports private.

## Paired skill checks

See [six project scenarios](cases/skill-pairs/README.md) for the fixed comparison, subscription guard, limitations and private weekly import. Routine hooks do not launch trials.

## Weekly evidence in v4

Use `anan-agentctl daily weekly` for the complete journal week. For a portable sample, run the commands above and inspect `weeks_utc`. The daily export includes only the selected most recent rows. Compare the same ISO week and report scope across tools.

- `reported_tokens` includes reconciled completed usage once. `reconciled_turns` counts the subset confirmed after an anomaly.
- `partial_turns` and `partial_tokens` are observed interruption evidence, excluded from completed totals. A missing count remains null. Measured, partial and unmeasured buckets partition the sample.
- `completed_coverage_percent` divides measured completed turns by stopped turns. A week without any stops has no coverage percentage.

The integration exercise runs the three checkouts with disposable state. It checks a weekly aggregate and injects synthetic v4 counters to prove the readers keep 110 completed tokens separate from 110 interrupted tokens. No private transcript or claim of savings is part of the fixture.

## Three-project smoke test

Run against trusted GitHub checkouts with the original GitHub origins. This test creates a temporary registry and disposable hooks file, runs the packaged observer directly and checks both consumers. It never edits your hook configuration or exercises Codex trust.

```sh
python daily_exercise.py ../agentctl ../skillctl .
```

During development, three single-turn Codex subscription reviews of public source excerpts used the protected CLI. The checks extracted the grant cap from agentctl, the version from skillctl and the daily report schema from Token Lab. All three answers matched their expected literals. This is a small integration smoke test. It cannot establish cost savings, general coding quality or activation of desktop hooks.

| Project | Input | Output | Total |
| --- | ---: | ---: | ---: |
| agentctl | 16,214 | 6 | 16,220 |
| skillctl | 16,768 | 9 | 16,777 |
| codex-token-lab | 16,419 | 10 | 16,429 |
| All | 49,401 | 25 | 49,426 |

Model requested for each was gpt-6-luna at low effort, with 90 seconds per CLI invocation and no resubmissions. Input counts include the CLI context. This table contains aggregate observations, not replayable traces or proof of billing. The offline exercise covers event handling separately.

## Native Codex hook check on Windows

After reviewing the three commands in Codex, we tested project recognition in fresh read-only Codex CLI sessions. The first agentctl check missed its context and produced no journal row. The user hook hit its 3-second timeout during shell startup. We increased the Windows UserPromptSubmit and Stop limits to 10 seconds. Codex caps Interrupt at 3 seconds.

With that change, a new check in each of the three repositories returned the expected project and both suggested skill names. Each produced one stopped hook row. All three rows had unknown token counts. They are separate from the protected CLI measurements above. We did not exercise a real interruption, desktop UI submission or skill execution in this check. The [setup guide](https://github.com/anan1999/agentctl/blob/main/docs/daily.md) explains how to check your own installation.

## Phase 1.5 Desktop reconciliation

For a trusted checkout, follow the [Desktop setup and upgrade steps](https://github.com/anan1999/agentctl/blob/main/docs/daily.md#desktop-usage-and-read-evidence). With the new hooks reviewed and the origin opted in, new Desktop turns are checked automatically. To import recent turns from an existing conversation, run `anan-agentctl daily sync --limit 2` from its Codex shell tool, then export a fresh report. Keep reports private.

The offline audit accepts v1 and v2. It shows projects, UTC start dates and ISO weeks within the exported sample. `measured_turns` includes protected CLI usage and verified Desktop samples. Missing, pending, interrupted and inconsistent Desktop samples are outside the token total. `desktop_status` shows coverage. `cache_percent` uses detailed input only. Do not add cached input to input or reasoning output to output. An empty sample cannot establish zero use.

### What we observed

Two consecutive completed turns from a real Desktop conversation contained 86 and 11 usage events. Each sum matched its cumulative delta. The next open turn stayed pending. Importing the same three records again kept three distinct rows. These are reconciliation checks, not a savings benchmark. The prior CLI-only table above is a different sample. A historical import does not demonstrate that the client invoked a trusted hook.

The offline exercise also checks both consumers against a synthetic Desktop sample. It expects 110 total tokens from 100 input and 10 output, including 75 cached and 3 reasoning tokens. Successful skill file read evidence is reported separately from suggestions.

## Local Git and recovery

v3 adds pseudonymous project IDs and the `recovered` source. Existing v1 and v2 reports still work. Days and ISO weeks use the original turn start, even if reconciliation happened later. `recovered` counts recovered rows. `recovered_verified` and `recovered_tokens` cover only those with verified counters. These tokens already contribute to `reported_tokens`. Absent evidence remains unknown.

Use `anan-agentctl daily doctor` to inspect the current thread before running `anan-agentctl daily report`. A report can reconcile missing completed turns in a bounded recent window. A recovered row cannot show that a hook fired. Aliases remain linkable on the same installation. Never publish raw reports.

## Phase 1.9 · Check skill choices across all three projects

```sh
python exercise_choices.py ../agentctl ../skillctl
python exercise_choices.py ../agentctl ../skillctl --report /private/new-run/results.json
```

Both commands run offline. The first uses synthetic counters. The second checks a trusted local [paired study](cases/skill-pairs/README.md) against its original inputs and needs the pinned history. The study must still be inside the 90-day window and the current public guides must match. Temporary origins and a private skills directory isolate the exercise from user configuration. Each project gets a relevant task and an unrelated translation request. The test compares the installed hook output, the agentctl preview, the skillctl reader, version diagnosis and the weekly counts. Neither passing the fixture nor replaying a historical study proves native Desktop activation or a new model outcome.

The Phase 1.9 replay of the original private report selected all three relevant guides in the matched public checkouts, abstained on all three unrelated tasks and suggested one log excerpt. The hook and both previews agreed on six decisions. This check made no model calls and measured no additional token savings.

## Phase 2 · Cross-project acceptance

See the [context study and regression](cases/context/README.md). Run `python exercise_pipeline.py ../agentctl ../skillctl` with full trusted checkouts for an offline integration check. It pins the original sources and synthesizes counters, including a deliberate lost check. Add `--report /private/study/results.json` to compare against existing measurements. The exercise checks the stable entry and profile revision, evidence reuse, project memory invalidation, a blocked case, subscription-only routing and weekly attribution. It never submits a model turn.

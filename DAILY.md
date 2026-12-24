# Daily Codex evidence

Read a private UTF-8 [agentctl report](https://github.com/anan1999/agentctl/blob/main/docs/daily.md) offline. No API key, model or running service is needed.

```sh
anan-agentctl daily report --limit 100 > daily.json
python daily_audit.py daily.json
skillctl daily --report daily.json
```

The audit groups sampled turns by project. It separates native hooks from protected CLI observations. A stopped turn is not a scored success. Missing usage stays unknown. The reported token sum covers only measured turns. Elapsed time sums observed durations, which may overlap. No prompts, answers or paths belong in the report. Keep even sanitized reports private.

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

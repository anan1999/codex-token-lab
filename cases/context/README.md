# Fewer tokens, with one lost check

On six definition-level code questions the full-file input scored **24/24** using **119,355** model tokens. Selected definitions scored **23/24** using **96,799**. That is 22,556 fewer tokens (18.90%) with one regression. The gate rejected the blanket switch. The affected skillctl question stays on full context.

| Repository and definition | Full tokens | Focused tokens | Saved | Correct fields | Decision |
|---|---:|---:|---:|---:|---|
| agentctl · reason | 18,579 | 16,335 | 2,244 | 4 → 4 | Eligible |
| agentctl · route | 18,591 | 16,413 | 2,178 | 4 → 4 | Eligible |
| skillctl · strict_equal | 21,573 | 16,411 | 5,162 | 4 → 4 | Eligible |
| skillctl · _answer | 21,598 | 16,367 | 5,231 | 4 → 3 | Blocked, field 2 |
| codex-token-lab · grade | 19,506 | 15,668 | 3,838 | 4 → 4 | Eligible |
| codex-token-lab · execute | 19,508 | 15,605 | 3,903 | 4 → 4 | Eligible |

The lost field asked about the return value for an empty item. No response was retried. The five passing pairs alone used 97,757 versus 80,432 tokens (17,325 fewer, 17.72%). That subset was selected after measurement. Reusing the original full answer for the blocked case would save 14.52% across these six questions. That is a retrospective calculation, not a separate run.

| Counter | Full | Focused |
|---|---:|---:|
| Uncached input | 119,171 | 77,415 |
| Cached input | 0 | 19,200 |
| Output | 184 | 184 |
| Total | 119,355 | 96,799 |

The two Token Lab excerpts received cached input. Cache is counted once. These numbers include CLI context. They do not predict cost, account credits, a weekly saving, or correctness on edits involving other files.

## Method

The [runner](../../context_study.py) pins three public Git revisions, six questions and four exact fields per response. Each pair used gpt-6-luna at low effort under the Codex subscription. The second question per project reversed order. The full file or a line-labelled Python definition was the only requested input difference. Each condition ran once. The runner allows 12 calls, 90 seconds per turn and 20 minutes overall. It stops on missing counters, quota, invalid output or failure. The [gate](../../context_gate.py) checks the fixed metadata fingerprint and evaluates individual outcomes. Results require a trusted local source.

## Reproduce

Run from Token Lab with full trusted clones containing the pinned history and matching agentctl implementation. Preview and verification work offline.

```sh
python context_study.py ../agentctl ../skillctl
python exercise_pipeline.py ../agentctl ../skillctl
python context_study.py ../agentctl ../skillctl --verify /private/study/results.json
python exercise_pipeline.py ../agentctl ../skillctl --report /private/study/results.json
```

To intentionally generate new measurements, first check a protected home with `anan-agentctl budget status --check-codex`. Run `python context_study.py ../agentctl ../skillctl --live /private/new-study` using a new private folder outside Git. Keep results private. Synthetic CI never runs this mode. A later run may differ.

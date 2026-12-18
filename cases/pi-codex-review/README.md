# Pi and Codex on one skillctl review

**Both harnesses passed 6 of 6 reviews.** Pi used 30,493 tokens and Codex CLI used 123,207 across those six calls each. The difference was 92,714 tokens (75.25%). These were two ways to run the same subscription model on one short, self-contained review. This is not an estimate for general coding work.

[12 measured records](runs.json) · [Runner](../../pi_review.py) · [Scoring](../../skill_review.py) · [Offline audit](../../check_pi_review.py) · [Pi adapter](https://github.com/anan1999/agentctl/blob/68afc055e5fce110fa386517870b667f834fef49/agentctl_data/pi_adapter.mjs)

## What the reviewer had to do

We replayed the [skillctl-manager update](https://github.com/anan1999/skillctl/commit/b4416d6e63ccf0ac5de1f34c7fb3b4b95cf37a0c) from the [previous review](../skillctl-review/README.md). The reviewer had to distinguish the added file from the modified file, list seven new task verbs and answer three questions about retries, installation and native harness execution. The same exact-set and boolean checks graded every response. An extra field, duplicate verb, wrong type or malformed answer fails. There were no quality regressions under these checks.

Each harness received the same user prompt and JSON schema for a given evidence format. Neither received a reference answer. The three formats were the full changed-files array from skillctl inspect, a scoped Git diff and the two complete skill folders. Each pair ran twice with the order reversed. Both sides started fresh on every turn. The order and prompt digests are recorded for each run. We did not reuse the earlier experiment's counts.

## Results

Each evidence row sums two turns per harness. Changes are relative to Codex. Input includes its cached subset. Total adds output once.

| Evidence | Codex input | Pi input | Input change | Codex total | Pi total | Total change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| inspect | 33,662 | 2,819 | -91.63% | 33,861 | 2,935 | -91.33% |
| git-diff | 33,696 | 2,842 | -91.57% | 33,883 | 3,006 | -91.13% |
| snapshots | 55,286 | 24,436 | -55.80% | 55,463 | 24,552 | -55.73% |
| all | 122,644 | 30,097 | -75.46% | 123,207 | 30,493 | -75.25% |

Output alone was 563 tokens for Codex and 396 for Pi. The input gap ranged from 15,420 to 15,429 tokens per pair. It stayed nearly constant as the supplied text grew. That pattern is consistent with different startup context, but the experiment did not isolate individual instructions or tool definitions.

A separate practical result holds within each harness. Switching from full folders to the skillctl diff saved about 10,810 input tokens per review in both environments. For a task that already has all necessary evidence, try narrowing the input first.

## Limits and accounting

- Windows, Codex CLI 0.177.0-alpha.2.1 and Pi SDK 1.5.0 on Node 22.23.4. Both used ChatGPT subscription authentication with `gpt-6-luna` and low reasoning requested. Pi checked the effective session model and level. The native CLI was explicitly configured. The CLI usage stream does not independently attest the backend model build or effective effort.
- Pi used an in-memory session with no tools, extensions, automatic skills or project context. Codex ran ephemeral, read-only, ignoring user configuration and rules. The runner rejected observed tool use. The harness system prompts, tool descriptions and other startup context were **not** held constant.
- Pi's provider usage separates noncached input, cache reads and cache writes. The adapter sums those once and checks input plus output against the provider total. The CLI reports inclusive input. No inference about subscription quota, billing, latency or cache discounts follows from the token percentages.
- Six pairs cover one underlying task, three input formats and two orders. They are repeated observations, not six independent tasks. Editing, tool selection, long conversations and actual skill-following quality were outside the test.
- Published data is limited to counters, timings, identifiers, hashes and verdicts. The audit rebuilds prompt fingerprints and recomputes totals and pairings. It cannot regrade unpublished responses or authenticate model calls.

## Reproduce without a model

Use a clean, trusted skillctl checkout at `1425718560e1e63d3f4220bee39c3ab1b5275a29` with full history. For the comparison CLI use agentctl at `68afc055e5fce110fa386517870b667f834fef49`. Run these commands in the Token Lab root.

```sh
python -B -X utf8 pi_review.py ../skillctl
python -B -X utf8 check_pi_review.py ../skillctl ../agentctl
python -B -X utf8 ../agentctl/agentctl.py --json compare cases/pi-codex-review/runs.json --token-lab --task skillctl-review --harness-variant inspect --baseline codex --candidate pi --min-pairs 2 --max-regressions 0
```

## Optional new measurement

First configure the [Pi subscription profile](https://github.com/anan1999/agentctl/blob/68afc055e5fce110fa386517870b667f834fef49/docs/pi-adapter.md) and check Codex CLI ChatGPT login. Use a fresh private output directory. The following command runs up to twelve turns against your subscription, with a 90-second limit per invocation. It stops on missing evidence or execution errors and never resubmits failed jobs. Counts can vary with client versions, session context and model responses.

```sh
python -B -X utf8 pi_review.py ../skillctl --pi ../pi-benchmark.json --live ../private-paired-run
```

## 繁體中文摘要

同一個 skillctl 修改，兩邊各做 6 次文字審查，全部通過。Pi 的總 Token 少 75.25%。兩邊的啟動內容不同，Pi 關閉工具與自動探索。這個結果適合評估「把資料備齊後交給模型審查」的情境，無法直接推論日常開發、修改檔案或執行測試也會省下相同比例。

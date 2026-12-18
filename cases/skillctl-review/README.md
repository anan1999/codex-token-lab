# How many tokens does a skill update review need?

**A diff saved 10,811 input tokens per review against sending both complete versions.** For this change, a regular Git diff worked just as well. All nine live Codex responses passed the same checks.

[Raw counts for each run](runs.json) · [Review prompt and scoring](../../skill_review.py) · [Offline audit](../../check_review.py) · [Original change](https://github.com/anan1999/skillctl/commit/b4416d6e63ccf0ac5de1f34c7fb3b4b95cf37a0c)

## What changed

A maintainer reviewing the [skillctl-manager](https://github.com/anan1999/skillctl/tree/b4416d6e63ccf0ac5de1f34c7fb3b4b95cf37a0c/skills/skillctl-manager) update needed to know what the new task workflow would do. The update modified `SKILL.md` and added `references/task-trials.md`. The other six files were unchanged. We replayed the real change from [376d9eb](https://github.com/anan1999/skillctl/commit/376d9eb28713ca2f867a74c58314e6fe9ca2781a) to [b4416d6](https://github.com/anan1999/skillctl/commit/b4416d6e63ccf0ac5de1f34c7fb3b4b95cf37a0c).

The reviewer had to identify both paths, distinguish additions from modifications, list all seven new task verbs and answer three questions. Does a run allow retries? Does adoption immediately install the skill? Does the prototype invoke a native harness? The verifier required the exact sets and three false answers. It rejected duplicates, wrong paths, extra fields and non-boolean answers.

## Results

Each row totals three calls. Input includes its cached subset. Total adds input and output once. Reasoning tokens are already included in output.

| Evidence | Correct | Input | Cached input | Output | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| snapshots | 3/3 | 87,584 | 0 | 284 | 87,868 |
| inspect | 3/3 | 55,151 | 16,128 | 298 | 55,449 |
| git-diff | 3/3 | 55,193 | 0 | 285 | 55,478 |

| Comparison | Input saved | Mean saved per review | Reduction |
| --- | ---: | ---: | ---: |
| snapshots → inspect | 32,433 | 10,811 | 37.03% |
| snapshots → git-diff | 32,391 | 10,797 | 36.98% |
| git-diff → inspect | 42 | 14 | 0.08% |

Including outputs, the snapshot-to-inspect reduction was **36.90%**. The inspect responses used 14 more output tokens across the three calls. Only the final inspect call reported a cache hit. The measurements cannot establish a billing, quota or latency saving.

| Repeat | Call order | Snapshots input | Inspect input | Git diff input |
| --- | --- | ---: | ---: | ---: |
| 1 | snapshots → inspect → git-diff | 29,196 | 18,385 | 18,399 |
| 2 | inspect → git-diff → snapshots | 29,194 | 18,383 | 18,395 |
| 3 | git-diff → snapshots → inspect | 29,194 | 18,383 | 18,399 |

**Practical takeaway.** If both copies are in Git, start with a scoped Git diff. For an installed skill outside Git, `skillctl inspect --source ... --diff --json` can provide comparable evidence. Read more context when the question depends on unchanged files.

**繁體中文摘要**　同一筆真實更新，三種輸入各審查三次，九次都答對。相較貼上兩版完整技能，改傳 skillctl 的差異內容，每次少用 10,811 個輸入 Token。和 Git 差異相比平均只差 14 個。這筆更新只有兩個檔案異動，其他任務的節省幅度仍需各自測量。

## Method and limits

- Measured on 2026-12-18 (Taipei), Windows, Python 3.11.2, Codex CLI 0.177.0-alpha.2.1, ChatGPT login, `gpt-6-luna`, low effort. Each call used an ephemeral, read-only CLI session with user config disabled, the same question and answer schema, and a 90-second timeout. No tool calls or retries occurred.
- **snapshots** included every file in the two versions of the skill folder. **inspect** supplied the whole `upstream_changes` array from skillctl v0.1.0 with the older folder as the upstream. **git-diff** supplied the scoped patch from Git. The experiment varied only the evidence supplied to the reviewer. The runner prepared evidence outside the measured turn.
- Usage came from one `turn.completed.usage` event per call. Each case occupied each order position once. Percentages use summed counts over matched successful pairs. [agentctl](https://github.com/anan1999/agentctl/tree/v0.5.0) checked the pairings. The records have no agent plan or loaded skills. The skill was review material.
- This is one retrospective, structured review repeated three times. It does not measure routine coding sessions, native skill use, general review quality or the benefit of automatic routing. A reviewer with Git access may already send only the patch. Token counts include CLI overhead and may vary by environment.
- The published records contain counts, timings, experiment IDs and hashes. No machine paths, account or session identifiers, raw events or model responses are included. Offline verification checks internal consistency. It cannot independently authenticate the original model events.

## Reproduce

From the Token Lab repository root, clone the trusted comparison tools into a separate directory. Keep skillctl history available for both commits.

```sh
git clone --branch v0.1.0 https://github.com/anan1999/skillctl.git ../case-skillctl
git clone --branch v0.5.0 https://github.com/anan1999/agentctl.git ../case-agentctl
python check_review.py ../case-skillctl ../case-agentctl
```

This offline command rebuilds the three inputs, checks hashes, verifies the nine measurements and recomputes all three comparisons. To inspect a single pair of strategies, run

```sh
python ../case-agentctl/agentctl.py compare cases/skillctl-review/runs.json --token-lab --task skillctl-review --baseline snapshots --candidate inspect --min-pairs 3 --max-regressions 0
```

### Optional live replication

The following command consumes Codex subscription usage. It requires the selected model, ChatGPT login, a compatible CLI and a new output directory. It attempts at most nine calls and stops on inconclusive execution. The offline CI never invokes this mode.

```sh
python skill_review.py ../case-skillctl --live runs/new-review
```

Compare your own `runs/new-review/results.json` with the same command above, replacing the input file. Keep separate batches separate.

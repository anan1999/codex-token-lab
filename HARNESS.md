# Harness benchmarks

[Pi vs Codex on a real skillctl change](cases/pi-codex-review/README.md) uses a text-only review with supplied evidence. The [Pi adapter](https://github.com/anan1999/agentctl/blob/main/docs/pi-adapter.md) cannot edit files or inspect a workspace, so use the dedicated review runner for this adapter. The general fixture commands below require adapters with access to the fixture files.

The default engine remains the local Codex CLI. An explicitly selected [Harness Adapter v1](https://github.com/anan1999/agentctl/blob/main/docs/harness-v1.md) can run the same fixtures in a different harness. Use only reviewed local executables. They inherit your account's permissions and environment. A temporary fixture directory does not provide OS isolation.

## Compare two adapters

[Start with the offline example](https://github.com/anan1999/agentctl/blob/main/examples/harness_demo.py) for a synthetic run without model calls. For a real experiment, substitute two trusted profiles declaring `benchmark`, their IDs, and one model available to both. Review the call budget and account usage before execution.

```sh
python benchmark.py --adapter alpha.json --against-adapter beta.json --model MODEL --tasks log-triage --variants baseline --repeats 2 --timeout 120 --max-runs 4 --prepare-only
```

Remove `--prepare-only` to execute. Two profiles × two repeats × one variant × one task consume four adapter calls. Both calls in a pair use fresh identical fixture layouts, the same prompt, requested model and low reasoning effort. The adapter must report matching actual model and effort. Each invocation has its own job ID and result path. The adapter owns child-process cleanup and any internal model call budget. No adapter invocation is retried automatically.

Use the batch ID at the beginning of a run ID to select the comparison.

```sh
anan-agentctl compare results.json --token-lab --batch BATCH_ID --task log-triage --harness-variant baseline --baseline alpha --candidate beta --min-pairs 2 --max-regressions 0
```

For a single harness, omit `--against-adapter` and compare variants with the existing command. A plan explicitly bound to a harness can only be used with that harness. Omit the plan or use an unbound plan for the paired path. The plan's skill fingerprints are attribution metadata. The benchmark does not install those skills.

## Interpretation

- A profile must declare whether its results are synthetic. Mixing synthetic and real profiles in one pair is rejected.
- A missing or mismatched result, a nonzero process exit or a timeout leaves correctness unknown and makes the adapter command fail. Read the per-run result for details.
- The lab grades the fixture independently of any adapter quality claim. Adapters return their answer in `final` for diagnosis tasks. File tasks must change the fixture in the working directory.
- Optional usage comes from the adapter. A missing token count stays unknown. Only correct pairs with reported input counts contribute to savings. Token accounting and caching can vary across harnesses. Compare the same accounting definitions.
- Keep local profiles, results, prompts and traces private. Fixtures currently exercise the repository's existing instruction layouts. Differences in how a harness discovers these files are part of the experiment.

## 繁體中文

先用 `--prepare-only` 確認測資和呼叫上限，再選擇是否執行兩個本機 adapter。使用相同模型、推理強度和題目，以 `--harness-variant` 固定方案。若無法證實模型或推理強度，這一組不能算通過。離線範例只驗證協定，不代表實際模型成效。

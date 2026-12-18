# Audit protected routing

Use [agentctl protected routing](https://github.com/anan1999/agentctl/blob/main/docs/budget.md) and [skillctl receipt inspection](https://github.com/anan1999/skillctl/blob/main/docs/budget.md) with a common private `AGENTCTL_HOME`. The default is `~/.config/agentctl`.

Run this from Token Lab with two trusted sibling checkouts. It calls their local CLIs, checks a Codex preview and proves an unfunded API task stops without an answer. No API key or model is needed.

```sh
python budget_audit.py --exercise ../agentctl ../skillctl
```

For your own records, supply UTF-8 JSON files from one agent home. Keep answers in a separate directory. Use only one receipt per dispatch.

```sh
python budget_audit.py first.json second.json
```

The audit groups reported tokens from completed calls by harness and counts previews, stops and non-refundable local holds. Unknown usage remains null. Exit 1 means a recorded stop, 2 means invalid input, and 0 means the audit completed without a recorded stop. Preview results alone cannot establish success. The offline exercise expects one stop and exits 0 when it is handled correctly.

A protected home blocks live benchmark, Pi and skill review commands because their adapters can make unmetered calls. Offline demos, fixture preparation and historical evidence checks remain available. The historical audits remove exactly the added CLI safety check when reconstructing the original runner text for hashing. New live receipts still hash the complete current runner. No published measurements have been changed.

A receipt cannot authenticate a billing source, settle a charge or prove quality. Budget holds are conservative. Provider billing pages remain authoritative.

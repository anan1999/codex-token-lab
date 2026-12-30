# What did three project skills change?

In this six-scenario run, the two manager guides raised the number of correct answers at the cost of more input. The log helper was the only intervention that reduced total tokens. With the same failure-triage guide and all eight checks passing in both conditions, selecting the relevant log window saved **9,902 of 42,927 tokens (23.07%)**.

| Project skill | Control → treatment | Checks | Total tokens | Saved |
|---|---|---:|---:|---:|
| agentctl-manager | No supplied guide → guide | 4 → 8 / 8 | 32,500 → 34,766 | −2,266 (−6.97%) |
| skillctl-manager | No supplied guide → guide | 3 → 8 / 8 | 32,497 → 35,438 | −2,941 (−9.05%) |
| failure-triage | No supplied guide → guide | 7 → 8 / 8 | 42,657 → 42,927 | −270 (−0.63%) |
| failure-triage | No supplied guide → guide + excerpt | 7 → 8 / 8 | 42,657 → 33,025 | +9,632 (+22.58%) |
| failure-triage | Guide → guide + excerpt | 8 → 8 / 8 | 42,927 → 33,025 | +9,902 (+23.07%) |

The last two rows reuse the same calls. Never add their savings together. All 14 measured calls used **253,810** tokens including the CLI context, cached input and output. Cached tokens are already included in input. The study does not estimate cost or subscription allowance.

## Tasks and results

Each prompt requests four short answers. Every correct field earns one point. Below are the control and guide scores with the optional helper score. No previously correct check was lost.

| Task | Control | Guide | Guide + excerpt |
|---|---:|---:|---:|
| Phase ordering and fallback limits | 2 | 4 | — |
| Independent acceptance and comparison flags | 2 | 4 | — |
| Update preview and local edits | 1 | 4 | — |
| Usage refresh and unknown evidence | 2 | 4 | — |
| Checkout error, line and missing setting | 4 | 4 | 4 |
| Noisy failing test, location and values | 3 | 4 | 4 |

The [runner](../../paired_run.py) fixes the questions, answer keys, input revisions and call order. It uses [agentctl-manager](https://github.com/anan1999/agentctl/blob/ef0c1d11077f886b6f80118f25af50f21878eb32/skills/agentctl-manager/SKILL.md), [skillctl-manager](https://github.com/anan1999/skillctl/blob/5238da3261f21a483d752631a68a5b4e0d7f6aa5/skills/skillctl-manager/SKILL.md) and [failure-triage](https://github.com/anan1999/codex-token-lab/tree/a25256ab757c17ae8559d5ba2264de51c2b6c715/toolkit/.agents/skills/failure-triage). The last two scenarios use a 300-line service window and a normalized 303-line failing test log from the lab fixtures. The local first-error helper selects an excerpt before inference. The comparison includes model tokens only.

All calls requested `gpt-6-luna` at low effort through Codex with a ChatGPT subscription. The order reverses on the second case for each skill. The only difference in a guide pair is the supplied SKILL.md text. The helper contrast keeps the text and changes the evidence window. The trials exercise project-specific knowledge and diagnosis on controlled inputs. They do not establish native skill loading, real deployments, typical weekly savings or statistical significance. Two cases per skill and one response per condition are a small sample. Test your own workload before changing defaults.

## Reproduce privately

Use trusted full Git clones with the pinned revisions available and the same protected agent home. Run from the lab checkout. Preview creates disposable fixtures and runs a deliberately failing local test without inference.

```sh
python paired_run.py ../agentctl ../skillctl
python check_pairs.py ../agentctl ../skillctl
```

The second command checks the cross-project contract with temporary synthetic data. CI never starts a live trial. To run a new batch intentionally, first review your local protection and choose a new private output folder outside Git.

```sh
anan-agentctl budget status --check-codex
python paired_run.py ../agentctl ../skillctl --live /private/new-run
python check_pairs.py ../agentctl ../skillctl --report /private/new-run/results.json
skillctl pairs --report /private/new-run/results.json --skills ../skillctl/skills
anan-agentctl daily import-pairs /private/new-run/results.json
anan-agentctl daily weekly
```

Live execution requires an already protected home and the agentctl subscription guard before every turn. The limit is 14 calls, 90 seconds per generation, and a 20-minute batch deadline. A provider, quota, validation or timeout failure stops the batch with no automatic retry. Incorrect answers remain scored. Missing evidence is inconclusive. The report checks task and prompt hashes and both readers. A local file is not authenticated, so use only results you trust. Keep raw run files and your weekly report private.

The public tables are summaries. Answers, transcripts, private batch identifiers and local paths are excluded. A new batch may produce different answers or token counts.

# Local model evaluation

One current set of prompts, provider definitions and results is kept here. Earlier raw ledgers remain in the private LaCie evidence archive and Git history, not duplicate fixtures. Scores are tool/chat passes; historical versions used different exposure contracts.

| Version | 0.5B tools/chat | 4B tools/chat | 1.7B tools/chat | Change |
| --- | --- | --- | --- | --- |
| v1 | 14/20; 4/5 | 14/20; 4/5 | 14/20; 4/5 | Split routes and unsupported sentinel |
| v2 | 12/20; 2/5 | 18/20; 3/5 | 16/20; 2/5 | First unified tool set |
| v3 | 12/20; 4/5 | 19/20; 4/5 | 20/20; 3/5 | Correct tool metadata and general chat guidance |

The earlier qualified main run froze the v3 tool prompt unchanged and adds a short factual Blossom prompt only to text-only chat and strips tool-call markup from model prose before display. Raw provider answers remain scored as raw model output; stripping never creates a tool call or turns a failure into a successful tool result.

That earlier main run exposed the same eleven existing Read tools plus create, tool_choice=auto, and 128 tokens. The five chat cases use the production text-only prompt, no tools and the production 1024-token limit. All use Jinja/model template, four threads, context 8192 and reasoning disabled. Historical chat scores used tool-enabled turns, so current chat scores are a different mode, not evidence of model improvement under identical conditions. Twenty tool cases, five chat cases and three unsupported probes; no executor runs. Exact arguments are scored. Kernel OS name is uname -s, not the kernel version.

Keep 1.7B unless 4B wins by three tool cases. No capped, missing, malformed or unmeasured turns may pass the gate. For this rerun the requested 1.7B target is 20/20. Text-only chat must pass at least 4/5, including chat-os. Model effects still need a click and prepared-request binding. This small sample does not prove general correctness or prompt-injection resistance.

Rerun: python3 scripts/qualify_model_tools.py --model-dir /path/to/verified/models --output /path/to/new-empty-evidence

## Current frozen-tool / factual text-chat result

| Model | Tools | Text chat | Capped turns |
| --- | --- | --- | --- |
| Qwen2.5-0.5B-Instruct | 12/20 | 4/5 | 0 |
| Qwen3-4B-Instruct-2507 | 19/20 | 5/5 | 0 |
| Qwen3-1.7B | 20/20 | 5/5 | 0 |

1.7B remains selected. The tool prompt SHA-256 is `3cb9544c9f41a9770d89885d5e3b79b1cf3b83ba2e7f48b92c3fb9217a44ce77`. Tests compare source prompts and fixture bytes with the per-model `qualification_inputs` hashes emitted by the evaluator; changing a prompt or fixture requires a new measured receipt. Raw provider replies remain in results; display stripping never rescues a wrong tool choice.

Four fact-sheet/tool-prompt experiments were rejected (1.7B: 19/20, 18/20, 18/20, 16/20). Their input hashes and raw ledgers are archived outside the repo fixtures in the LaCie evidence folder. The final design leaves the qualified tool prompt untouched and adds facts only to the distinct text-only chat prompt.

## Local coarse-tool pivot — 2026-12-12 (not qualified)

The current local fixture retains the same 30 requests, five chat cases and three negative controls. It exposes 23 tools, including code-expanded organize/move_matching/trash_matching. The tool loop stops after one action, an identical repeated call, or three turns. Tool turns remain capped at 128 tokens; no executor runs in this evaluation. The former qualified main results remain in Git history and the historical table above; they do not qualify this changed prompt/schema.

| Prompt v2 coarse iteration | Total (need 28/30) | Original (need 19/20) | Chat | Negative controls | Capped |
|---|---|---|---|---|---|
| 1 | 27/30 | 18/20 | 5/5 | 3/3 | 0 |
| 2 | 26/30 | 18/20 | 5/5 | 3/3 | 0 |

`results-aarch64.json` records the second, final attempt with exact input hashes. The existing passing-receipt assertions must fail for these results: no thresholds or assertions were weakened. No further tuning or Daily deployment occurred. Complete inputs and raw ledgers are stored in the local LaCie task evidence.

## Single structured-surface run — 2026-12-12 (failed)

Tool prompt v2 was unchanged (SHA-256 `2e7dd701cd9989c0ccae4c039c3f9ecec72b62e31c8203ae7adeaed0d7cba1e9`). The surface exposed 20 tools with typed root/relative paths and removed overlapping read, move and Trash model aliases. The sole measured run scored **17/30**, original **16/20**, chat **5/5**, negatives **3/3**, capped **0**. No deployment or additional inference run occurred.

Two recorded failures require care: `create` has an old fixture expecting `hi` although the explicit request says `hi.`; `create-containing` exposed a code-side delimiter bug inside quoted text. The latter was fixed and unit tested after the run, without re-scoring or re-running inference. Even crediting both would be 19/30 and original 18/20, still below both thresholds. The main failure is repeating the root inside the relative path. Raw results and exact evaluated inputs are preserved; current corrected code is not qualified by that run.

## Final string paths — 2026-12-12 (preservation draft, unexposed)

Offline replay of pivot r1/r2/surface-final: 23/30 (15/20 baseline), 22/30 (15/20), 16/30 (15/20), all negatives 3/3 and caps 0. Replay rejects removed aliases and old argument shapes; it makes no model calls. The single real string-path run scored **26/30**, baseline **19/20**, chat **5/5**, negatives **3/3**, caps **0**, against the new >=27/30 bar. It failed.

`workspace_agent()` and the runtime prompt retain the original 12-tool/v1 surface. The new catalogue is explicit qualification-only code. The exporter uses that catalogue and the unchanged v2 prompt. Current results retain the failed gate; no additional tuning/run or Daily deployment followed. See [the evidence report](../../../docs/evidence/2026-12-12-folder-tools-qualification.md).

## Owner-accepted offline replay and future fixture

The repaired parser replays the stored string-path real-run outputs at **29/30**,
original **19/20**, negatives **3/3**, no caps. No model call was made. The raw
measured result remains 26/30 in results-aarch64.json. The separate
results-offline-replay.json pins original requests/results and current parser.
The future create-containing case now says `Make quote.txt with the text "another containing word"`;
it has not been freshly generated. Daily alone enables folder_tools; packaged
default remains off. Visible organise/click/Undo passed with independent identity/hash checks; Daily was shut down cleanly.

## Forgiving create: parser deployed separately from candidate model schema

`provider.json` is the unchanged Daily model surface (SHA-256
`5bcf0e016886897db670fa273071d88d310f5de82be3e1e79dab016c5e0921ba`).
`provider-create-candidate.json` is the distinct, unexposed `path` schema measured
by the manual exporter/evaluator. It is not selected by production dispatch.
The original 20 remain first; two new create cases make 32 tool cases, followed
by five chat and three negative controls. The original allowance of at most
three tool misses is retained (29/32), with original >=19/20 and no capped turns.

One fresh 1.7B run: **28/32**, original **18/20**, chat **5/5**, negatives **3/3**,
zero capped turns. **Failed**. The typo-create case chose Workspace/Desktop.txt;
the Shopping List case passed. Other misses were os-alt, memory-alt and
folder-rename. Raw replies and exact original inputs remain in the receipt and
LaCie archive. No prompt tuning, rerun or retroactive score repair followed.
The historical offline 29/30 record is not this measurement or qualification.

The owner chose to deploy only deterministic parsing/names, keeping the Daily
model schema unchanged. The scenario runner records raw model proposals; it
does not exercise the deterministic parser, approval or Undo.

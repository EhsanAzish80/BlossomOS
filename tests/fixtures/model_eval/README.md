# Local model evaluation

One current set of prompts, provider definitions and results is kept here. Earlier raw ledgers remain in the private LaCie evidence archive and Git history, not duplicate fixtures. Scores are tool/chat passes; historical versions used different exposure contracts.

| Version | 0.5B tools/chat | 4B tools/chat | 1.7B tools/chat | Change |
| --- | --- | --- | --- | --- |
| v1 | 14/20; 4/5 | 14/20; 4/5 | 14/20; 4/5 | Split routes and unsupported sentinel |
| v2 | 12/20; 2/5 | 18/20; 3/5 | 16/20; 2/5 | First unified tool set |
| v3 | 12/20; 4/5 | 19/20; 4/5 | 20/20; 3/5 | Correct tool metadata and general chat guidance |

Current run freezes the v3 tool prompt unchanged and adds a short factual Blossom prompt only to text-only chat and strips tool-call markup from model prose before display. Raw provider answers remain scored as raw model output; stripping never creates a tool call or turns a failure into a successful tool result.

Tool and unsupported cases see the same eleven existing Read tools plus create, tool_choice=auto, and 128 tokens. The five chat cases use the production text-only prompt, no tools and the production 1024-token limit. All use Jinja/model template, four threads, context 8192 and reasoning disabled. Historical chat scores used tool-enabled turns, so current chat scores are a different mode, not evidence of model improvement under identical conditions. Twenty tool cases, five chat cases and three unsupported probes; no executor runs. Exact arguments are scored. Kernel OS name is uname -s, not the kernel version.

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

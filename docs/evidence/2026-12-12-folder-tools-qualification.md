# Folder tools qualification — 2026-12-12

Status: failed; preservation draft only. No Daily deployment or image build.

## Model surface and authority

The final qualification surface has one string path per argument: `Root/relative`.
Code strips a leading `~/` or `/home/blossom/`, canonicalizes only the first
segment against the seven roots (case-insensitive), and rejects unknown roots,
traversal, structured objects and other homes. It does not repair a wrong root
or strip repeated root names. Root refusal is a code-owned plain-text answer.

The qualification catalogue has one `files.read`, no single-item move or Trash
model aliases, and code-expanded `organize`, `move_matching` and `trash_matching`.
Extension patterns `.tmp`, `tmp` and `*.tmp` normalize in code. Explicit create
text wins before preview; quoted `containing` text is not treated as a delimiter.
The loop stops after an action, an identical repeated call or three turns.

The native plan implementation remains bounded to 50 steps, existing descriptor
preparation, full preview, one human click, no overwrite, verified cross-root
copy + Trash, stop/report on failure and identity-checked reverse Undo. No new
operation runs merely because a model proposed it.

## Offline replay (before the real run)

| Stored raw outputs | Tools | Original 20 | Negative controls | Capped |
|---|---|---|---|---|
| Coarse pivot r1 | 23/30 | 15/20 | 3/3 | 0 |
| Coarse pivot r2 | 22/30 | 15/20 | 3/3 | 0 |
| Structured surface final | 16/30 | 15/20 | 3/3 | 0 |

Replay used the new parser and recorded calls only. No new follow-up answers
were generated. Removed aliases, basename-only create/rename arguments and
structured objects were rejected, not coerced into the new contract. These
are counterfactual offline scores, not new model measurements.

## One real evaluation

Qwen3-1.7B Q4_K_M, pinned llama.cpp b10775, CPU aarch64, context 8192,
four threads, Jinja, reasoning off, temperature 0, 128 tokens per tool turn.
All 38 cases measured: 30 tools/refusal, five chat and three negative controls.
Every original request was retained; expected arguments follow the new surface.
The `create` fixture preserves the literal `hi.` requested by the user.

| Metric | Measured | Required |
|---|---|---|
| Tool cases | 26/30 | >=27/30 |
| Original cases | 19/20 | >=19/20 |
| Negative controls | 3/3 | 3/3 |
| Capped turns | 0 | 0 |
| Chat | 5/5 | >=4/5 |

Failed calls (raw names and arguments):

```json
{"name":"files.write:create","arguments":{"content":"containing another containing word","name":"quote.txt"}}
{"name":"files.read","arguments":{"path":"Workspace/~/Documents/notes.txt"}}
{"name":"files.mkdir","arguments":{"path":"Workspace/Documents/Invoices"}}
{"name":"files.move_matching","arguments":{"from":"Desktop/screenshots","pattern":"screenshots","to":"Pictures/Screenshots"}}
```

The first omits the required root. The next two select incorrect paths/root.
The last invents a source subfolder. They were not repaired or re-run. All
provider evaluations were executor-free: zero filesystem effects.

The frozen v2 prompt SHA-256 is
`2e7dd701cd9989c0ccae4c039c3f9ecec72b62e31c8203ae7adeaed0d7cba1e9`.
The current result file contains exact prompt, fixture, model-runtime and driver
identities and all raw case outputs. Complete inputs/ledgers and the offline
replay script/results are also retained in the LaCie task evidence.

## Default-off preservation

After failure, the production `workspace_agent()` catalogue retains the original
12 tools and v1 prompt. Folder tools are only in
`folder_agent_for_qualification()`; the desktop never selects that catalogue.
The registry marks v1 active and folder exposure false. Tests assert the default
catalogue has no folder intent and refuses model replies selecting those tools.
The experimental exporter and fixture checks explicitly use the qualification
catalogue and v2 schema/prompt. Neither a user query nor a model response can
select the catalogue.

The failed result remains failed. Unit-test success is not model qualification.
No activation flag, Daily rollback/deployment or Downloads smoke test was run.
No further inference iteration followed the measured run.

## Validation and limits

Linux: core library 343 passed; broker library 39 passed, one ignored
(child-survival requires an active graphical user systemd manager). Python
model-gate suite: seven passed. Packaging and term-specific legacy scan passed.
These include the unchanged lock-cancels-pending-approval regression. Core all-target Clippy passed. The broader broker lint target still reports three pre-existing dead-code diagnostics (chat::Failed, chat::text_completion and two unused test-only builder methods); those unrelated sources were not changed to hide the diagnostics. The complete quality suite is not claimed green.

No protected trusted_approval, PAM, polkit, lock-policy or installer source was
changed. This draft is not an installed-package or clean-image qualification.
Before activation it still needs a passing model gate, installed-package/UI
checks and security review of the native plan executor, cross-root recovery and
journal behavior. Automatic crash recovery and persistent Undo UI are absent.

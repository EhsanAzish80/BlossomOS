# Folder tools qualification — 2026-12-12

Status: owner accepted the offline replay follow-up below. Draft PR; Daily-only flag enabled. Visible organise/click/Undo smoke passed. Daily shut down cleanly. No image build.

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

## Owner-accepted parser follow-up and Daily deployment

No additional inference/evaluation run was made. The stored real-run replies,
scored against their original requests with the repaired parser, score **29/30**,
original **19/20**, negatives **3/3**, capped **0**. This is an offline replay,
not a new model measurement. `results-aarch64.json` retains the measured 26/30.
`results-offline-replay.json` records both source hashes and the repaired parser.
The remaining miss is the old create-containing reply's rootless `quote.txt`.

The future fixture now asks `Make quote.txt with the text "another containing word"`.
That rewrite was not applied retroactively to the stored generation. Parsing
now starts at an embedded `~/`, and drops a redundant `Workspace/` only when
followed by another allowed root. `move_matching` uses the parent when the
source ends in its literal alphanumeric pattern word. Recorded raw failures
have regression tests; containment checks remain in force.

The single controlling feature is `/etc/blossom-os/model-profiles/features.json`,
`folder_tools`. Packaged default is false. Missing, malformed or unsafe config
fails closed to false. Daily alone has true, selecting the folder catalogue
and unchanged frozen v2 prompt. Setting false and restarting the broker disables
it. The model cannot select this flag. The new private journal directory is
`~/.local/state/blossom-plan-journal`; the existing root-owned audit directory
was not re-owned or weakened.

Daily has core 0.9.0-21, shell 0.9.0-30 and GNOME integration 0.1.0-25.
Package hashes and installed broker hashes were checked; no replaced/deleted
Blossom executable remained running. The ARM64 package build and scoped tests
passed (broker: 40 passed, one ignored; Python model gate: eight passed).
Packaging/legacy checks passed. Full quality and a clean image are not claimed.

Rollback: `Rollback before folder tools 2026-12-12` beside Daily on LaCie.
UTM save-state failed and left an orphan paused QEMU process. The rollback is
explicitly crash-consistent, not a clean-shutdown backup. Both rollback and
Daily disks passed `qemu-img check` before the fresh boot. Normal owner login
was used; no password or login policy changed.

Two unique test files were seeded in otherwise empty Downloads; their identities
and hashes were captured. The owner entered `organise my Downloads by type`, clicked Approve, then
clicked Undo because UTM ignored automated input. The visible card showed all
four concrete steps and the plan digest. The UI reported four of four completed
and verified. Independent checks confirmed both files moved into PDF/TXT with
unchanged inode/SHA-256, then Undo restored both original files and removed both
created folders. The before/after folder listing matched. Only the two guarded
test fixtures were cleaned up. JSON proofs are retained on LaCie in the task's
`daily-evidence/` directory and in the guest qualification directory.

Daily was powered off with guest systemctl; UTM confirmed stopped. The draft
remains unmerged. No image build or new evaluation ran. Two presentation defects
remain recorded for review: the expanded plan card still has a stale “One new
file” summary below its correct complete four-step list; after successful Undo,
the result header says “Verified local read.” Neither is treated as fixed here.

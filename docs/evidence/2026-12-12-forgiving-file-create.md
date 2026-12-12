# Forgiving file creation — parser-only deployment

The owner requested tolerant positive create syntax and human file names, then
explicitly separated deployment from the failed candidate model schema.

## Deployment scope

Parser verbs: create/creat/crate/make/new/write, with optional a file/note/text
file and called/named forms. On/in/to [my] root locations are case-insensitive;
root authority still comes from ROOT_NAMES and the shared folder path parser.
Bare names select Workspace; missing extensions gain .txt. Quoted straight or
curly payloads and containing/with/with the text/that says/saying preserve the
user's content. Ambiguous alternatives fall through to the model; clear escapes
and invalid names refuse. Unquoted routing-looking payload suffixes are treated
as ambiguous rather than silently moving content into a path.

Names allow Unicode alphanumeric characters, spaces, capitals and . _ - ( ),
with no normalization or case folding. Leading dot, trailing space/dot, slash or
backslash in a basename, controls/bidi controls, and more than 255 UTF-8 bytes
are refused. Existing nested parents are resolved beneath the held root with
openat2/no symlinks; their identities are rechecked before publication.
A renamed parent now refuses instead of writing into its old held location.
No parent directories are invented or created by a create request.

Click, canonical binding, no overwrite, verification and guarded latest-action
Undo are unchanged. Existing-file or missing/unsafe-parent feedback is explicit.
The approved seven-folder Tier 1 exception remains in ADR-0045. PAM, polkit,
trusted_approval.rs, lock policy, installer and runtime attestation are untouched.

## Model isolation and honest evaluation

The exact deployed model fixture remains provider.json, SHA-256
5bcf0e016886897db670fa273071d88d310f5de82be3e1e79dab016c5e0921ba.
Production definitions match it in a hash-pinned unit test. Model-created files
retain their old Workspace-only, lowercase/64-byte name contract. The new path
key is rejected by production decoding. Only parser-matched requests gain the
new names/paths; the tool prompt stays frozen.

The proposed path schema is provider-create-candidate.json and an explicit
manual exporter helper, never selected by production. Its one fresh 1.7B run
scored 28/32 tools, original 18/20, chat 5/5, negatives 3/3 and zero capped turns.
Required: 29/32 and original 19/20, so the gate remains FAILED. Four misses:
os-alt chose uname, memory-alt emitted JSON text instead of a tool call,
folder-rename gave wrong paths, and typo-create chose Workspace/Desktop.txt.
Shopping List passed. These are real model mistakes, not silently repaired
scores. No further inference run or prompt tuning followed. The owner chose
parser-only deployment while this schema stays unexposed in the draft.

All 40 raw outputs, original inputs/driver, hashes and cache state are retained
on LaCie. Moving the candidate JSON into its separate source fixture did not
change its measured bytes. Archived input is named provider.json as in the
actual run. The hash wrapper now measures the explicit candidate; an unchanged
key was tested to SKIP while retaining exit 1 for the failed gate. Existing
failure/cap/negative assertions remain, with fixture counts adapted to 32 tools.

## Validation

ARM64 core 354 passed; production broker 40 passed, one ignored. Existing lock
cancellation, click/no-polkit and Tier 2 authentication boundary tests passed.
Core all-target Clippy -D warnings passed. Python model-gate eight tests and the
existing packaging checks passed. The table covers sixteen phrasings plus bare
Workspace default, ambiguity, escapes, unsafe names and UTF-8 byte boundaries.
Disk regressions cover exact human names/content, no effect before click,
existing-file refusal, nested parent changes and Undo. Three requested examples
are added to scenarios/create.txt; two are in the scored candidate fixture.

Packages core 0.9.0-24 and GNOME integration 0.1.0-28 installed in the disposable
VM. Both broker copies have SHA-256
d4441e0165652e07979efef215945f52979a6e0b3884d11e15b4110b52998fe1.
No new CI gate, clean image build or full-CI-green claim. Daily deployment passed after the owner shut down through GNOME. The complete
UTM bundle was cloned to `Rollback before forgiving create 2026-12-12.utm`;
qemu-img check reported no errors. Daily now has core 0.9.0-24 and GNOME
integration 0.1.0-28, matching the broker hash above. Services were restarted,
the existing folder-tools setting was preserved, and no Blossom executable
was marked deleted. The finished disposable build VM was shut down.

Visible smoke tests remain pending. UTM dropped characters from injected
typing, so that attempt is not counted as a parser test; the owner is entering
the exact request through the normal UI. Production model schema is unchanged.


### Daily visible smoke results

The owner entered the exact typo request. The card visibly showed Parsed
directly, txt.md, /home/blossom/Desktop and hello world (11 bytes). The owner
confirmed creation and Undo. For Shopping List, the owner completed approval
before inspection; the editor visibly showed Shopping List.txt in ~/Desktop
with exactly milk, eggs. The owner then confirmed Undo. These are UI and
owner-confirmed results; subsequent UTM exec filesystem probes returned empty
output and are not counted as independent on-disk hash verification.

Observed display limitation: GnomeApprovalCard.qml:35 still says in Workspace
while the explicit destination path correctly says Desktop. No policy or
model-schema change was made during the smoke. The plain model fallback
check passed: Explain what RAM is in one sentence produced a Local model ·
text only answer explaining RAM, with no approval card. The owner entered
the request; the reply was inspected visibly. Daily is left running for owner
use. The PR stays draft and unmerged; no further model evaluation was run.

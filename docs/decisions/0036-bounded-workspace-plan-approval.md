# ADR-0036: Bounded workspace plan approval

- Status: Accepted
- Date: 2026-10-01
- Accepted: 2026-10-01 as the prerequisite for deterministic workspace organization
- Owners: Project maintainers

## Accepted implementation clarification: 2026-10-01

The first resolver retains the workspace root and unique involved directory
authorities, not one descriptor per source file. It permits at most 64 retained
directories per plan, one pending plan per peer and four pending plans globally.
Admission is reserved before resolution. This bounds plan-owned descriptors to
approximately 260 plus fixed broker overhead instead of allowing 32 plans to
consume roughly 8,000 descriptors.

Before the first effect, execution reopens and verifies every source through
its retained parent and verifies every destination precondition. If any check
fails, nothing runs. Multi-file moves are not one atomic transaction: after
execution starts, the executor writes and synchronizes the inverse journal
record before each effect, executes in order with
`renameat2(RENAME_NOREPLACE)`, and stops at the first failure. It reports the
exact completed count, failing effect and bounded reason. Completed effects are
left in their verified post-move state with a separately approved undo
available; v1 does not perform surprise automatic rollback.

Different paths that resolve to the same device and inode are overlapping
authority and are rejected during preparation. Each source and destination
must share the retained workspace filesystem device. The complete, unelided
effect list remains the unit of password-backed approval. This clarification
supersedes the automatic-rollback wording below where the two conflict.

## Context

Blossom currently approves one prepared effect at a time. That is appropriate
for creating a single workspace file, but it does not scale to useful file
organization. Asking for a password for every move would train people to
approve prompts without reading them, while allowing a model or shell client to
submit a mutable batch would destroy the exact-effect guarantee established by
ADRs 0031, 0032 and 0034.

The intended investigative-workflow direction separates observation,
interpretation and authority:

1. trusted local code observes bounded workspace facts;
2. optional local models may propose labels or a grouping scheme;
3. trusted code constructs an exact list of filesystem effects;
4. the broker displays and retains that exact prepared plan;
5. one password-backed decision approves only that plan; and
6. trusted code executes, verifies and records the result.

Observed metadata, model labels and model-generated folder names are not
authority. File content may contain adversarial instructions. A plan must remain
safe even when every label or grouping suggestion is wrong.

ADR-0020's general orchestration plan remains limited to 16 heterogeneous
steps, with policy and approval evaluated per step and no automatic rollback.
This ADR defines a different, narrower transaction type: up to 128 homogeneous
workspace organization effects under one fixed capability, one workspace root
and one exact preview. Its single plan approval and code-owned rollback do not
authorize approval reuse or automatic rollback for general orchestration.

## Decision

### First capability

The first plan-capable release supports deterministic workspace organization by
observed facts only. It may propose regular-file moves and renames based on:

- a bounded content digest for duplicate detection;
- a locally observed file type, with the detector and observation source shown;
- bounded filename patterns; and
- available filesystem or embedded metadata dates, labelled by their source.

These observations are evidence, not guaranteed truth. Embedded dates and type
detection may be absent, ambiguous or forged. Ambiguous items remain in place
and appear under `Needs review`; Blossom does not silently guess.

Duplicate detection is report-only in the first release. It never deletes,
deduplicates, replaces or moves a file merely because its digest matches
another file.

Embeddings, learned classifiers, document-content extraction and LLM-generated
group names are outside this ADR's first implementation. They may later supply
untrusted labels or schemes, but they may never construct or execute effects.

### Closed plan shape

A plan is a non-empty, canonically serialized list of at most 128 effects. The
only admitted effects in the first release are:

- create one workspace-relative directory beneath a retained existing parent;
  and
- rename or move one regular file between workspace-relative paths on the same
  mounted filesystem.

A created directory has exactly one safe path component. Nested organization
is represented by ordered directory effects, each depending on its parent.
Plans never remove a pre-existing directory or delete a regular file.

Every prepared effect contains trusted, derived fields that wire input cannot
supply:

- the retained workspace root identity and mount identity;
- the source parent and destination parent authorities;
- the normalized source and destination paths;
- the source device, inode, size, modification time, change time and content
  digest observed during preparation;
- the destination non-existence observation;
- the proposal origin and observation sources; and
- a stable effect identifier used only within the plan.

The plan also contains its schema version, creation and expiry times, effect
count, plan origin, and a digest over the complete canonical serialization.
List order is significant and is included in the digest.

Wire types contain only the user's request or untrusted proposals. Domain plan
types do not implement `Deserialize`, `Clone` or public constructors. One
trusted resolver is the only bridge from proposals to a prepared plan.

### Preparation and retained authority

Admission capacity is reserved before the resolver opens files or directories.
The prepared plan owns the capacity reservation and all retained authority by
value. Denial, cancellation, expiry, peer disconnect, authentication failure
and replacement remove the plan from the store; Rust ownership then closes its
descriptors and returns its capacity automatically.

The broker permits one pending plan per peer and a small global number of
pending plans. The descriptor budget is derived from the maximum effect count
and is enforced before preparation. Capacity exhaustion fails closed, does not
evict an existing plan, and is visible in the activity surface.

Preparation resolves every path beneath the retained workspace root without
following symlinks. It rejects special files, mount crossings, duplicate source
paths, duplicate destinations, source/destination overlap that would make plan
order ambiguous, undeclared parent dependencies and any path outside the
workspace. A destination must either have a retained existing directory parent
or depend on an earlier directory-creation effect. Directories themselves are
not moved in the first release.

### Exact plan preview and decision

The broker-owned approval window shows the original request and the complete
ordered effect list. It shows full workspace-relative source and destination
paths without elision, the number of unchanged `Needs review` items, conflicts,
the plan origin and expiry. A summary never substitutes for the complete list.

The window supports keyboard navigation, search within the visible plan and a
clear `Approve this plan once` action. Search and scrolling change only the
presentation; they cannot alter the retained plan or its digest.

The client returns only the opaque request identifier and exact preview digest.
The broker performs one PolicyKit `auth_self` challenge for the uniquely
verified active local graphical session and binds success to that request and
plan digest. `auth_self_keep` is forbidden. A late authentication result loses
to expiry. Denial and cancellation remain unauthenticated.

One successful password challenge authorizes one consumption of the stored
prepared plan. The shell never returns an effect list, replacement plan or
filesystem path with its decision. Replays, mutated digests, stale requests and
cross-peer decisions are rejected.

### Execution and change detection

Execution consumes the stored prepared plan by value. It never resolves a new
plan from wire input and never asks a model to repair a stale plan.

Before the first effect, trusted code preflights every source through the
retained workspace and parent authority and compares every recorded identity
field and content digest. It rechecks that every destination is absent, beneath
the same workspace root and on the same filesystem. Any mismatch stops the
plan before the first effect. Each effect is checked again immediately before
its own execution; a later failure stops the remaining plan.

Each directory is created relative to retained authority with no replacement,
then opened and verified before a dependent move may use it. Each move uses the
platform's no-replace atomic rename operation relative to retained directory
descriptors. Execution never invokes a shell, follows a symlink, overwrites a
destination, copies across filesystems or deletes file content.

Linux does not provide a general rename-by-open-file-descriptor operation. A
same-user process can race a directory entry between the final identity check
and `renameat2`. The executor therefore verifies the moved object immediately
after every rename. An identity mismatch triggers rollback and an
`indeterminate` result; it is never reported as success. This residual
same-user race is part of the known trust gap and must be stated in evidence.

### Journal, rollback and verification

Before the first move, trusted code durably writes an encrypted, content-free
transaction journal on the state partition. The journal contains the plan
digest, ordered relative paths, identities, lifecycle state and integrity
chain. It never stores file contents, extracted text or model prompts.

The inverse journal entry for an effect is written and synchronized before that
effect starts, then marked completed and synchronized after verification. On
failure, completed effects remain visible and the result states the exact
completed count, failing effect and bounded reason. The user may request undo,
but v1 does not automatically run compensating effects.

A plan is `verified` only when every destination contains the expected identity
and digest, every source path is absent, the workspace and mount identities are
unchanged, and the committed journal record is durable. Partial execution,
failed verification or incomplete rollback can never become success.

Undo is a new plan, not an unchecked journal replay. Trusted code reads the
committed journal, resolves and revalidates the inverse effects against current
state, displays the complete inverse plan and requires a new password-backed
approval. If any destination has changed, a restored source name is occupied or
a plan-created directory is no longer empty, undo stops and reports the
conflict without overwriting or removing anything.

### Audit and privacy

Audit records contain the plan digest, effect count, origin, lifecycle result,
verification result and bounded conflict codes. They do not contain filenames,
paths, file contents, extracted text, embeddings or folder names.

The approval preview necessarily displays paths to the local user, but neither
the shell activity projection nor persistent audit becomes a file inventory.

Future embedding caches are sensitive derived material. A later ADR must define
their encrypted storage, receipt-bound model identity, content-hash binding,
invalidation, deletion and background-ingestion limits before they are added.

## Alternatives considered

### Approve every move separately

Rejected for organization plans. It creates approval fatigue and makes it hard
to understand the overall transformation. Individual effect approval remains
appropriate for isolated actions.

### Approve a summary and generate moves afterward

Rejected. The user would approve a concept rather than exact effects, leaving
the model or resolver free to change the plan after authorization.

### Treat an undo journal as automatic authorization

Rejected. Workspace state may change after the original plan. Undo therefore
requires the same preparation, full preview and fresh approval as any other
effectful plan.

### Begin with embeddings or classifiers

Rejected. Deterministic organization delivers useful behavior while exercising
the plan, rollback and verification machinery without introducing derived-data
storage or model-correctness questions.

## Qualification requirements

Before the plan executor is enabled, tests must prove:

1. the preview digest changes for any effect, order, path, identity, origin or
   expiry change;
2. wire input cannot supply roots, identities, digests, modes, destinations or
   retained authority;
3. traversal, absolute paths, symlinks, special files, mount crossings,
   duplicate sources, duplicate destinations, existing destinations and plans
   over the effect limit fail before authentication;
4. one password challenge consumes exactly one stored plan, while mutation,
   replay, cross-peer decisions and late authentication produce zero effects;
5. source changes, hard-link content changes, destination creation and parent
   substitution between preparation and execution fail closed;
6. each admitted move uses no-replace atomic rename and no shell or generic
   command executor;
7. injected failure after every possible effect boundary stops later effects,
   reports the exact verified completed count and leaves a durable inverse
   record from which a separately approved undo plan can be prepared;
8. verification cannot report success for partial execution, identity drift,
   missing durability or incomplete journal state;
9. undo is prepared as a fresh inverse plan, refuses changed files and
   collisions, and requires another password;
10. deny, cancel, expiry, authentication failure, replacement and disconnect
    return descriptor and plan capacity to baseline;
11. audit fixtures contain no content, prompt or path values, while the
    recovery journal contains paths only inside its authenticated encrypted
    payload and leaves no plaintext temporary file; and
12. the approval accessibility gate exposes every full source and destination
    path, the total effect count, plan origin, expiry and all conflicts without
    elision.

The installed Linux gate must additionally exercise interruption and restart
recovery from each durable journal state. A manual desktop check must confirm
that a person can inspect a maximum-size plan and that each new plan prompts for
its password again.

## Consequences

This design makes a bounded group of moves one understandable authorization
unit without granting the model batch filesystem authority. It also adds
substantial transaction, recovery and interface work before file organization
can ship.

The first useful version is deliberately deterministic and conservative.
Items may be left in `Needs review`, duplicate handling is informational, and
some otherwise valid organization requests will be refused when they cross a
filesystem or cannot be made collision-free. Those refusals are preferable to
silent guesses or irreversible effects.

## Folder execution addendum — 2026-12-12

The desktop executor admits at most 50 regular-file move/rename/Trash and mkdir steps, using the existing proposal/prepared-plan types and folder-descriptor budget. Model-visible roots are defined once in `folder_tools::ROOT_NAMES`. The broker receives separate binds for those seven roots plus code-owned Trash and encrypted journal state; it does not receive the whole home. The legacy resolver keeps its same-mount rule. The folder wrapper may enter each explicit root bind, retaining `RESOLVE_NO_XDEV` below it.

Same-root moves use `renameat2(RENAME_NOREPLACE)`. Cross-root files use a temporary destination, fsync, complete size/SHA-256 verification and no-replace publication, followed by a verified copy of the original into freedesktop Trash before removing the claimed original. The preview says “copy + trash original.” Copied files are limited to 2 GiB each and 5 GiB of source data per plan; directory moves are refused. All plans also have a 5 GiB source-verification budget, checked from metadata before hashing, so a giant sparse file cannot monopolize the broker. Copies preserve the source group, ordinary permissions, POSIX access ACL and modification time, refusing if these cannot be preserved; other extended attributes, inode identity and hard-link relationships are not preserved. Folder names, exact operations, source identities, Trash destinations/identities and limits are bound by the canonical prepared-plan digest.

All sources and existing destinations are checked before the first effect; retained and newly created folder paths are revalidated at execution. Each effect has an encrypted, synchronized write-ahead record. Execution stops at the first failure and reports completed and indeterminate steps separately; it never claims atomic multi-file execution. Undo reverses the completed prefix only after checking target identities/digests, Trash metadata and vacant original names. Removal of created copies uses claim/verify quarantine; directory removal requires emptiness. No overwrites or forced recovery. The newest create or plan owns the one peer-bound, current-session Undo. The journal survives restart, but automatic crash recovery/persistent Undo UI is not implemented.

Read observations are untrusted model input, not instructions or authority. At most three model turns run with the existing 128-token cap per tool turn. Reads run inline, and an identical repeated call stops the loop immediately. Folder groups use code-expanded files.organize, files.move_matching and files.trash_matching, rather than model-enumerated plans. Expansion inspects immediate regular files only, fails on a truncated listing or over 50 steps, groups by extension or UTC modification month, and prepares every concrete mkdir/move/Trash step through the same resolver. Empty matches show no approval card. Explicit single-file operations remain available; all effects wait for the separate click card. Lock cancellation, Tier 2 authentication and installer policy are unchanged.

Qualification status: the two coarse-pivot model runs failed (27/30 with 18/20 baseline; 26/30 with 18/20 baseline). Both had 3/3 negative refusals and zero capped turns. This addendum describes local work in progress, not a qualified or deployed Daily feature.

The final local surface uses one model-facing files.read, no single-file move/Trash aliases, structured root/relative paths, and code-owned extension normalization. Explicit user create text overrides generated content before preview. Its single model run failed (17/30, baseline 16/20, negatives 3/3, no caps); no Daily deployment followed. This remains unqualified local work.

Final string-path qualification scored 26/30 (baseline 19/20, negatives 3/3, no caps), below the revised >=27/30 bar. The work is preserved in a draft with the new folder catalogue unexposed to desktop model turns. The shipped workspace catalogue and v1 prompt remain selected; only explicit qualification/export code can select the experimental catalogue. No Daily deployment followed.

Owner follow-up: the string-path parser repairs were accepted after offline replay
of the stored real run (29/30, baseline 19/20, negatives 3/3, no caps); no new
inference was run. Historical failures above remain historical. The root-owned
`model-profiles/features.json` folder_tools flag defaults off in packages and is
on only in Daily for owner testing. The unchanged v2 prompt is selected only
with that flag. Visible installed-package organise/click/Undo passed with independent inode/hash checks; Daily was shut down cleanly. See the
2026-12-12 folder-tools evidence report.

# Explicit create in permitted folders — 2026-12-12

The owner reported failure for both an unnamed Desktop text-file request and
`Create Desktop/hello.txt containing hello world`. Creation had only supported
Workspace; uppercase `Create` also bypassed the literal deterministic recognizer.
No model tuning is used for this repair.

Explicit `create Root/name containing content` (also `please create` and
`can you create`, case-insensitive prefix/root) selects one ROOT_NAMES root and
an existing validated basename. Unqualified names still select Workspace.
Quoted explicit content is preserved through the existing content resolver.
Missing names, unknown/outside roots, traversal and nested paths get plain
feedback; invalid matched syntax never falls back to the model. Nested creates
remain unsupported; names retain the existing lowercase/64-byte restrictions.

The owner explicitly approved a Tier 1 exception for create in the seven roots;
ADR-0045 records it. The catalogue owns both the unchanged Reversible tier and
AllowedUserRoots scope. The service derives the absolute root from its trusted
Workspace configuration, then reuses the existing descriptor creator, canonical
prepared request, full preview, one click, no-overwrite publication and independent
verification. The chosen root is rechecked before preparation/click and after
execution, and retained for the peer-bound latest-create Undo. Changed targets
or roots refuse Undo; nothing is forced. No broader home bind was added.

This is a deterministic-route extension. The model-facing create schema stays
Workspace-only; the tool prompt and model runtime/registry are unchanged. No new
model evaluation or improved model score is claimed. Free-form requests outside
the supported positive syntax remain subject to current model limitations.

Validation: macOS core suite 298 passed. ARM64 Linux core 349 passed; production
broker 40 passed, one ignored. Regressions cover all seven roots, no create
before click, centralized no-polkit Tier 1 dispatch, correct content/destination,
Undo, changed-file refusal, root replacement/symlink refusal, and invalid-input
feedback without model repair. Existing lock/authentication broker tests passed.
Python model-gate and packaging checks passed. Exactly the two reported requests
are retained in scenarios/create.txt. Protected trusted_approval.rs, PAM, polkit,
lock and installer sources were not changed. No new CI gate or image build.

Disposable installed-package check: core 0.9.0-23 and GNOME integration 0.1.0-27
installed; both broker copies have SHA-256
`981f4f10a0eb6d5565deb123479ced5ac90c061a5b74160877f7a700ccafe999`.
All build output/package evidence is on LaCie. The initial shutdown correctly
refused while the owner was logged in and was not forced. After the owner shut
Daily down, UTM confirmed stopped; a full APFS-cloned rollback named
`Rollback before seven-folder create 2026-12-12` was made, and qemu-img check found
no disk errors. Daily was restarted and those two packages installed successfully.
Installed broker hashes matched the disposable check; the folder-tools flag was
preserved true, and the stale/deleted-executable scan passed.

The owner submitted the Desktop request and reported it worked. By inspection
time the owner had also used Undo: the visible client said “The most recent file
action was undone” and Files showed Desktop empty. A separate filesystem check
confirmed both named smoke destinations (hello.txt and blossom-create-check.txt)
were absent. The pre-Undo file content was not independently captured in this
manual check; exact content and changed-file refusal are covered by the Linux
regressions above. Installation log/exit and post-Undo proof were saved on LaCie.
Daily remains running for owner use. The PR remains draft and unmerged.

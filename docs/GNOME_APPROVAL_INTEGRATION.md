# GNOME approval integration

The local GNOME profile uses an ordinary Qt request window and the existing full approval preview. The broker remains the authority for typed requests, policy, approval binding, authentication, execution and verification. GNOME renders its own password dialog.

## Pending approval cue

A system-installed GNOME Shell extension draws the fixed cue below the panel, above the password modal dimming layer. It calls ReadApprovalPending1(version), authenticated with the existing same-UID D-Bus peer check. The response is one uint64 deadline. It contains no preview, request ID, token, file path or content. Only approvals whose deadlines remain live contribute to it. Reads cannot approve, create or prolong a request.

The extension addresses the current unique owner of org.blossomos.Shell1. It clears the cue on owner loss or replacement and on deadline expiry. A short timeout may preserve the last verified deadline while authentication is running. The broker dispatch loop remains responsive during authentication. The extension is active only in GNOME's user session mode, so it does not draw over the lock screen.

The Qt client renders the preview supplied by the broker. Its fixed header and the panel cue are cues, not an unforgeable secure-attention path. The cue helps distinguish a pending Blossom request from a dialog triggered by another application. A same-user attacker able to replace desktop extensions or impersonate the session-bus service can imitate it. The password and exact-effect binding remain essential. The cue does not authenticate arbitrary windows.

## Missing authentication agent qualification

A separate test extension unregisters GNOME's actual polkit component while leaving the graphical session active and unlocked. The probe requires polkit preflight to return authorized=false, challenge=true for the verified session process. It then submits an approval and requires zero effects and executor starts. The test extension restores the agent on disable.

That extension and probe belong only to disposable qualification overlays. The image recipe rejects a missing-agent extension or a qualification polkit rule in its assembled root. No production bypass is added.

## Local qualification sequence

1. Full Linux workspace tests and source checks.
2. Installed packages with the real cue and agent-loss test.
3. A fresh ARM64 disk assembled from the pinned Arch Linux ARM rootfs, frozen package databases, signed package cache and source-built Blossom packages.
4. Boot and test child overlays. Passwords are generated per overlay, passed by file descriptor, and discarded with the child. Automatic login is an overlay-only test configuration.
5. Save the source commit, input and package digests, image digest, test ledgers and screenshots on LaCie.

The base image has locked root and owner accounts and normal GDM sign-in. Model routing is disabled. The clean VM gate covers GNOME approval and locking. Physical hardware, lid/resume, A/B slots, global command-bar shortcuts, and the legacy pre-sleep lock migration require separate qualification. The owner already completed one human password approval in Daily on the preceding integration package, and the file matched the preview byte for byte. Automated PAM tests do not constitute another human approval.

# Compact GNOME approval presentation

2026-12-10: the owner requested a small review card below the search field rather
than the large separate approval panel. This supersedes the separate-window
presentation for the current GNOME create-file UI only. It changes presentation,
not the authorization protocol or executor authority.

`GnomeApprovalCard.qml` reads only the broker's prepared preview. It shows the
complete name, destination folder, and complete plain-text content (scrollable
when long). The original request and full destination remain available in
Details. No security field is elided. The GNOME authenticated pending cue remains
in place; the visual header itself is not an anti-spoofing guarantee.

Cancel calls the existing denial path. Approve hides the host before calling
`approveOnce()`, which retains existing polkit/PAM, expiration, one-use binding,
verification and audit. The input is read-only while pending. Reactivation cannot
raise the bar over authentication. The model routing flag remains unchanged/off.

Validation: three local source/contrast checks passed. The real Linux Qt lifecycle
test passed with a fake broker: blur/dismiss/reopen; card visible while waiting;
host hidden during submission; reactivation cannot cover authentication; terminal
outcome returns to the same host. A 64-byte filename and 4096-character content
remain complete, with host height below 600 pixels. The installed disposable-VM
package had zero altered files.

Daily received `blossom-gnome-integration 0.1.0-11` through `pacman -U` with
rollback version 10 staged locally. Daily's guard had locked the session by
installation time, so its broker stayed stopped as required. Package integrity
passed (48 files, zero altered), broker/core copies matched, and no stale Blossom
executables remained. The owner must unlock and check the new card and actual
password handover; this note does not claim that manual check passed.

Build, packages, logs and reusable cache are local on LaCie. No full image build,
GitHub operation or CI run was performed. Evidence:
`/Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/compact-approval-2026-12-10/`.

## Successful-command clearing

A follow-up clears the input only when the broker reports `verified`; failed
requests stay available to correct/retry. The existing success message remains
visible. The Linux Qt lifecycle test asserts that verified completion reopens the
bar with an empty field. Daily package `0.1.0-12` passed integrity (48 files, zero
altered), restarted its active broker, and left no stale Blossom executables.
Repeated password authentication is unchanged in this patch. A proposed bounded
routine-file session (5 minutes / 10 creations, per-effect review retained) awaits
the owner's choice and separate implementation/qualification; it is not enabled.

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

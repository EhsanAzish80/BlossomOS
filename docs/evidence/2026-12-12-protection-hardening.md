# Protection configuration hardening — 2026-12-12

Scope: root-owned configuration inventory, critical Pacman HoldPkg entries,
login health notification and an account/admin proposal only. No changes to
trusted_approval.rs, PAM/polkit policy contents, lock policy or installer logic.
No model prompt, schema, profile or runtime-argument change.

## Local validation

All sixteen source checks pass, including the one new packaging check wired
into the existing Quality workflow. Python: 270 tests, nine platform skips,
no failures. Shellcheck for the three edited builders, Rust formatting and
`git diff --check` pass. The one new unit test checks matching, changed,
missing and malformed manifest entries.

## Disposable ARM64 qualification

A cleanly stopped Daily bundle was cloned on LaCie as
`Rollback before protection hardening 2026-12-12.utm`; qemu-img check found no
errors. A separate overlay of that rollback and private build-cache clone
were used. Test-only GNOME autologin/observer setup exists only in this overlay;
it is not installed in Daily or any package.

Installed files, ancestors and security configuration includes passed the new
root:root/non-writable check. Existing root-owned systemd /dev/null masks remain
masked. The model runtime's existing installed-root attestation verifier passes;
the core and GNOME broker binaries match. A coherent core/GNOME/runtime package
set is necessary because linked binaries and the runtime gateway receipt change
when rebuilt against current main, which includes the snapshot addendum.

`pacman -R blossom-core` refused first because other installed Blossom packages
depend on it. `pacman -Rdd blossom-core` then demonstrated HoldPkg itself:
“blossom-core is designated as a HoldPkg” and “Do you want to continue? [y/N]”.
The test answered n; no package was removed. Existing HoldPkg entries remain.

The real GNOME 51.2 notification service handled the healthy → missing-policy →
restored-policy probe. The policy was renamed temporarily without reloading
D-Bus, then restored in a finally block. Its SHA-256 remained
b4934ca4881145ac055ed8646bfac54b068a269a1cfffd94e765ac4eea91f526.
The healthy and restored checks emitted healthy journal audit events. The
missing file emitted a failure event and a visible resident critical warning.
GNOME's test observer recorded resident=true, visible=true and internal
critical urgency=3. Screenshot: `disposable-final-warning.png` in task evidence.
A check attempted after normal idle lock was not counted as a healthy-login
check: locking intentionally stops the broker. Qualification was rerun unlocked.

The initial reporter user unit could not accurately inspect root ownership
inside its user namespace. The final unit is started by the system manager but
runs as UID/GID 1000 without capabilities. ProtectSystem=strict, ProtectHome=yes,
PrivateTmp=yes and NoNewPrivileges=yes remain; only the session-bus socket is
bound outside hidden /run/user. GNOME removes app-associated notifications when
a short-lived sender exits, so the final notifier uses the standard non-app
short-lived sender behavior with resident and no-timeout hints.

Small logs, package checksums and screenshots are retained at
`/Volumes/Lacie/AI-Scratch/codex/blossom-protection-hardening.leHgWpHz`.
These checks detect configuration damage, not a privileged attacker replacing
the checker and manifest. Health audit events are structured system-journal
events, separate from the broker action audit chain.

## Daily

Deployment and the owner-session smoke test are pending. Daily remains stopped
at this point; no test-only autologin, extension, password or policy change will
be carried into it. The task ends with Daily shut down and one unmerged PR.

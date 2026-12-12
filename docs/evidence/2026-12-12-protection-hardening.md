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
Final audit/notification output uses code-owned labels only (for example,
broker D-Bus policy missing or unsafe); configuration text is never echoed.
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

Installed core 0.9.0-25, GNOME integration 0.1.0-29 and runtime b10775-11;
shell remains 0.9.0-30. The installed security check returned no failures.
Broker copies match; runtime/gateway receipts match; folder_tools=true remains.
Before/after digests prove PAM, polkit, GNOME lock policy, sudoers and GDM login
configuration contents did not change. No deleted Blossom executables or
qualification extension were present.

Daily's real GNOME service passed healthy → missing-policy → restored. The owner
confirmed there was no warning before the test and the expected warning appeared.
The proof records healthy=true afterwards and the same policy SHA-256 above.
The Mac computer-control tool incorrectly remained locked after the owner
unlocked it; therefore Daily's visual result is owner-confirmed, not a claimed
agent screenshot. Disposable GNOME rendering was independently observed.
No test-only autologin, extension or password change was deployed.

Package SHA-256 values:

- core: 1cfcfa20a75fe8817cb85d34dd13e04efcfdc7b06f7643d12955c3eec38258dd
- GNOME integration: ca1d0928f886aef757cc966190d2c7c866315bc8f9d332bd81272a842f9a20d6
- model runtime: 522123afda3053116f335f86845f53f86c6922871a739ffa2a1230c5576da6e2

The policy removal was test-controlled and automatically restored; the product
reporter performs no repairs. The temporary package server was stopped.
Clean shutdown status is recorded in the final PR update. No merge or admin
account/policy change is part of this pass.

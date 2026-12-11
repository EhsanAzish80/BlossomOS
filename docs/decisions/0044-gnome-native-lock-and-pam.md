# ADR-0044: GNOME native locking and explicit short PAM lockout

- Status: Accepted design; local qualification required before deployment
- Date: 2026-12-11
- Supersedes ADR-0038 points 1, 3, 4 and 6 for GNOME.

## Platform and failure semantics

GNOME Shell/Mutter owns the lock surface, keyboard focus and session visibility. GDM owns login and PAM workers. Blossom does not ship a second Quickshell lock client, its blossom-lock PAM file, retry helper, or sleep.target hook. The broker and effect executor retain their independent authentication and sandbox boundaries.

A GNOME Shell crash ends the Wayland user session; it does not restart a separate lock UI over a preserved session. Unsaved application state may be lost. GDM returns to login. Production automatic/timed login remains disabled. The GNOME approval guard revokes its readiness marker and stops the broker on lock, ambiguous sessions, logind errors or session loss.

Locking must cancel pending approvals with zero effects. Nothing pending is restored on unlock. This is covered permanently by tests executing the real GNOME guard and by a Rust broker-restart test that rejects a pre-lock file approval; the native VM gate tests the complete sequence.

## PAM discovery and proposed policy

The qualified ARM64 stack has pam/pambase: system-auth calls pam_faillock preauth, authfail and authsucc. Vendor gdm-password includes system-local-login -> system-login -> system-auth. Vendor polkit-1 includes system-auth directly. The unconfigured Arch policy is three consecutive failures within 900 seconds and a 600-second account lockout. It is active even though the old blossom-lock PAM file did not include it.

Use an explicit short policy: deny=3, fail_interval=60, unlock_time=60. This replaces the inherited ten-minute timeout; it does not silently remove faillock. A correct password is refused during the sixty-second lockout, then accepted after the timeout. Failure counters are shared across services inheriting system-auth, including login, screen unlock and PolicyKit approval prompts. Three wrong passwords in an approval prompt also start the same 60-second account cooldown, blocking a correct login/unlock/approval password until it expires. A local attacker can therefore temporarily deny account authentication; this trade-off is accepted for bounded automatic recovery rather than a permanent/account-recovery lock. Offline password attacks and disk encryption are separate concerns.

GNOME supplies its own retry/error presentation; Blossom does not promise the old per-screen exponential countdown or persistent Quickshell attempt counter. Native PAM system errors remain fail-closed and can follow the distribution authfail rules. There is no custom recovery bypass. The effect-approval rate limit remains separate and unchanged.

A root-only, fixed-path boot helper refuses conflicting administrator settings or overriding PAM module arguments. It checks file ownership/modes, preserves the original config privately, writes its managed block atomically and reports the effective policy in the journal and a root-owned status record. It never edits PAM service modules or changes passwords. GDM and the GNOME guard require successful policy setup. Conflicts fail visibly rather than silently replacing administrator policy.

## Defaults and suspend

Ship lock-enabled=true in a system-wide dconf database, loaded by the default user profile. Existing administrator databases retain priority; explicit user settings remain user choices. This is a default, not a mandatory dconf lock.

GNOME's native sleep delay inhibitor locks before sleep. The disposable-VM gate tests ordering using a **test-only runtime drop-in** for systemd-suspend.service: reset ExecStart and replace it with /usr/bin/sleep 3. logind still performs its real PrepareForSleep sequence; the kernel does not suspend.

The gate records the GNOME sleep delay inhibitor from systemd-inhibit, then verifies LockedHint=yes, org.gnome.ScreenSaver.GetActive=true, revoked broker readiness, the old approval broker terminated and zero effects while that same three-second sleep process is still alive. It verifies PrepareForSleep true/false, no kernel suspend entry, and removal of the drop-in with the original command restored in a finally block. This fixture is never packaged or shipped in an image. It proves ordering and cancellation, **not actual suspend/resume**.

Real S3 suspend/resume remains a manual qualification on physical hardware, or a suitably configured x86 q35 VM with S3 enabled (disable_s3=0). It is not a CI gate. ARM64 VM wake-up failure remains recorded as an environment limitation, not a successful hardware check.

Idle, lid and physical-hardware sleep qualification remain distinct; the ARM64 VM does not establish MacBook lid or physical suspend behavior.

## Evidence boundaries

Permanent CI runs the guard/policy Python regressions and the Rust approval-restart regression. Native GDM/PAM and sleep-ordering tests additionally require the disposable GNOME VM and produce local evidence. No remote CI or image build is required for this package gate.

All Quickshell-lock/PAM/sleep-hook removals are committed together, with the complete removed-file list in the local PR description. Historical ADRs and evidence remain available.

## Trusted approval presentation

GnomeHost.qml and GnomeApprovalCard.qml are the active approval presentation, alongside the noninteractive GNOME cue. They display only the broker-prepared preview and send the existing closed decisions. The obsolete ApprovalPanel.qml, SecurityHost.qml and SecurityField.qml are deleted. Full content, destination, original request (under Details), source and byte length remain disclosed without elision. No broker, binding, authentication or policy behavior changes.

The retired standalone UI/recovery units are not installed by the GNOME packages. Their compositor-specific lifecycle assertions do not describe the active frontend. Current native security coverage checks the fixed root-owned GNOME entrypoint, absence of shell/elevation authority, noninteractive broker-driven cue, hardened session guard, session-loss revocation, real PAM helper preset and unchanged broker sandbox/action-policy checker bodies. GNOME Shell failure ends the session; no legacy terminal recovery mechanism is promised.

## Approval presentation purge

The active approval surface is GnomeHost.qml/GnomeApprovalCard.qml with the broker-driven GNOME cue. ApprovalPanel.qml, SecurityHost.qml and SecurityField.qml are removed. The native card already exposes complete content, byte length and proposal source, and full request/destination under Details. The GNOME presentation invokes the same closed broker decisions. Broker approval bindings, executor authority and authentication policies are unchanged.

Obsolete standalone UI/recovery unit checks describe unshipped desktop services. Native replacement checks cover the fixed installed Qt entrypoint, no shell/elevation calls, hardened session guard/restart, session loss and lock revocation, native PolicyKit dependencies/helper preset and the noninteractive broker-driven cue. GNOME Shell failure ends the session rather than invoking the old terminal recovery path. The removed assertions and original source lines are recorded in PR_242_ASSERTION_AUDIT.md.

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

Use an explicit short policy: deny=3, fail_interval=60, unlock_time=60. This replaces the inherited ten-minute timeout; it does not silently remove faillock. A correct password is refused during the sixty-second lockout, then accepted after the timeout. Failure counters are shared across services inheriting system-auth, including login and PolicyKit. A local attacker can therefore temporarily deny account authentication; this trade-off is accepted for bounded automatic recovery rather than a permanent/account-recovery lock. Offline password attacks and disk encryption are separate concerns.

GNOME supplies its own retry/error presentation; Blossom does not promise the old per-screen exponential countdown or persistent Quickshell attempt counter. Native PAM system errors remain fail-closed and can follow the distribution authfail rules. There is no custom recovery bypass. The effect-approval rate limit remains separate and unchanged.

A root-only, fixed-path boot helper refuses conflicting administrator settings or overriding PAM module arguments. It checks file ownership/modes, preserves the original config privately, writes its managed block atomically and reports the effective policy in the journal and a root-owned status record. It never edits PAM service modules or changes passwords. GDM and the GNOME guard require successful policy setup. Conflicts fail visibly rather than silently replacing administrator policy.

## Defaults and suspend

Ship lock-enabled=true in a system-wide dconf database, loaded by the default user profile. Existing administrator databases retain priority; explicit user settings remain user choices. This is a default, not a mandatory dconf lock.

GNOME's native sleep delay inhibitor locks before sleep. The replacement gate must perform an actual VM suspend/resume and verify: the boot is unchanged, suspend entry/exit occurred, logind emitted PrepareForSleep true/false, the screen is locked after resume, and the approval broker is unavailable while locked. A configuration grep, mocked signal or failed suspend is not a pass. Unsupported VM/hardware suspend stays explicitly unqualified.

Idle, lid and physical-hardware sleep qualification remain distinct; the ARM64 VM does not establish MacBook lid or physical suspend behavior.

## Evidence boundaries

Permanent CI runs the guard/policy Python regressions and the Rust approval-restart regression. Native GDM/PAM and suspend/resume tests additionally require the disposable GNOME VM and produce local evidence. No remote CI or image build is required for this package gate.

All Quickshell-lock/PAM/sleep-hook removals are committed together, with the complete removed-file list in the local PR description. Historical ADRs and evidence remain available.

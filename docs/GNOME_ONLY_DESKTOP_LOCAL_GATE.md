# GNOME-only desktop package gate — 11 December 2026

Status: local GNOME-only package gate qualified with the approved sleep-ordering test; real hardware suspend/resume remains manually unqualified. Daily has not been updated. No GitHub, remote CI, full image build or Daily modification was performed.

## Scope

GNOME owns the desktop, settings, notifications and locking. Ask Blossom retains a small private appearance module and the existing broker-owned approval views. Global Petal fonts/theme, the old custom desktop and the Quickshell lock/PAM/sleep hook are retired together. Historical physical-install fixtures remain pending; this does not qualify the Intel desktop profile.

ADR-0044 supersedes ADR-0038 points 1, 3, 4 and 6. A GNOME Shell crash ends the Wayland session; no separate lock client restores it.

## Confirmed local evidence

- Host Python suite: 267 tests, nine platform-dependent skips.
- Linux Rust workspace suite: 437 passed, one ignored; passed on the final serialized run, including the new pending-approval restart regression. An earlier run overlapping a build failed two gateway process fixtures; their isolated rerun and the complete serialized rerun passed. Earlier failure logs are retained.
- Explicit installed PAM policy: both gdm-password and polkit-1 inherit pam_faillock through system-auth. Arch's inherited defaults were deny=3, fail_interval=900, unlock_time=600.
- Proposed and tested replacement: deny=3, fail_interval=60, unlock_time=60. Three wrong polkit passwords blocked a correct GDM password; after 63.28 seconds, the same password succeeded without resetting the counter.
- System-wide dconf profile includes the Blossom database; lock-enabled reads true. The fixed-path root helper applied successfully before GDM and retained the original policy privately.
- Installed package integrity: blossom-shell 36 files and blossom-gnome-integration 58 files, zero altered files.
- Permanent local regression tests execute the real session-guard functions and the core broker restart lifecycle. The quality workflow contains a dedicated regression step; no remote workflow was run.

- Updated installed packages passed all eight real-PAM cases (correct, wrong, cancellation, expiry, repeated approval, prompt rate limit, cooldown reset, missing agent), with expected prompt counts. Missing-agent case: zero prompts and zero effects. Native GNOME wrong/right password and pending-approval cancellation also passed after the policy update.

## Earlier actual-suspend attempt (superseded VM gate)

An actual systemctl suspend reached kernel "PM: suspend entry (s2idle)" and froze user.slice. The VM's RTC cannot arm a wake alarm (EINVAL). QEMU system_wakeup reports "wake-up from suspend is not supported by this guest"; keyboard input did not restore the guest agent. No resume was observed. The disposable VM required a reset to recover its logs.

This is **not a suspend/resume pass**. The user subsequently replaced this VM gate with the sleep-ordering check below. Real S3 suspend/resume is a manual physical-hardware or x86 q35 (disable_s3=0) check, not a CI gate. Physical idle/lid/suspend qualification remains separately pending. Daily remains untouched.

Detailed logs, ledgers and screenshots are retained locally on LaCie in the cleanup task evidence directory. Tests use random disposable credentials through RAM/pipes, never recorded passwords.


## Replacement sleep-ordering gate

A fresh disposable overlay installed the same five candidate packages. The test-only runtime drop-in reset systemd-suspend.service ExecStart to /usr/bin/sleep 3. No package or image contains this drop-in.

Passed observations:
- GNOME Shell and gsd-power reported real sleep delay inhibitors.
- The session had LockedHint=yes and org.gnome.ScreenSaver.GetActive=true while the replacement sleep process was alive.
- In that same window, broker readiness was removed, the old broker process was gone, its service was inactive, and the pending file effect had not occurred.
- Lock/cancellation observation: monotonic 204.692689; replacement sleep finished: 207.668687 (about 2.98 seconds later).
- Real logind PrepareForSleep true/false were recorded. Boot identity was unchanged and no kernel suspend entry was added.
- The runtime drop-in was removed in finally; systemd's original systemd-sleep command was restored.

This qualifies ordering and cancellation, not suspend/resume hardware support. The fixture lives only under tests/fixtures/gnome-sleep-ordering. Both PolicyKit approval prompts and GDM unlock share the explicit three-failure/60-second PAM cooldown, as ADR-0044 now states directly.

Replacement-gate evidence: /Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/gnome-sleep-ordering-2026-12-11/.

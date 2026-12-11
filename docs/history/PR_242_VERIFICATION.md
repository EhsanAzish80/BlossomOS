# PR 242 revision verification — 11 December 2026

This records the five requested revision sections on `feature/gnome-only-desktop`. The installed runtime was built from `6bb681f`; the fifth commit changes checks, obsolete boot-fixture wiring and this evidence inventory, not the broker or authentication policy. The 76 frozen security-source hashes and three mixed-checker security function bodies match their pre-revision values.

## Local source and Linux quality

- Full `quality.yml` equivalents ran locally: repository/distribution/release/physical/native desktop/packaging checks, runtime lock verification, systemd unit verification, Qt client compilation and CTest, Python, shell lint, Rust formatting, Clippy with warnings denied, Rust tests, permanent lock cancellation and release gateway fail-closed exits (78 and 64).
- Linux: **265 Python tests, no skips**. Rust full suite: **437 passed, one ignored**; the separately invoked permanent lock regression passed. The normally ignored child-survival test then passed against the real graphical user's systemd manager.
- Rust used the repository pin **1.98.0**, not the VM's newer system compiler. ShellCheck 0.11.0 ran on the Mac against the identical tracked shell source; the ARM repository does not provide ShellCheck. Systemd dummy executable fixtures were visible only in a private mount namespace, leaving installed runtime executables intact.
- Host Python: 265 tests, nine platform/dependency skips. Those cases were covered by the complete Linux run; host skips are not Linux passes.
- GNOME image package lists pass the retired-package rejection check. The reference audit has **zero unallowlisted references and 18 exact-content exceptions**. The raw requested `git grep` still lists those reviewed exception files and the allow-list itself; it is not literally empty. Every exception's reason and SHA-256 are in `tests/legacy_reference_allowlist.txt`, and changes to an exception invalidate the gate.
- The complete original-line assertion replacement/removal inventory is `PR_242_ASSERTION_AUDIT.md`. Exact assertions moved to the graphical-session identity test remain intact.

## Installed-package disposable ARM64 VM

Daily and the immutable qualified base were untouched. Installed: core 0.9.0-14, shell 0.9.0-26, GNOME integration 0.1.0-18, app installer 0.1.0-10, model runtime b10775-7. `pacman -Qkk` reports zero altered files for all four rebuilt/application packages; the stale-process check reports no deleted executable mappings.

Eight real-PAM cases passed, using a random overlay-only password through a pipe/PTY and the real exact-process agent:

| Case | Authentication prompts | Result |
| --- | ---: | --- |
| Correct password | 1 | One verified file |
| Wrong password | 1 | Zero effects |
| Cancellation | 1 | Zero effects |
| Expiry | 1 | Zero effects after 31 seconds |
| Repeated effects | 2 | Two independently authenticated files |
| Rate limit | 3 | Fourth request blocked, zero effects |
| Cooldown reset | 1 | Prompt resumes after cooldown; zero effects for cancelled authentication |
| Missing agent | 0 | Refused, zero effects |

The test-only missing-agent extension was disabled and removed afterwards. No password or authentication bypass is shipped.

The installed native approval card passed AT-SPI disclosure of the complete 64-byte filename, 4,096-byte content and 4,179-byte original request. This is a presentation test with a fake, authority-free broker interface, separate from the real-PAM tests.

The GNOME sleep-ordering test used real logind `PrepareForSleep` with a runtime-only `systemd-suspend.service` override executing `sleep 3`. GNOME held its delay inhibitor. `LockedHint=yes`, ScreenSaver active, old broker gone, readiness revoked, pending approval cancelled and zero effects were observed while that sleep process was alive, about 2.84 seconds before it ended. The drop-in was removed and the original suspend command restored. The kernel never suspended; real S3/resume remains a manual physical/x86-q35 qualification, not a passing claim here.

## Native app transactions and hardening

Real password-authenticated Calculator installation and removal passed. A wrong removal password caused no package changes. Both successful transactions refused replay. The installed versions were checked independently; only Calculator and its resolved dependency were added, and only Calculator was removed.

Removal of networkmanager, polkit, mesa, pipewire, gdm, linux-firmware and linux-aarch64 was refused by the native engine. A non-owner D-Bus caller (UID 1001) was refused. Unit tests exercise a non-1000 owner UID, missing account, and other caller UIDs. The protected list is generated from the image base manifests, root-owned mode 0644, parsed fail-closed and bound into the transaction digest.

The final root service has nine bounded capabilities: CHOWN, DAC_OVERRIDE, FOWNER, FSETID, SETUID, SETGID, SETFCAP, SYS_CHROOT and SETPCAP. Final effective/permitted/bounding mask: `00000000800401db`; ambient/inheritable: zero; `NoNewPrivs=1`. `ExecStart=!` avoids systemd's redundant root credential transition while retaining these restrictions. It is not the unrestricted `+` prefix. Initial narrower/credential-reset configurations failed downloader setup and were corrected before the passing install/remove run; the failed logs are retained. Earlier capability observations in `pr242-protected-refusals.json` precede the final unit: `pr242-final-capabilities.json` is the final runtime measurement.

## Evidence and limits

The credential-free logs, eight-case ledger/summary, transaction summaries, disclosure, sleep-ordering signals, package checksums and source-preservation records are saved on LaCie under:

`/Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/pr242-verification-2026-12-11/`

`SHA256SUMS` binds the archived files. Failed setup/transaction diagnostics are retained alongside the explicitly named final passing results. No full image, physical install, physical suspend/lid qualification or Daily modification was performed for these revisions. Final GitHub workflow status is recorded in the PR after the fifth commit is pushed; ready-for-review requires every check including CodeQL to pass.

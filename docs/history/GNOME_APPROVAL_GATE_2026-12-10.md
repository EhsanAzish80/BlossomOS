# Local GNOME approval image gate — 10 December 2026


The automated ARM64 GNOME approval gate passed locally on LaCie. This qualifies the approval slice on one VM configuration, not a stable-distribution release or a physical-device qualification.

## Artifact and provenance

- Final production source is `7114de0b991b1b3ec1ee92e879b2e003330fb7f2`.
- The standalone qcow2 SHA-256 is `ea3030d5e1abfb7d8de12fb3dab5773448863b8ec8ed1c3e10f50131ce18cb8d`.
- Packages are blossom-core 0.9.0-8, blossom-shell 0.9.0-20 and blossom-gnome-integration 0.1.0-3.
- The pinned Arch Linux ARM rootfs SHA-256 is `42a4eeaa038994ffd31fa173256ef2f0ef511358eeb41b9ea1f8626391b9b319`.
- Assembly used frozen local package databases, signed upstream package-cache inputs and locally built Blossom packages. Blossom archives have recorded hashes; this is not a signed release repository.
- The fresh image was assembled at c10923f, finalized with the mount teardown helper at 43065d0, then received the cue and directory-mode packages in a credential-free child. Both accounts remained password-locked, automatic login stayed off and the qualification extension was absent. That child was shut down and flattened into the standalone final image.
- Shell 0.9.0-20 is a metadata-only repackage. Installed runtime and QML bytes match 0.9.0-19, except the package-version marker. Archive ownership is root:root and asset directories are 0755. The committed recipe applies the same normalization for full builds.

## Environment and results

QEMU/HVF aarch64, four vCPUs, 6 GiB RAM, UEFI/systemd-boot, a 20 GiB disk and no network interface. GNOME Shell/Mutter is 51.2. A read-only secondary disk supplied build/test inputs. The production cue loads from `/usr/share/gnome-shell/extensions`.

The Linux workspace suite passed 425 tests. Its one graphical-session test was separately run against the real user manager and passed, proving a transient application's child survives its parent. The final source-check run passed 203 tests with one skip.

| Real-PAM case | Authentication prompts | Effects |
| --- | ---: | ---: |
| Correct password | 1 | 1 |
| Wrong password | 1 | 0 |
| Cancel | 1 | 0 |
| Expiry | 1 | 0 |
| Repeated approval | 2 | 2 |
| Rate limit | 3, fourth blocked | 0 |
| Cooldown reset | 1 after 121 seconds | 0 |
| Missing GNOME agent | 0 | 0 |

All eight passed. Every case recorded zero executor starts. The three successful files were independently read and matched the intended 17 bytes, SHA-256 `45f348761bbad8798bb771990bc9367435014013286a3f32a49c113b7fad7915`.

The missing-agent fixture unregisters GNOME's real polkit component. The probe requires one active, local, unlocked graphical session and an explicit polkit challenge before submitting the decision. Authentication rejection must be immediate, with zero effects. The fixture exists only in test children.

The cue is hidden when idle, readable above GNOME's password-modal dimming, and cleared on cancellation. The password field holds focus. Locking stops the broker, discards its pending request, leaves the target absent and removes the cue. Screenshots and accessibility results are retained. Qt accessibility was explicitly forced on in the automated client.

## Diagnosis retained with the evidence

The first assembly propagated chroot mounts into system-service mount namespaces. Those references kept the filesystem live after apparent teardown, and an exported image failed its checksum comparison. It was not qualified. Assembly now uses a private mount namespace. Keyring shutdown and bounded unmount retries handle the busy device bind before offline root/EFI filesystem checks.

The first panel cue was dimmed by GNOME's authentication modal. The qualified version uses non-interactive top chrome and explicit lock/greeter hiding. A trial used a chrome parameter removed in GNOME 51; its extension ERROR state failed the runtime check and was corrected using the installed GNOME source.

The private source checkout also exposed copied 0700 asset-directory modes. Directory modes are now independent of checkout permissions. Daily and the final image report zero altered package files.

## Limits and follow-ups

- Passwords were supplied by the qualification client through real polkit/PAM, not by a human. A prior owner-operated GNOME approval created the expected file on the preceding integration package. The new cue screenshots show an empty, focused password field.
- The VM test user received a random one-run password through a pipe. The base stayed credential-free. Credentialed children are discarded after evidence export.
- Negative PAM tests can leave the disposable account in the system's faillock state. A lock-screen screenshot exposed this interaction. The test harness clears it between independent cases. Production login/approval cancellation and global account-lockout policy need a separate decision and qualification; this gate does not establish lock recovery after those failures.
- The cue and fixed header are not secure attention. The Qt client renders the broker's preview, and same-user desktop/agent substitution remains a phishing risk.
- GNOME suspend/lid migration, native global shortcuts, first-login provisioning for this image profile, A/B release wiring, physical hardware and multi-user/multi-monitor coverage remain separate work.
- Model routing stays disabled. This run is not a real-model correctness gate. No independent review or usability study was performed.

Detailed evidence, package hashes, failed-attempt logs and screenshots remain under the Daily project's local `support/gnome-approval-cue-2026-12-10` folder. No GitHub action or CI workflow was invoked.

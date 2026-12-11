# Local daily-desktop package checks

## Test setup

The 9 December 2026 fast loop booted a disposable ARM64 overlay on LaCie. Its backing image was built from `c527b9046460a11f280705e5d47390b6c5eaad3c`. The initial guest had four virtual CPUs and 8 GiB of RAM. The recovery boot used four virtual CPUs and 6 GiB. Both initially used one graphical output and no network interface. The signed local branch began at `341089d`. Base-image qualification is recorded in [the image gate](history/ARM64_LABWC_IMAGE_GATE_EVIDENCE.md).

## Settings

The first installed package was `blossom-shell 0.9.0-12` (SHA-256 `4f39417c1412673fda00a2beb5f946465cb10f4d7a8005e84a3d2cfd3dd80b21`). On the unlocked labwc desktop, Settings showed disconnected networking, ARM64, four logical CPUs and the running kernel. The Storage page showed 11.31 GiB available out of 19.02 GiB. A screenshot taken before the guest was unlocked captured the lock screen. Only the subsequent visible Settings screenshots count for this check.

The 0.9.0-14 shell and its desktop service saved a 12-hour clock and ISO date format across a service restart and rejected two invalid settings. Toggling Do Not Disturb changed the running Mako service mode and restoring the setting restored its previous mode. Invalid volume levels were rejected. The guest had no audio output device.

With `blossom-core 0.9.0-6` and `blossom-shell 0.9.0-15`, Settings showed the guest's Virtual-1 display at 1280 × 800, 74.99 Hz, 100% scale and position (0, 0). The values agreed with the compositor's report. Native fixtures covered two outputs, fractional scale, negative positions and removal. Applying a display mode and recovering from a bad selection are still open.

## Applications

On the same base, the guest installed `blossom-core 0.9.0-5` and `blossom-shell 0.9.0-14`. A package installation stalled after unpacking. A clean shutdown and a child overlay preserved that attempt. After reboot the installed gateway SHA-256 matched both its package receipt and the built binary. Pacman's detailed package check reported zero altered files in core (30 entries), shell (152) and the matching model runtime (51).

The shell displayed a four-column grid of supported installed apps. Typing `fire` filtered it to Firefox. Typing `settings`, then Down and Enter, opened the installed Settings binary in its own systemd user service. Its About and Storage pages remained readable in that window.

The broker rejected a row ID from a different connection. Adding a user desktop entry advanced the catalogue generation and invalidated the earlier ID. The user entry appeared after the system entry with a user-installed label. Its path-valued icon was omitted. The first process probe did not establish the executable of the selected service. A second probe identified the transient unit and verified the launched executable. Separate Rust tests cover the 512-entry cap and disconnect cleanup.

## Everyday tasks

Mousepad saved 28 UTF-8 bytes from the graphical editor. After closing and reopening the app, the accessibility tree contained the expected text and the file on disk matched the expected SHA-256, `c4eff27623474210ceec04c58a2cb6e71f420946018cb559572fe74a36a5b360`. With Firefox 161.0.1 running in a fresh profile, `about:policies` listed all seven expected policies as active. The normal search preferences showed DuckDuckGo and the private engine metadata also selected DuckDuckGo. The installed shell and broker had no replaced executables still running at the package preflight.

## Installed desktop package pair

The initial default-app and user-session gate used ARM64 `blossom-core 0.9.0-7` and `blossom-shell 0.9.0-17`. Their signed source commits are `54b67fa` and `fca4ce2`. The first update preflight rejected the old runtime receipt because its gateway digest belonged to the previous core. The matched runtime was rebuilt locally and verified against the installed gateway.

| Package archive | SHA-256 |
| --- | --- |
| Core 0.9.0-7 | `d0d788b754669a89b015f3c6cb74f18efad6abe01de22faccfa275baa1f7310c` |
| Shell 0.9.0-17 | `1cfab873bcfab5635e57bc6c3100be4b0140d0cad953c155fa39ae9a99e22602` |
| Model runtime b10775-1 for this core | `5d3d9b12b7c4b541b5fcaed0ce1aab93fcb2e3eea138dd41cf707744a7b0ad0d` |

Pacman reported zero altered entries across 30 core, 154 shell and 51 runtime entries. The installed verifier checked two core files, ten shell files and the model runtime receipt against their package archives. The stale-process check found zero replaced executables still running.

The command bar opened a directly named workspace note as read-only plain text. A Wayland capture and the accessibility tree showed angle brackets and an emoji literally. Esc cleared the content. Native tests verified that replacing a listed file or passing its row ID through another connection fails. The path checks run in the broker's mounted workspace. A rename of the outer host directory under an existing bind mount requires a broker restart to expose the replacement.

Settings preserved a custom default on open. Choosing Mousepad changed the text association and preserved an unrelated PDF association. GIO and xdg-mime agreed on all four supported associations. Opening an actual text file displayed its contents in Mousepad, and a loopback-only HTTP URL rendered in Firefox. HTTPS and folders were checked by association lookup. The guest reported a missing optional Mousepad spell-check library; text editing succeeded.

The user logged out from the graphical power menu and signed back in through ReGreet. A new seat0 labwc session started, the shell and broker were active, and the saved text file survived. On this first visit ReGreet selected a Hyprland entry until the tester explicitly chose Blossom OS.

A disposable virtual Ethernet pair exercised the NetworkManager status display. The desktop reported disconnected, then Ethernet after activation, then disconnected after removal. The guest had no default route during this check.

The complete native Rust workspace pass reported 414 passed and one ignored. The ignored child-survival test then passed under the real graphical user's systemd manager. The local Python suite passed 193 tests after a separate preflight deadline and failure record fixed a missing-ledger regression. A run including the root-account and SSH defaults passed 194 tests at commit `13c4f5a`. After the first-login, boot-mode and archive checks landed, the full host suite passed 199 tests. With the owner launcher’s corrected sound-device contract the full suite passed 200 tests. A preceding run caught a preparation script in the distributable payload tree. Both that run and the earlier preflight regression are retained.

## First-login and power-menu follow-ups

The first ReGreet login previously offered a vendor desktop as its initial choice. Commit `0c9cf2b` restricts the greeter's session list to the reviewed Blossom session. On a fresh child overlay the owner chose a password in the guest console, rebooted, and signed into the preselected Blossom OS session. Logind and the running labwc process confirmed a local Wayland session. No system unit was failed. The -18 owner-profile follow-up used four vCPUs and 6 GiB and reached graphical.target at 7.098 seconds on the guest monotonic clock. After password login, a separate capture showed the first-use welcome screen, top bar and dock. The earlier dark frame was captured before the session painted. Only the child received the test credential. It was powered off and removed. The QEMU framebuffer capture still shows small dark patches near the edges. The welcome controls and dock are visible. The separate owner overlay was left at enrollment. The physical profile has source coverage only.

The inherited ARM64 development image had a root password verifier and SSH enabled. The test did not attempt the password or establish any network reachability. The corrected recipe locks root and removes the inherited verifier. Normal startup of the LaCie owner preview attaches no network interface, host folder or guest agent. A separate launcher lets the owner opt into a virtual network interface for browsing. A diskless paused QEMU check confirmed the offline launcher has no virtual NIC and the opt-in launcher has one virtio NIC with user-mode networking and no port forwarding. The owner preview removes the qualification probe, requires the owner's password for sudo, disables SSH and checks for a TCP port 22 listener. Existing saved images need individual verification.

At 1280 × 800 the power popup clipped Shut Down. The revised shell displayed all four power actions. Clicking Shut Down opened the confirmation and Cancel returned to the desktop. Closing two real terminal windows removed their dock entries and stopped their app services without shell warnings. On the freshly installed -18 package the tester also opened the command bar, typed `fire`, saw Firefox and closed the bar with Esc. The applications catalogue launched Settings, which displayed version 0.9.0-18. These changes are in shell 0.9.0-18, built from `983c01b` (archive SHA-256 `7a4787edea9a39417041b1d5ee30868711887d9d5e9939870aa5caa6085d2cec`). The first -18 archive included two macOS metadata files. The verifier rejected that archive. Rebuilding from the tracked source removed both. The retained failed artifact has a different digest.

## Default model routing

With the model routing setting off, the installed 0.9.0-6 broker omitted the model row on the default configuration. Requests outside the supported pattern and the legacy indirect path stopped. An invalid deterministic request returned a separate error. A valid literal create showed the exact pending preview, and denying it left the file absent. The qualification package carries the opt-in for model experiments. In the QA guest after login the qualification image still ran the local provider with 328,646,656 bytes in its systemd cgroup. Its four-vCPU, 6 GiB configuration reported 5,137,764 KiB available after using Settings and zero swap. These are workload snapshots. The owner preview disables the model services at boot. The normal x86 recipe also leaves the units disabled. A test on Linux exercised its qualification branch with a real `systemctl --root add-wants` and verified that all three links resolved to the intended unit files. An installed two-root x86 image is a separate gate. The local input inventory found two interrupted x86 build directories with empty ISO directories. The historical ISO digest is documented. The ISO bytes, a matching signed root and per-slot UKIs, and a complete pinned x86 package repository were absent from the inspected Blossom directories. The single-root ARM64 guest cannot qualify x86 fallback.

## Audio on the owner VM

The pinned Linux kernel has no virtio sound driver. QEMU offered a sound card, but the operating system exposed no ALSA card. The owner launcher now supplies an ICH9 HDA controller with an output-only codec. In a disposable guest, PipeWire used the ALSA output and played a five-second 440 Hz tone. QEMU wrote PCM to a file so the Mac remained silent. Independent analysis found 4.25 seconds of dominant 440 Hz in 44.1 kHz stereo output. Mute and unmute worked. Repeated output-volume changes remain unreliable. In a diagnostic test the guest independently reported 27%, 64% and 27%, then rejected the fourth request for 64% and stayed at 27%. The device-specific experimental software-mixer setting was discarded. Physical speakers and microphone capture were outside this test.

## Update and storage checks

ARM64 Linux ran 14 signed-stream and lifecycle tests, 18 installer identity tests, 11 installer/slot-state tests and seven boot-observation and reporting tests. The boot-observation tests used fixtures for the EFI variables, installation record and block-device inventory. The real ARM64 single-root guest returned `boot_identity_unavailable` and exit status 1 when asked for a verified A/B boot identity. A disposable-disk regression on the Mac verified that a new base cannot silently replace saved guest data. The journald configuration bounded persistent journals at 256 MiB and runtime journals at 64 MiB. The weekly trim timer was enabled. Hardware trim and a two-slot boot require separate qualification.

## Limits

The fast loop checks installed packages. The base image has a single root volume, so its disk figures give no evidence for usage or rollback of physical A/B slots. Virtual Ethernet and loopback HTTP were tested. Wi-Fi association and Internet access were outside this run. Physical laptop, multiple-display, audio-device and Bluetooth pairing results require separate evidence.

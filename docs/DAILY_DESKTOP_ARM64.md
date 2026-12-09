# Local daily-desktop package checks

## Test setup

The 9 December 2026 fast loop booted a disposable ARM64 overlay on LaCie. Its backing image was built from `c527b9046460a11f280705e5d47390b6c5eaad3c`. The initial guest had four virtual CPUs and 8 GiB of RAM. The recovery boot used four virtual CPUs and 6 GiB. Both initially used one graphical output and no network interface. The signed local branch began at `341089d`. Base-image qualification is recorded in [the image gate](ARM64_LABWC_IMAGE_GATE_EVIDENCE.md).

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

## Default model routing

The installed 0.9.0-6 broker omitted the model row on the default configuration. Requests outside the supported pattern and the legacy indirect path stopped. An invalid deterministic request returned a separate error. A valid literal create showed the exact pending preview, and denying it left the file absent. The qualification package carries the opt-in for model experiments.

## Update and storage checks

ARM64 Linux ran 14 signed-stream and lifecycle tests, 18 installer identity tests, 11 installer/slot-state tests and five boot-observation tests. The boot-observation tests used fixtures for the EFI variables, installation record and block-device inventory. A disposable-disk regression on the Mac verified that a new base cannot silently replace saved guest data. The journald configuration bounded persistent journals at 256 MiB and runtime journals at 64 MiB. The weekly trim timer was enabled. Hardware trim and a two-slot boot require separate qualification.

## Limits

The fast loop checks installed packages. The base image has a single root volume, so its disk figures give no evidence for usage or rollback of physical A/B slots. A disconnected guest can show networking controls, but cannot prove Wi-Fi association. Physical laptop, multiple-display, audio-device and Bluetooth pairing results require separate evidence.

# Local daily-desktop package checks

## Test setup

The 9 December 2026 fast loop booted a disposable ARM64 overlay on LaCie. Its backing image was built from `c527b9046460a11f280705e5d47390b6c5eaad3c`. The guest had four virtual CPUs, 8 GiB of RAM, one graphical output and no network interface. The signed local branch began at `341089d`. Base-image qualification is recorded in [the image gate](ARM64_LABWC_IMAGE_GATE_EVIDENCE.md).

## Settings

The first installed package was `blossom-shell 0.9.0-12` (SHA-256 `4f39417c1412673fda00a2beb5f946465cb10f4d7a8005e84a3d2cfd3dd80b21`). On the unlocked labwc desktop, Settings showed disconnected networking, ARM64, four logical CPUs and the running kernel. The Storage page showed 11.31 GiB available out of 19.02 GiB. A screenshot taken before the guest was unlocked captured the lock screen. Only the subsequent visible Settings screenshots count for this check.

## Applications

On the same base, the guest installed `blossom-core 0.9.0-5` and `blossom-shell 0.9.0-14`. A package installation stalled after unpacking. A clean shutdown and a child overlay preserved that attempt. After reboot the installed gateway SHA-256 matched both its package receipt and the built binary. Pacman's detailed package check reported zero altered files in core (30 entries), shell (152) and the matching model runtime (51).

The shell displayed a four-column grid of supported installed apps. Typing `fire` filtered it to Firefox. Typing `settings`, then Down and Enter, opened the installed Settings binary in its own systemd user service. Its About and Storage pages remained readable in that window.

The broker rejected a row ID from a different connection. Adding a user desktop entry advanced the catalogue generation and invalidated the earlier ID. The user entry appeared after the system entry with a user-installed label. Its path-valued icon was omitted. The first process probe did not establish the executable of the selected service. A second probe identified the transient unit and verified the launched executable. Separate Rust tests cover the 512-entry cap and disconnect cleanup.

## Limits

The fast loop checks installed packages. The base image has a single root volume, so its disk figures give no evidence for usage or rollback of physical A/B slots. A disconnected guest can show networking controls, but cannot prove Wi-Fi association. Physical laptop, multiple-display, audio-device and Bluetooth pairing results require separate evidence.

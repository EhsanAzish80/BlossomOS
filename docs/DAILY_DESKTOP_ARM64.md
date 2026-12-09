# Local daily-desktop package checks

## Test setup

The 9 December 2026 fast loop booted a disposable ARM64 overlay on LaCie. Its backing image was built from `c527b9046460a11f280705e5d47390b6c5eaad3c`. The guest had four virtual CPUs, 8 GiB of RAM, one graphical output and no network interface. The signed local branch began at `341089d`. Base-image qualification is recorded in [the image gate](ARM64_LABWC_IMAGE_GATE_EVIDENCE.md).

## Settings

The first installed package was `blossom-shell 0.9.0-12` (SHA-256 `4f39417c1412673fda00a2beb5f946465cb10f4d7a8005e84a3d2cfd3dd80b21`). On the unlocked labwc desktop, Settings showed disconnected networking, ARM64, four logical CPUs and the running kernel. The Storage page showed 11.31 GiB available out of 19.02 GiB. A screenshot taken before the guest was unlocked captured the lock screen. Only the subsequent visible Settings screenshots count for this check.

## Limits

The fast loop checks installed packages. The base image has a single root volume, so its disk figures give no evidence for usage or rollback of physical A/B slots. A disconnected guest can show networking controls, but cannot prove Wi-Fi association. Physical laptop, multiple-display, audio-device and Bluetooth pairing results require separate evidence.

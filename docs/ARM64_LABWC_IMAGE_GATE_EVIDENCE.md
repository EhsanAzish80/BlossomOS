# ARM64 labwc clean-image qualification

On 9 December 2026 a clean ARM64 development image at signed commit
`c527b9046460a11f280705e5d47390b6c5eaad3c` passed the desktop boot,
password-backed approval, fullscreen lock recovery and command-bar checks
below. The image SHA-256 is
`df4db6c2c4e5de40cfb36993960d157114ee1dc91c3d217b08615aaa453938e3`
(4,499,898,368 bytes). `qemu-img check` found no errors.

The macOS host built and ran the image locally on LaCie. Each clean test
booted its own disposable overlay with 4 vCPUs, 8 GiB RAM and one 1280×800
output. The guest reported labwc 0.20.3-2, Firefox 161.0.1-1, blossom-core
0.9.0-3, blossom-shell 0.9.0-9 and blossom-trusted-approval-qualification
0.1.0-4. The guest account started locked. Password tests enrolled a random
one-run credential and checked that the account was locked again.

## Boot and approval

The no-bypass boot probe took 35 seconds. It verified the active local session
and the Wayland peer, and measured pixel changes for the top bar, dock and
background. Self-approval and the missing-agent case both observed a real
polkit challenge. Audit recorded zero file effects and zero executor starts in
each. The bypass rule and the pipeline qualification package were absent.

All eight real-PAM cases passed on the installed-package overlay and again on a
fresh overlay of this image. Counts below are per run.

| Case | Password prompts | File effects |
| --- | ---: | ---: |
| Correct password | 1 | 1 |
| Wrong password | 1 | 0 |
| Cancel | 1 | 0 |
| Expiry | 1 | 0 |
| Approve two separate requests | 2 | 2 |
| Exceed the challenge limit | 3 | 0 |
| Challenge again after cooldown, then refuse | 1 | 0 |
| Missing agent | 0 | 0 |

Every case recorded zero command-executor starts. The text-mode agent exercised
PAM. The real-keyboard LXQt password-focus observations are recorded separately
in ADR-0037.

## Fullscreen lock and command bar

- Super+L secured a playing local video in Firefox. A wrong password advanced
  the retry count and left the same lock in place. After the delay the correct
  password unlocked using only the keyboard. The same session, compositor and
  Firefox process resumed playback. A pointer click paused it and Space resumed
  it. The compositor received virtual input from QEMU.
- Typing `fire` and pressing Enter launched the actual Firefox executable
  under `app-graphical.slice` in an `app-blossom-…service` unit. With Firefox
  focused, Super+Space focused the command input. Esc returned typing to the
  same Firefox process. Accessibility observations and screenshots recorded
  the focus handoff.
- A deterministic create row displayed its source and approval badges. The
  Wayland trace placed the command-bar surface release before the first
  approval-window buffer commit. The approval showed the request and proposed
  effect. The proposed file remained absent.

The dock listed, focused, minimized, restored and closed Firefox. Closing
Firefox left the other terminal window open. Shift+F10 opened the dock menu,
and arrows and Esc worked. The accessibility tree exposed the Firefox dock
button but omitted the visible menu actions. That part failed on this image.

The separate installed-package accessibility check read the full 64-byte
name and 4 KiB content. The clean-image command-bar run used a short request.

## Boot diagnostic and scope

The candidate printed two resolver socket failures on boot. PID 1 refused both
because the image uses NetworkManager with a regular `/etc/resolv.conf` and
masks `systemd-resolved.service`. A later check of `systemctl --failed`
returned an empty list. On the same image in a disposable overlay, masking
`systemd-resolved-varlink.socket` and `systemd-resolved-monitor.socket`
eliminated both messages on the next boot. NetworkManager stayed connected,
the resolver file retained its nameserver, and localhost resolved on both
boots. Commit `14b2865` carries that recipe correction. The image digest above
predates it. External DNS was outside this comparison.

The local evidence set is `fullscreen-recovery/2026-12-09/revision-9`.
It includes the successful third assembly and logs from the two earlier
attempts, package and clean-image PAM ledgers, boot output, screenshots,
per-attempt focus results and the DNS comparison. This is a development image
with an opt-in labwc profile. Physical keyboard capture, suspend/resume on
hardware and multiple displays remain separate qualification work.

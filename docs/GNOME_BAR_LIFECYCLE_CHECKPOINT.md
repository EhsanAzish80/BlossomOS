# GNOME search-bar lifecycle: local package checkpoint

2026-12-10. `blossom-gnome-integration 0.1.0-9` built in a fresh disposable ARM64 overlay on LaCie, installed and integrity-checked there, then installed in Daily. No GitHub, CI or image build.

The client atomically owns `org.blossomos.AskBlossom.Window` on the session bus. Later launches call the existing owner and exit before loading any QML. The private window name is deliberately separate from the desktop/GApplication ID. The presentation interface has only argument-free Activate and Dismiss methods; it cannot submit a prompt, approve a request or execute an effect. Closing, Esc and losing focus hide the bar and clear its draft; the client stays available for reuse. Activation during a pending approval cannot raise the bar. A completed approval restores the outcome view.

The GNOME launcher additionally observes compositor-side pointer presses outside the bar, including clicks on the empty desktop, and forwards only Dismiss. It never consumes the click or transmits coordinates/text. The top-bar Blossom button activates the existing window, with normal desktop launch as a fallback. The receiver never dismisses a pending approval.

## Evidence

- Native package build succeeded; `pacman -Qkk` reported 47 files, zero altered.
- Qt lifecycle test passed: blur/dismiss, reopen, approval hides bar, activation cannot cover pending approval, outcome return, close/reopen, and zero implicit task requests. The test runs the actual host QML with a distinct fake broker module and a stub approval component; it is not a password or full approval-UI qualification.
- Eight parallel launches of the real installed client on a private session bus produced one UI owner. Reopen/dismiss calls succeeded; an attempted Approve call was rejected. The test reserves the desktop application ID first to test name-collision isolation.
- Launcher JavaScript syntax check passed.
- Daily update verified no live approval; the final update ran only after independently checking its graphical session was locked, the unlocked marker absent and the approval broker inactive. The existing broker SHA-256 remained `e06265af6d9ea91812460c962f63df82283e18aaceaffd172b373cbdf8f44253`; the owner's credential was compared in memory and unchanged. No password was logged, reset or entered.

**Visible Daily verification remains pending.** Daily locked itself during the check. GNOME 51 advertises ReloadExtension but returns UnknownMethod, so the new empty-desktop click listener requires logging out and back in. Unlocking alone does not reload it. Do not describe this native GNOME pointer/focus check as passed until observed after a fresh login. No security protection was disabled to get past the lock.

Local logs, drivers and package artifact are in the Daily project's `support/bar-lifecycle-2026-12-10/` directory on LaCie. The installed model-routing default and experimental installer shipping status are unchanged.

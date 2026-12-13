# Using the GNOME desktop

This guide describes the ARM64 GNOME desktop. Blossom is pre-alpha; VM usability
is not a claim of broad hardware or release stability.

## Everyday use

Press **Super** to open GNOME Overview. Search for an installed application, or
open the applications grid. Use **Files** for your folders, **Settings** for system
preferences, **Console** for a terminal, and the browser/editor you choose.
GNOME manages window movement, resizing, workspaces and the window switcher.
Use **Alt+Tab** to switch applications and the window menu for window controls.

On a Mac host, some keys may be intercepted before UTM receives them. Use the
visible GNOME controls or UTM input capture when a shortcut does not reach Linux.

## Ask Blossom

Press **Super+Space**, click the Blossom icon in the top panel, or find **Ask Blossom** in Overview. **Shift+Super+Space** remains the input-source switch. The indicator shows idle or **1 approval waiting**; clicking it focuses the existing card when one is waiting. It is hidden while locked. Undo stays on the newest card.
Type a question or request, then select **Ask** or press **Enter**. Text-only chat
uses the local model and needs no approval. It does not execute commands.
**Esc** dismisses the bar; during a waiting approval it cancels that request.

For a deterministic file create, try:

```text
creat txt.md on desktop containing "hello world"
make a note called Shopping List on my desktop with milk, eggs
new file todo in Documents that says call mom
```

The parser accepts ordinary filenames and common create phrasings. An omitted
root defaults to Workspace. Creation is limited to Workspace, Documents,
Downloads, Desktop, Pictures, Music and Videos. Ambiguous requests may reach the
model or return feedback; the system never grants broader paths to make them work.

## Review and Undo

Read the original request, destination and complete content on the approval card.
For a plan, inspect every step. Select **Approve** only if it matches your intent,
or **Cancel**. Reversible file changes use one click without a password. Existing
files are not replaced. Approval expires after 60 seconds.

After verified completion, **Undo** reverses the most recent action in this
session if its files still match the recorded identities and contents. A newer
action replaces the previous Undo. Changed files or conflicting destinations are
refused; Undo never forces restoration. Session end or broker restart loses the
live Undo control. An encrypted journal is not an automatic recovery feature.

Daily's experimental folder-tools flag permits bounded folder reads and reviewed
organization/move/rename/directory/Trash plans within the seven roots. It is off in
the packaged default. Trash is not permanent deletion. Cross-root file moves may
be shown as copy plus trash-original; cross-root folder moves are unsupported.
Do not infer success from the model's wording: use the verified result and Files.

Installation/removal and other authenticated actions retain their password
requirements. Check the package transaction before proceeding. Wrong passwords in
approval prompts and at the lock screen share the documented three-attempt,
60-second PAM cooldown. [GNOME lock/PAM decision](decisions/0044-gnome-native-lock-and-pam.md)

## Settings, lock and power

Open **Settings** through Overview or GNOME's top-right system menu. GNOME
Settings supplies Displays, Network, Sound, Bluetooth, appearance, keyboard,
accessibility, default applications and user preferences where the device exposes
them. These are normal desktop controls, not model tools. Hardware support and
physical suspend remain separate qualification tasks.

Press **Super+L**, or use the GNOME system menu, to lock. Unlock with your account
password. Locking cancels pending Blossom approvals; submit a new request after
unlocking. Save work before logging out, restarting or shutting down.

If the login password is lost, follow [offline account recovery](OFFLINE_ACCOUNT_RECOVERY.md).
For what has actually been tested, see [ARM64 Daily](DAILY_DESKTOP_ARM64.md).

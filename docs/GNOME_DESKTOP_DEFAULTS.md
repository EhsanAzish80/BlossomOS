# GNOME desktop defaults

The config-only `blossom-gnome-desktop-defaults` package removes the distribution logo from GDM through a later GSettings schema override. It leaves Arch's packaged files, the GNOME login layout, authentication and passwords intact. A new greeter reads the setting at the next logout or boot.

The package provides launcher masks in `/etc/skel/.local/share/applications` for new users. Existing users can run `scripts/distribution/apply_gnome_user_visibility.py --list-file system/gnome/desktop-defaults/hidden-applications.list` as themselves. The script refuses root, backs up existing entries under the user's `.local/state/blossom-gnome-desktop/` directory and atomically replaces only the listed desktop IDs.

The masks hide Foot's three launchers, Thunar's three launchers, Mousepad, Bluetooth Manager, the standalone volume and advanced-network tools, CMake, Vim and the two Qt V4L2 utilities. The underlying packages and executables remain installed. GNOME Files, Text Editor, Console, Settings, Ask Blossom and user-installed applications remain available.

To undo an existing-user migration, use its backup manifest: restore backed-up entries that were previously present and remove masks marked previously absent. Removing the defaults package restores the packaged GDM logo default and removes the new-user skeleton masks; existing users' masks are separate preferences.

On 10 December 2026, the package was built locally in a disposable ARM64 VM on LaCie. GDM was visually checked without the Arch logo. All 14 masks were verified through GLib's application discovery, and the core GNOME applications remained visible. The same checks passed on Daily, including preservation of Chromium. Package integrity reported zero altered files. Daily's owner session was left running; its greeter was not restarted. Its compiled GDM logo default is empty and takes effect at the next new greeter.

The earlier preview was no longer registered in UTM. Verification used the qualified GNOME image as the disposable base, rather than claiming a live pixel comparison with that preview. No full image build, GitHub push or CI run was performed for this visual-defaults change. Evidence and the package archive are under Daily's local `support/gnome-desktop-polish-2026-12-10/` directory.

## Wallpaper

The owner-supplied `blossom-flowers.jpg` is installed unchanged at `/usr/share/backgrounds/blossom/blossom-flowers.jpg`. GNOME light and dark backgrounds default to this image with `zoom` scaling. Existing users retain their background preference unless explicitly changed; Daily was explicitly updated at the owner’s request.

Original SHA-256: `dbf55da95d004c507d30791dc8add6eede961ce89d2d599dd9875f981270fd10`.

## Ask Blossom entry point

The GNOME integration package installs a Petal-derived five-petal app icon and a monochrome top-bar flower. The separate `launcher@blossomos.local` extension opens the fixed installed Ask Blossom desktop entry through Gio; it has no broker methods, request payloads or approval controls. The existing approval cue remains a separate extension and is unchanged. Both are user-session only and hidden on the lock/greeter surfaces.

The launcher supports pointer activation and Enter/Space when keyboard focused. Removing/disabling it destroys its panel actor and disconnects its session signal. Existing users keep other enabled extensions; the deployment adds only this UUID. A fresh login may be required for GNOME to discover the newly installed extension. No automatic logout or GNOME Shell restart is performed.

## Compact request UI

GNOME Ask Blossom uses a frameless floating search pill with no surrounding panel or title bar, Enter to review and Escape to close. A short status appears only when needed. Model routing remains disabled; this UI does not add new capabilities. Success is shown only for the broker's `verified` outcome. A verification failure does not claim nothing changed.

The separate approval window keeps the original request, complete destination, byte length, source label and full content visible. GNOME opts into a plain-language introduction and an optional technical details section for the fixed diagnostic fields. Other desktops retain the existing presentation. The broker header, deny-first focus, password path and exact-effect binding are unchanged.

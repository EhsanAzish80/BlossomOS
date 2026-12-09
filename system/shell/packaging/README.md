# Blossom shell package boundary

Status: reviewed, inactive package inputs. These files are not installed or
enabled by cloning or testing the repository.

`../registry/arch-x86_64.lock.json` fixes the first supported package set to
official stable Arch x86-64 repositories observed on 2026-09-04. It is a
compatibility and evidence input, not permission to silently upgrade packages.
Any version change requires review, a lock update, and fresh installed evidence.
Testing repositories, AUR packages, moving branches, and version ranges are
rejected. Installed evidence must additionally use a dated repository snapshot
and verify packages through pacman's Arch keyring.

| Source | Installed path | Owner and mode |
| --- | --- | --- |
| release binary | `/usr/lib/blossom-os/blossom-shell-service` | `root:root 0755` |
| `blossom-shell-broker@.service` | `/usr/lib/systemd/system/blossom-shell-broker@.service` | `root:root 0644` |
| broker lifecycle link | `/usr/lib/systemd/system/user@1000.service.wants/blossom-shell-broker@1000.service` | `root:root symlink` |
| `blossom-shell-ui.service` | `/usr/lib/systemd/user/blossom-shell-ui.service` | `root:root 0644` |
| `blossom-shell-recovery.service` | `/usr/lib/systemd/user/blossom-shell-recovery.service` | `root:root 0644` |
| `blossom-shell-recovery` | `/usr/local/bin/blossom-shell-recovery` | `root:root 0755` |

The system manager constructs the sandbox and then runs the service as the
logged-in unprivileged user. It joins that user's session bus, owns only the
fixed bus name, and exposes the closed versioned Rust interface. No session
D-Bus activation file is installed: that would route startup back through the
unprivileged user manager and make `SO_PEERCRED` identities meaningless inside
its implicit one-UID namespace. The unit has no shell, sudo, helper, network
listener, caller-selected executable, or generic D-Bus target.

`RestrictNamespaces=` and a restrictive system-call allowlist are deliberately
deferred because the fixed Bubblewrap executor must create its code-owned
namespaces. Installed evidence must prove the combined systemd and Bubblewrap
boundary before additional hardening is accepted.

The unit permits `AF_NETLINK` only because Bubblewrap needs a `NETLINK_ROUTE`
socket while constructing its private network namespace. It does not permit
`AF_INET` or `AF_INET6`, and `IPAddressDeny=any` remains in force.
`RestrictSUIDSGID=` is also deliberately absent: current systemd implements it
by denying `openat2()`, while Bubblewrap uses `openat2()` for safe source-path
resolution. The service remains unprivileged, has an empty capability set,
cannot gain privileges, and sees read-only system and hidden home trees except
for the code-owned workspace publication boundary.

The fixed executor deliberately omits Bubblewrap's `--disable-userns`: that
option writes `/proc/sys/user/max_user_namespaces`, while
`ProtectKernelTunables=yes` makes the tunable read-only. The executor still
unshares all namespaces including the user namespace, drops all capabilities,
selects the fixed trusted `/usr/bin/uname -s` command itself, exposes `/usr`
read-only, and exposes no network, procfs, devices, or writable temporary
filesystem.

The Phase 11 package also installs the reviewed QML host, its graphical-session
unit, and a terminal recovery surface. Hyprland owns the session and imports its
fixed environment before starting the UI unit. The recovery unit is activated
only after repeated UI failure and can show status or restart that one unit; it
does not gain privileges or provide arbitrary command execution.

## User application discovery

The public broker keeps its home namespace hidden. A system-owned Unix socket
at `/run/blossom-applications/reader.sock` (0600, owned by the desktop account)
starts one unprivileged application reader per connection. systemd owns the
listening socket and its parent directory. The reader accepts only the effective
user's peers, derives its sole directory from that account's home, and accepts
only watch or read-by-desktop-ID. It opens components with Linux `openat2`
beneath the filesystem root, refusing symlinks. Reads are limited to regular,
single-link desktop entries up to 64 KiB. The protocol transfers bounded entry
bytes, with no file descriptors, commands or paths selected by the shell.

The reader monitors the application directory for writes and replacement,
including creation after login. The broker parses the entries and checks the
current directory identity, entry digest and executable again on launch.
Reader failure removes user rows; system applications remain available.

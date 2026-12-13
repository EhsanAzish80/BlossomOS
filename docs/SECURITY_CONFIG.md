# Installed security configuration and protection health

The package-owned inventory is `/usr/share/blossom-os/security/inventory.json`.
The installed-image gate checks files under `/usr` or `/etc`: root:root ownership,
no group/world write permission, protected ancestors, and contained root-owned
unit symlinks. It inventories the following inputs, including administrator
additions in their system directories:

| Decision input | Installed authority |
| --- | --- |
| polkit rules and actions | `/etc/polkit-1`, `/usr/share/polkit-1/{actions,rules.d}` |
| System D-Bus policies and activation | `/etc/dbus-1`, `/usr/share/dbus-1/{system.d,system-services}` |
| Capability tiers, seven roots | Compiled into `/usr/lib/blossom-os/blossom-shell-service` and the byte-identical GNOME broker; no home configuration |
| Active model profile and feature flag | `/etc/blossom-os/model-profiles/{active,features}.json` |
| Model registry/attestation receipt | Code-owned registry compiled into the binaries; installed receipt `/usr/share/blossom-os/model-runtime-package.json` |
| Prompt registry | Compiled tool prompt; packaged copy `/usr/share/blossom-os/tool-prompts.json` |
| Broker, helper and runtime units/drop-ins | Blossom entries under `/usr/lib/systemd/{system,user}` and `/etc/systemd/{system,user}` |
| Privileged and provider executables | `/usr/lib/blossom-os` |
| PAM, account metadata, GNOME lock defaults and approval display | `/etc/pam.d`, `/etc/security`, `/etc/{passwd,group,shadow,gshadow}`, `/etc/dconf`, `/etc/gdm`, installed Blossom GNOME QML/extensions/schema defaults |
| sudo policy | `/etc/sudoers`, `/etc/sudoers.d` (including `10-blossom-wheel` when present) |
| Package-manager configuration and hooks | `/etc/pacman.conf`, mirror/config files under `/etc/pacman.d`, system hooks and signing keyrings |
| Health checker and expected hashes | `/usr/lib/blossom-os/protection-health.py`, `/usr/share/blossom-os/security/{inventory,expected}.json` |

User application entries and workspace contents remain untrusted data, not
sources of broker policy. GNOME preferences under the home directory are desktop
preferences, not approval authority. Production model configuration loaders use
fixed system paths and existing root-owner/immutable-profile validation; no
`$HOME` or `$XDG_CONFIG_HOME` policy fallback was added.

`blossom-core` generates `expected.json` at package build time from the reviewed
sources for the broker unit, GNOME guard drop-in, Blossom polkit actions and
system D-Bus policies. A login-bound system unit runs as the owner UID, with no capabilities, and checks those hashes/ownership, required
Blossom packages, and the active broker instance. It waits briefly for normal
session startup, then emits **one resident, critical GNOME notification** on
failure: “Blossom protections are off: …”. It never repairs files or restarts the
broker. A separate structured `protection_health` journal event is written for
both healthy and unhealthy checks under `blossom-protection-health@1000.service`.
This journal event is not the broker's hash-chained action audit; it must still
work when the broker is unavailable.

The ARM64 builders run the installed check before releasing the mounted image.
The existing Quality workflow runs a packaging/inventory source check; no new
workflow or model evaluation is introduced. The image's Pacman configuration
adds the six critical HoldPkg entries while retaining existing entries. HoldPkg
is an interactive warning, not an authorization boundary, and an administrator
can override it.

This is damage detection, not a new root of trust. Root can replace the checker,
manifest, files and journal together. User services and notifications can be
stopped or dismissed. A healthy login check does not prove later integrity, the
correctness of policies, or freedom from runtime compromise. Package upgrades
that intentionally alter a hashed policy require a matching core receipt; a
partial upgrade produces a warning instead of accepting the new bytes silently.

The reporter keeps `ProtectSystem=strict`, `ProtectHome=yes` and `PrivateTmp=yes`.
It is launched by the system manager as the unprivileged owner UID, bound to
`user@1000.service`, so root-owned file metadata is visible without a user
namespace remapping root to nobody. Only the session-bus socket is bound to a
fixed path outside hidden `/run/user`; no home directory is exposed. Root-owned
systemd `/dev/null` unit masks are checked as disabled-unit links, not followed
as configuration files; they are never unmasked.

The accepted account default is [ADR-0046](decisions/0046-owner-wheel-and-offline-maintenance.md):
retain wheel and the existing password-required polkit/sudo configuration, without
changing `timestamp_timeout`. See [offline owner maintenance](OFFLINE_ACCOUNT_RECOVERY.md)
for the documented password-recovery procedure and its encryption/physical-access limits.

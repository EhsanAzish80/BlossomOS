# PR 242 installer hardening

The service resolves the unprivileged blossom account UID once before acquiring its system-bus name and refuses startup if the account is missing. The existing system-bus policy, fresh administrator authorization, exact native transaction binding, session checks and one-use semantics are unchanged.

The generated image-base package set is installed as root:root 0644 at /usr/share/blossom-os/protected-packages. It contains every explicit x86 and ARM image package and the manifest's Blossom packages, including the native desktop, networking, graphics, audio, kernel and firmware. Removal rejects this set in addition to the existing protections. Missing, symlinked, incorrectly owned/mode, oversized, duplicated or incomplete policy fails closed. The protected-file digest participates in the native configuration digest; changing its bytes before commit invalidates the prepared transaction.

AmbientCapabilities is removed. CapabilityBoundingSet contains CHOWN, DAC_OVERRIDE, FOWNER, FSETID and SETFCAP for native package ownership/mode/capability metadata; SETUID/SETGID for the restricted downloader; SETPCAP for the existing securebits reset; SYS_CHROOT for native scriptlets. No SYS_ADMIN, module, raw-network or ptrace capability is granted.

On the target systemd, combining explicit root credential setup, mount hardening and NoNewPrivileges dropped effective SETUID despite it remaining in the bounding set. A controlled comparison reproduced the loss before Python imports. ExecStart's ! prefix skips the redundant root credential reset (the system manager already runs as root), while retaining all namespace restrictions, CapabilityBoundingSet and NoNewPrivileges. This is not the + full-privilege prefix. The installed service was measured with CapBnd=0x800401db, CapAmb=0 and NoNewPrivs=1.

Disposable ARM64 evidence: the actual native guard refused NetworkManager, polkit, Mesa, PipeWire, GDM, kernel and firmware removal with no effects; a non-Blossom D-Bus caller was denied. Calculator 51.1-1 plus libgee installed with one genuine PAM prompt; wrong-password removal produced no changes; correct-password removal produced exactly the reviewed removal with one fresh prompt. Completed IDs could not be replayed. Earlier diagnostic failures are retained as failures, not passing evidence.

No broker approval/authentication policy, default password, model execution privilege or unsandboxed download fallback was introduced. The user-requested full quality, real-PAM and sleep-ordering gates follow in section 5.

# ADR-0039: Native official-repository app installation prototype

Status: Experimental; not enabled in Daily or default images.
Date: 2026-12-10

## Problem

Ordinary users should be able to install an app such as Chromium without learning pacman commands. The existing model remains off by default; workspace file creation does not authorize modifying the operating system.

## First implementation (superseded prototype)

An unprivileged GTK/libadwaita frontend uses the system PackageKit ALPM backend. It accepts one exact package name (optionally prefixed by `install `), resolves it, simulates installation, and shows every package, version, architecture, repository, download size and installed package size. Only `core`, `extra` and `multilib` entries are accepted. Simulation results containing upgrades, removals or any non-install action are refused. The preview is bounded to 64 packages, 2 GiB downloaded and 8 GiB installed, and expires after 60 seconds.

After explicit user confirmation the frontend re-simulates and compares the canonical structured preview digest, then requests signed installation from PackageKit. PackageKit owns root execution, signatures, dependency handling, transaction locking, administrator authorization and its system history. The UI never runs shell commands, sudo, pacman, local archives, AUR helpers or model-generated executable arguments. Afterwards it independently asks PackageKit for installed versions of every listed package. A failed or cancelled transaction is not described as zero effects; it may have partially completed.

The installer is a separate desktop app and package in the prototype. It is not yet connected to the production Ask Blossom input. The workspace approval cue and token protocol are unchanged and do not attest this installer. Local diagnostic history contains only outcome codes and preview digests; it is not a privileged, tamper-resistant audit log.

## Important limits / release blockers

This preview digest is a client-side revalidation tripwire, **not** an atomic root-side exact-transaction binding. PackageKit may re-resolve dependencies after the recheck; the frontend cannot enforce that no extra action is introduced inside the daemon. The 60-second deadline is checked before submission, not during PackageKit's administrator dialog. Standard PackageKit authorization may cache administrator authentication. Neither property is represented as equivalent to the existing workspace broker approval protocol.

Consequently this prototype must remain out of Daily/default images until a root-side prepared transaction interface holds the package-manager lock from final validation through commit, rejects differences/removals/upgrades, checks expiry again after fresh per-operation authentication, and binds the approved package set to its commit. A maintained backend API satisfying these requirements is preferred; otherwise a narrowly scoped libalpm adapter needs its own review and adversarial gate. Adding shell access to the model is rejected.

## Alternatives

- Enable arbitrary sudo/terminal commands: rejected; unbounded authority and no reliable effect preview.
- Add package installation to the existing workspace executor: rejected; installing signed packages runs administrator scripts and changes the host, so the workspace sandbox and filesystem capability do not describe that authority.
- Reimplement package management: avoided for the prototype; signature, dependency, locking and script behavior belong in a maintained native backend.
- GNOME Software: the installed distribution's metadata does not expose a PackageKit dependency/plugin; do not assume it provides official Arch repository installations. A separate Flatpak route would be a distinct scope.

## Qualification

Tests and installed-package evidence are recorded separately. Successful root setup of the backend does not count as password approval evidence. Negative tests must observe no new packages; positive evidence must use a non-root client and real PAM. No prototype test changes Daily. The model stays off. No GitHub or CI is involved.

## Root-held transaction adapter (local experimental checkpoint)

The current installer package replaces the client-side PackageKit submission with a root-owned `org.blossomos.AppInstall1` system-bus service and a closed libalpm worker. This is implemented and package-tested in a disposable ARM64 overlay; it is **not shipped in Daily or default images**. The earlier PackageKit limitations above explain why the adapter was necessary, rather than describing its current binding.

The worker holds the native package database lock from preparation through commit. The canonical compact JSON plan includes the requested package, the complete sorted addition set, versions, architectures, repositories, archive SHA-256 values, sizes, effective configuration digest, repository database digests and installed-package inventory digest. The root coordinator independently calculates its SHA-256. The approval uses a random 128-bit ID bound to the unique system-bus peer, owner UID, captured unlocked local graphical session, digest and 120-second lease. It is consumed before interactive authentication. Root rechecks the session, lease and caller after fresh `auth_admin` polkit authentication, and fsyncs a commit-intent audit entry before sending the same digest to the already-prepared worker. Replay, lock, session switching, disconnect and changed bindings fail closed. A changed configuration, inventory or repository is refused before native commit.

The root service needs `CAP_SETUID`/`CAP_SETGID` for libalpm's restricted `alpm` downloader. The packaged unit explicitly supplies these; the worker clears ambient capabilities and keep-caps before the downloader changes UID. `NoNewPrivileges=yes` and native libalpm Landlock/seccomp remain enabled. A download-only diagnostic proved signature verification and native sandbox availability; a later runtime sample showed UID 970 with zero effective/permitted/ambient capabilities and NoNewPrivileges=1, but a nonzero inheritable set. This is not a claim that every capability set was empty. No unsandboxed/root-download fallback was added.

After commit, a separate native inventory query must equal the previous inventory plus exactly the approved additions, and `pacman -Qk` must report no missing package files. This is **package-set verification**, not a proof that vendor installation scripts changed no other host files. Signed package scripts and system hooks run with administrator authority. The root-owned hash-chained, fsynced audit is locally tamper-evident; root can rewrite it. A crash after execution begins can leave a partial installation and is reported indeterminate, never “nothing happened.” A killed native worker can leave the ordinary pacman lock requiring administrator diagnosis; production code never deletes that lock automatically.

Local evidence on 2026-12-10: genuine wrong-password refusal (one prompt, zero package changes); configuration mutation after preview and correct password (one prompt, refused before execution); exact Calculator + libgee installation (one prompt); a separate tree installation (one fresh prompt); and completed-ID replay refusal. Eighteen coordinator tests cover ownership, binding, replay, expiry, lock, changed session, disconnect, audit failure, capacity/rate limits, cancellation and indeterminate results. These tests do not substitute for the remaining installed-package lock/expiry/missing-agent and UI disclosure gate. The real model is still disabled by default and not connected to this root service.

## 11 December local Daily checkpoint

ADR-0042 adds the deterministic Ask Blossom handoff. The remaining installed-package
lock, expiry, missing-agent and UI disclosure checks passed in a disposable ARM64
overlay, followed by opt-in Daily package deployment. This supersedes the earlier
“not shipped in Daily” checkpoint above for that specific owner-requested setup;
it does not enable the feature in default images or qualify a release. See
`docs/history/REVIEWED_INSTALL_PACKAGE_GATE.md` for evidence and limits. Model-driven
installation remains disabled; ordinary chat has no execution authority.

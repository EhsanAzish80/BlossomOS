# Blossom OS

Blossom OS is an experimental Arch-based Linux desktop with GNOME and a local
assistant. GNOME supplies the desktop, window management, Files, Settings,
notifications, login and screen locking. Ask Blossom adds a request window and
bounded tools behind a separate broker.

> [!WARNING]
> Pre-alpha software: there is no supported public release or broad hardware
> qualification. A working owner VM does not establish a stable distribution.

## Current status

The ARM64 Daily VM runs GNOME. The owner has exercised normal desktop use,
application installation and reversible file actions. The current interface uses
GNOME's applications and system controls; Blossom's custom UI is limited to its
assistant and approval presentation. [Using the desktop](docs/USING_THE_DESKTOP.md)
· [Daily and qualification limits](docs/DAILY_DESKTOP_ARM64.md)

Phases 0–8 have historical exit records. Phase 9's real two-root boot/update,
confirmation and automatic fallback qualification remains incomplete. Phase 10
produced VM evidence, not a public release. Physical x86 installation work is
paused and preserved at `phase11-x86-physical`; shared build inputs remain where
ARM64 or current packaging still needs them. Phase 12 now builds on GNOME rather
than a separate desktop implementation. [Roadmap](ROADMAP.md)
· [Hardware support](docs/HARDWARE_SUPPORT_MATRIX.md)

## What works today

- Use GNOME to open applications, browse files, change settings and manage windows.
- Ask Blossom answers text-only questions through the local llama.cpp runtime and
  pinned Qwen3-1.7B model. Chat does not run commands or authorize changes.
- Deterministic requests create files in Workspace, Documents, Downloads, Desktop,
  Pictures, Music or Videos. Human filenames are supported; an existing file is
  never overwritten. For example: `make a note called Shopping List on my desktop with milk, eggs`.
- A reversible create needs one click on its complete approval card, followed by
  verification. Undo covers the most recent completed action in the current
  session and refuses unsafe changes to its target.
- Fixed read capabilities provide system/process/resource information. Optional
  folder tools can read within the seven roots and propose bounded organization,
  moves, renames, new directories or Trash plans. Daily enables this experimental
  folder path; the packaged flag remains off by default. Every write plan still
  needs review and a click. The independent model evaluation did not qualify all
  everyday phrasings; offline replay scores are regression evidence only.
- Application install/remove requests use a separate reviewed package transaction
  and administrator authentication. There is no arbitrary model shell executor.

Memory UI, automatic recovery of interrupted file plans, persistent Undo across
sessions, broad physical hardware support and physical A/B update qualification
are not complete. See the [current evidence](docs/evidence/) and
[historical records](docs/history/) for the scope of each test.

## How a file action happens

1. A deterministic parser or untrusted model proposes a bounded typed operation.
2. Trusted code checks the capability, allowed roots, paths and operation limits,
   then prepares the exact preview. Existing files are not overwritten.
3. The card shows the destination, complete content or every plan step, and the
   original request. Cancel if anything differs from your intent.
4. A reversible action requires a human click. Other authenticated actions keep
   their existing password boundary. Approval is request-bound, single-use and
   expires after 60 seconds; locking cancels pending approvals.
5. The operation uses its checked resource authority, is independently verified,
   and records an outcome without copying private content into the audit trail.

The model is untrusted, runs separately from the broker, and has no direct
filesystem or system-command authority. The isolated runtime has no cloud
fallback. Normal browser networking and explicitly requested package downloads
remain normal desktop operations. [Architecture](ARCHITECTURE.md)
· [Approval tiers](docs/decisions/0045-approval-tiers.md)

## Security and limitations

Typed capabilities, scoped resolution, prepared-request/digest binding,
operation-specific containment, verification and content-minimized audit are
implemented boundaries. They do not prove general security or model correctness.
There has been no independent security review. Same-user UI compromise, approval
fatigue, privileged compromise and incomplete physical qualification remain
limitations. [Security model](SECURITY_MODEL.md)

Report vulnerabilities through the [security policy](SECURITY.md), rather than a
public issue. A model proposal is never authorization to perform a write.

## Development

The Rust toolchain is pinned in [rust-toolchain.toml](rust-toolchain.toml).
Linux integration additionally needs Bubblewrap, D-Bus, Qt 6 and system packages.

```bash
python3 scripts/ci/check_repository.py
cargo fmt --all --check
cargo clippy --all-targets --all-features -- -D warnings
cargo test --all-targets
```

Use disposable Linux guests for installed-package checks. Record the tested
commit, packages, image and limitations; a package fast loop is not a clean-image
or physical-hardware gate. The old prototype is preserved at
`prototype-pre-agent-architecture`; the paused x86 path at `phase11-x86-physical`.

## Project documents

- [Documentation hub](docs/README.md)
- [Vision](VISION.md)
- [Architecture](ARCHITECTURE.md)
- [Roadmap](ROADMAP.md)
- [Architecture decisions](docs/decisions/README.md)
- [Contributing](CONTRIBUTING.md)
- [Dependency policy](docs/DEPENDENCY_POLICY.md)
- [Branch and release policy](docs/BRANCH_RELEASE_POLICY.md)

## License

Blossom OS is licensed under [Apache-2.0](LICENSE).

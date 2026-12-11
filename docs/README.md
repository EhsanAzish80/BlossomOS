# Blossom OS documentation

- [Phase 11 release-candidate audit](history/PHASE_11_RELEASE_AUDIT.md)
- [Modern desktop capability audit](history/MODERN_DESKTOP_AUDIT.md)
- [Desktop platform integration gate](history/DESKTOP_PLATFORM_INTEGRATION.md)

Current usage guides, integration guides and policies live at the top level. Historical phase records, audits, gates and checkpoints live in [history/](history/). ADRs remain in [decisions/](decisions/README.md).

This directory contains the reviewed engineering record for Blossom OS.
Documents describe either implemented evidence, an accepted design boundary, or
explicitly labeled future work. A target design is not an implementation claim.

## Start here

| Document | Purpose |
| --- | --- |
| [Using the desktop](USING_THE_DESKTOP.md) | Open apps, create a workspace file, change Settings and lock the ARM64 desktop |
| [Vision](../VISION.md) | Product purpose and principles |
| [Architecture](../ARCHITECTURE.md) | Target components and trust boundaries |
| [Security model](../SECURITY_MODEL.md) | Assets, threats, controls, and required tests |
| [Roadmap](../ROADMAP.md) | Ordered phases and exit gates |
| [Contributing](../CONTRIBUTING.md) | Change, review, evidence, and Git expectations |
| [Security policy](../SECURITY.md) | Private vulnerability reporting and support status |
| [Architecture decisions](decisions/README.md) | Accepted and superseded ADRs |

## Phase evidence

| Phase | Reviewed boundary | Primary record |
| --- | --- | --- |
| 0 | Preserved prototype and repository baseline | [Baseline](history/PHASE_0_BASELINE.md) |
| 1 | Deterministic security vertical slice | [Security core](history/PHASE_1_SECURITY_CORE.md) |
| 2 | Typed capability and sandbox foundation | [Exit matrix](history/PHASE_2_BASELINE.md) |
| 3 | One fixed privileged operation | [Exit baseline](history/PHASE_3_BASELINE.md) |
| 4 | Replaceable local model runtime | [Exit audit](history/PHASE_4_EXIT_AUDIT.md) |
| 5 | Closed planning and truthful outcomes | [Exit audit](history/PHASE_5_EXIT_AUDIT.md) |
| 6 | Narrow Blossom Shell approval surface | [Exit audit](history/PHASE_6_EXIT_AUDIT.md) |
| 7 | Battery and coarse network context | [Exit audit](history/PHASE_7_EXIT_AUDIT.md) |
| 8 | Explicit encrypted durable notes | [Exit audit](history/PHASE_8_EXIT_AUDIT.md) |
| 9 | Distribution, signed updates, and rollback | [Exit audit](history/PHASE_9_EXIT_AUDIT.md) · [Baseline](history/PHASE_9_BASELINE.md) · [Lifecycle core](history/PHASE_9_LIFECYCLE_CORE.md) |
| 10 | Verified beta-candidate hardening boundary; no public release | [Exit audit](history/PHASE_10_EXIT_AUDIT.md) · [Baseline](history/PHASE_10_BASELINE.md) · [Threat review](history/PHASE_10_THREAT_REVIEW.md) · [Limitations](history/PHASE_10_LIMITATIONS.md) · [Checklist](history/PHASE_10_RELEASE_CHECKLIST.md) |
| 11 | Active physical-device qualification; installation and disk boot observed, revised desktop candidate still requires runtime gates | [Baseline](history/PHASE_11_BASELINE.md) · [Release audit](history/PHASE_11_RELEASE_AUDIT.md) · [Preflight evidence](history/PHASE_11_PHYSICAL_EVIDENCE.md) · [Disposable evidence](history/PHASE_11_DISPOSABLE_EVIDENCE.md) · [Install guard](history/PHASE_11_INSTALL_GUARD.md) · [ADR](decisions/0028-phase-11-physical-qualification.md) |

Cross-phase local-agent package evidence: [ARM64 package gate](history/ARM64_AGENT_PACKAGE_GATE_EVIDENCE.md).

Baked-image local-agent evidence: [ARM64 image gate](history/ARM64_AGENT_IMAGE_GATE_EVIDENCE.md).

Each phase may have additional design, implementation, and installed-evidence
records beside its primary document. Filenames use `PHASE_<number>_...` so the
full record remains discoverable without duplicating it here.

## Engineering policy

- [Branch and release policy](BRANCH_RELEASE_POLICY.md)
- [Dependency policy](DEPENDENCY_POLICY.md)

## Historical prototype guides

[QUICK_START.md](QUICK_START.md) and [SIMPLE_GUIDE.md](../SIMPLE_GUIDE.md)
describe the preserved early prototype. They are retained for provenance only;
they are not supported installation instructions. Phase 9 established the first
reviewed distribution, installation, update, recovery, and rollback path for an
evidence-only x86-64 UEFI VM target; it is not a supported public installer.

## Document status convention

- **Accepted**: a reviewed design decision; implementation may still be pending.
- **Complete**: the document's exact checkpoint passed its stated evidence.
- **Active**: work is underway and must not be presented as complete.
- **Deferred**: intentionally outside the current reviewed boundary.
- **Historical**: preserved provenance, not current operational guidance.

Completion is always scoped. A passing deterministic test is not installed-host
evidence, and installed-host evidence is not a supported release claim.

## Recording new work

Keep PR descriptions in the PR body. Store durable gate evidence in `docs/evidence/` and large/raw artifacts in the private evidence archive; do not add new PR-numbered documents to this directory. Historical records retain the status and claims they had when written.

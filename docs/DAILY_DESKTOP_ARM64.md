# ARM64 Daily: GNOME desktop and qualification scope

## Current desktop

Daily is a local UTM ARM64 VM on LaCie using Arch Linux, GNOME Shell/Mutter, GDM,
GNOME Files, GNOME Settings and Console. Its current UTM configuration has four
virtual CPUs and 12 GiB RAM. GNOME owns display/window management and locking.
Ask Blossom adds the assistant, approval presentation and broker integration.

The previous package-by-package desktop record is preserved
[in history](history/desktop-before-gnome-cleanup/DAILY_DESKTOP_ARM64.md).
Those measurements describe their named packages/images and are not fresh GNOME
performance or hardware claims. The complete prior x86 install path is preserved
at the signed `phase11-x86-physical` tag; physical installation work is paused.

## Implemented and observed slices

The owner has reported normal GNOME desktop use and Chromium installation on
Daily. Parser-matched creation on Desktop and the Shopping List request passed
visible create/Undo checks. Folder organization and Undo also passed a bounded
Downloads smoke test; this is one scenario, not general model qualification.
The protection-health notification was absent when healthy, appeared during an
intentional policy fault and was restored afterward.

GNOME locking/session guards and password authorization have separate recorded
package evidence, including lock cancellation of pending approvals and the
PrepareForSleep ordering test. That test substitutes a short sleep for kernel
suspend in a disposable guest; it does not prove physical S3 suspend/resume.
See [the GNOME lock decision](decisions/0044-gnome-native-lock-and-pam.md),
[current evidence](evidence/) and [historical gates](history/).

## Model and authority

The only packaged runtime is llama.cpp; the only active model record is the
self-built Qwen3-1.7B Q4_K_M. Runtime arguments and artifact identities remain
attested. Hardware recommendations in the system snapshot do not retune them.

Text chat has no tool authority. The qualified Workspace create schema stays
unchanged; broader create phrasing uses the deterministic parser. Folder tools
are enabled explicitly on Daily and off in the packaged default. The stored real
folder-tool run and later offline replay are different evidence: replay reused
outputs involved in parser repairs. The failed broader create-model schema stays
unexposed. [Model eval history](../tests/fixtures/model_eval/README.md)

Read-tier tools use their fixed or seven-root scopes. Reversible writes still
need a complete click-approved preview, verification and guarded session Undo.
Other authenticated operations retain their existing policy/password boundary.
[Approval tiers](decisions/0045-approval-tiers.md)

## Local update practice

1. Shut Daily down and retain a named rollback of its UTM bundle on LaCie.
2. Build packages and test them in a disposable Linux guest first.
3. Install the exact tested package locally, restart affected user services, check
   package hashes and reject processes still running deleted executables.
4. Confirm GNOME Settings and Ask Blossom work in the real session. Preserve logs
   and screenshots with the tested commit/package versions.

A package update does not establish a clean-image, two-root A/B or physical gate.
Do not overwrite the owner VM with an experimental image.

## Remaining qualification

Multiple displays, physical input/audio/Bluetooth/Wi-Fi, real lid/suspend/resume,
physical update fallback, recovery, accessibility and representative latency/RAM
budgets still need their own evidence. The owner has reported slow assistant
requests; historical token throughput does not measure end-to-end responsiveness.
There is no supported public release or independent security audit.

# Capability catalogue: Daily installed-package checkpoint

Date: 2026-12-10. Local LaCie work only; no GitHub, CI or full-image build.

The code-owned catalogue from `5aa62fe` is installed in the existing ARM64 Daily
GNOME VM. This consolidates admission rules for existing tools; it does not
introduce generic shell execution, enable the experimental installer, or enable
model routing. The same pinned 0.5B runtime is present but inactive.

## Installed artifacts

- `blossom-core 0.9.0-9`
- `blossom-gnome-integration 0.1.0-10`
- `blossom-model-runtime b10775-2`

GNOME's broker copy is now packaged without stripping so it is byte-identical to
the core shell-service binary. The runtime package has a refreshed receipt binding
the new gateway binary; the model and runtime pins did not change.

An optimized test build exposed a test-only fixture reference through a
release-gated re-export. The test now references its defining module directly;
production fixture visibility is unchanged.

## Evidence

The disposable Linux installed-package gate passed all six optimized catalogue
tests, package integrity checks, installed runtime receipt verification, broker
copy comparison and default-model-off checks. The preceding full Linux workspace
suite was recorded separately in `CAPABILITY_CATALOGUE_CHECKPOINT.md`.

Daily independently passed `pacman -Qkk` for all three packages (zero altered
files), all five installed binary hashes, runtime receipt verification, inactive
model services, and a scan for stale Blossom executables marked `(deleted)`.
After owner login, the running GNOME broker's executable hash matched the tested
artifact. The owner performed login; no password reset or lock bypass was used.

Local evidence is under:
`/Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/capability-catalogue-daily-2026-12-10/`.
The manifest records package and binary SHA-256 values. Rollback packages and the
persistent Cargo cache remain on LaCie.

## Interruptions and limits

UTM's large-file RPC disconnected during staging, before installation. Daily was
restarted and staging continued over the VM-only local interface with checksum
verification. An incomplete staged package was rejected before installation.
A repeated installer invocation after completion rejected the new versions as an
unexpected old baseline and overwrote its result; independent post-install
verification is the authoritative deployment result. Attempts are recorded in
the local ledger rather than being presented as uninterrupted success.

This checkpoint verifies installed artifacts and the live broker, not a new clean
image or a new manual password-approved effect. The owner can test the existing
create-file flow through Ask Blossom.

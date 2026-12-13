# Architecture Decision Records

ADRs record decisions that materially affect architecture, security, privacy,
compatibility, packaging, or contributor obligations.

## Statuses

- Proposed
- Accepted
- Superseded
- Rejected

## Process

1. Copy `0000-template.md` to the next numbered file.
2. Describe context, decision, alternatives, security/privacy consequences, and
   migration or rollback.
3. Review related contract documents and tests.
4. Mark accepted only after explicit project review.
5. Never silently edit the meaning of an accepted ADR; supersede it.

## Initial decisions required

- Open-source license and contributor terms: accepted in ADR-0001.
- Phase 1 implementation language: accepted in ADR-0002.
- Phase 1 Linux sandbox adapter: accepted in ADR-0003.
- Phase 2 capability taxonomy and expansion rules: accepted in ADR-0004.
- Exact-file read containment: accepted in ADR-0005.
- Atomic create-only workspace file writes: ADR-0006 is superseded by the
  unnamed-inode publication correction in accepted ADR-0007.
- Exact systemd service-status reads: accepted in ADR-0008 and implemented in
  Phase 2.
- Privileged-helper authorization design: accepted in ADR-0009; the first
  operation is fixed by accepted ADR-0010.
- First privileged operation: ADR-0010 permits only an approval-gated
  `TryRestartUnit` for the fixed already-running `bluetooth.service`; its Phase
  3 implementation and independent exit review are complete.
- Shell IPC and approval surfaces: accepted in ADR-0021 for Phase 6.
- Typed context registry and the first fixed battery summary: accepted in
  ADR-0022 for the first Phase 7 slice.
- Fixed network connectivity summary: accepted in ADR-0023 for the next bounded
  Phase 7 source, without identifiers or external probes.
- Explicit user-approved durable memory: accepted in ADR-0024 as the first
  bounded Phase 8 slice, with closed memory classes and no automatic capture.
- Bounded durable-memory recall: accepted in ADR-0025 as data-only, never
  permission, identity, policy, approval, or current-state authority.
- Phase 9 distribution and updates: accepted in ADR-0026 for one Blossom-owned
  x86-64 UEFI VM image, closed packages and first-run state, signed offline
  updates, inactive-slot staging, recovery, and failed-boot rollback.
- Phase 10 public-beta hardening: accepted in ADR-0027 for the same x86-64 UEFI
  VM evidence target, with explicit security review, dependency and fuzz gates,
  deterministic SBOM/release metadata, practical rebuild comparison, signed
  provenance, limitations, and a separate human publication decision.
- Phase 11 first physical-device qualification: accepted in ADR-0028 for one
  expected MacBookPro11,1, beginning with a read-only minimized preflight and
  requiring a separate reviewed disk-safety increment before physical writes.
- Bootable physical A/B layout: ADR-0029 accepts two real ext4 root slots, a
  separate persistent state partition, per-slot UKIs, and systemd-boot trial
  selection. It replaces the non-bootable file-backed slot implementation only
  after explicit acceptance and qualifying evidence.
- Cross-architecture local-agent qualification: ADR-0030 accepts one shared
  model record, architecture-specific llama.cpp runtimes, schema-derived and
  receipt-bound constrained output, package-path ARM qualification, and honest
  positive and adversarial evidence gates.
- Model-proposed workspace creation: ADR-0031 permits only a constrained ASCII
  basename and bounded safe UTF-8 content, resolved by trusted code into the
  existing create-only selection and always-ask approval path.
- Prepared request ownership: ADR-0032 separates untrusted wire requests from
  domain requests and moves retained descriptors through preview, approval and
  execution without cloning, reopening or client resubmission.
- System-managed session broker: ADR-0033 moves the broker's existing sandbox
  to a system-manager template that still runs as the desktop user, preserving
  host UID visibility for exact private-gateway `SO_PEERCRED` checks.
- Trusted approval authentication: ADR-0034 requires password-backed polkit
  authentication for model-proposed effects, removes raw input-device access
  from the desktop user, and records overlay phishing as a remaining risk.
- Unified local command bar: ADR-0035 accepts deterministic local routing
  before an explicit agent handoff, a centered dock/keyboard surface, no prompt
  history, and unchanged separate exact-effect approval.
- Bounded workspace plan approval: ADR-0036 accepts one password-backed
  decision over an exact retained plan of no-replace directory creation and
  same-filesystem file moves, with verification, encrypted recovery journaling
  and freshly approved undo. Learned labels and embeddings remain deferred.
- Sandbox and resource-control stack.
- Audit storage, integrity, redaction, and retention.
- Quickshell/Hyprland support and compatibility policy: initial boundary and
  evidence requirements accepted in ADR-0021; exact pinned versions remain an
  implementation checkpoint.
- Model-provider protocol and offline guarantees.
- Provider-neutral local model runtime: accepted in ADR-0011, including fixed
  local transports, untrusted tool intents, streaming/cancellation semantics,
  minimal per-turn tool catalogues, synthetic/private input gating, endpoint
  identity, adapter conformance, and real offline evidence requirements.
- Provider endpoint identity and packaging: accepted in ADR-0012. It selects a
  distinct-UID Unix-socket gateway and an isolated, separately sandboxed
  provider profile; private input remains blocked until implementation and
  production Linux evidence are complete.
- Closed model artifact sets: accepted in ADR-0013. It refines ADR-0012 by
  binding llama.cpp's single GGUF and Ollama's complete manifest/blob store as
  exact, bounded, immutable file sets.
- Installed service identity binding: accepted in ADR-0014. It corrects the
  numeric identity fields from ADR-0012 by placing fixed account names in the
  canonical profile and resolved target-system IDs only in readiness evidence.
- Closed provider runtime artifact sets: accepted in ADR-0015. It binds the
  executable and every bundled runtime library as one immutable, measured set.
- Pinned offline llama.cpp evidence package: accepted in ADR-0016. It fixes the
  first x86-64 runtime/model/license inputs and deterministic package-root
  recipe without activating the production gateway.
- Private gateway admission and cancellation: accepted in ADR-0017. It fixes
  the admission order, retained-account membership check, server-derived
  private request identity, one-request connection, cancellation race, and
  redacted evidence rules that must pass before the listener is enabled.
- Boot-scoped gateway operational audit: accepted in ADR-0018. It fixes the
  bounded, synced, hash-chained, content-free production evidence journal and
  makes audit availability a prerequisite for successful private inference.
- Pinned offline Ollama package and active profile selection: accepted in
  ADR-0019. It fixes an x86-64 CPU-only Ollama/runtime/store package and replaces
  caller selection with exactly one root-owned canonical active profile.
- Closed orchestration and truthful outcomes: accepted in ADR-0020. It fixes the
  plan schema and monotonic state machine, per-step policy/approval boundary,
  cancellation and partial/indeterminate results, non-automatic recovery and
  rollback rules, and authoritative summaries derived only from verification.
- Shell IPC and approval surfaces: accepted in ADR-0021. It treats the shell as
  an untrusted presentation client and limits the first graphical slice to the
  existing fixed diagnostic, exact approval, and truthful activity display.
- Code-owned core capability catalogue: ADR-0040 centralizes existing tool admission, capability mappings, model definitions and closed executor kinds without enabling new actions or the failed model path.
- GNOME-native locking and explicit short PAM cooldown: [ADR-0044](0044-gnome-native-lock-and-pam.md) replaces the custom Quickshell lock backend while retaining broker approval cancellation.

- Approval tiers: [ADR-0045](0045-approval-tiers.md) assigns catalogue classifications; the current desktop create path retains a human click, skips polkit and offers guarded session-only Undo.
- Owner/admin account default: [ADR-0046](0046-owner-wheel-and-offline-maintenance.md) retains wheel and existing password authorization/caching; separate admin setup remains an optional future choice for shared machines.

- llama.cpp only: [ADR-0047](0047-llama-cpp-only-runtime.md) supersedes the Ollama portions of ADR-0012, ADR-0013 and ADR-0019; the shared isolated loopback namespace stays.

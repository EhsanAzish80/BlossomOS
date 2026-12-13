# Blossom OS architecture

Status: current packaged component boundaries; unfinished release/hardware work
is tracked in the [roadmap](ROADMAP.md), not implied by this diagram.

```text
GNOME desktop / Ask Blossom presentation
                  |
            bounded local D-Bus
                  |
       typed broker + capability catalogue
                  |
        scope / policy / prepared request
                  |
      read result or bound human approval
                  |
       operation-specific execution
                  |
          verification + audit

isolated llama.cpp + Qwen3-1.7B -> untrusted proposals only
```

## Desktop and presentation

GNOME Shell/Mutter manages windows and desktop surfaces; GDM and GNOME own login
and locking. Files and Settings are GNOME applications. Blossom's GNOME
integration adds Ask Blossom, an approval cue and a session guard. The Qt/QML
client displays requests/previews/results; the broker owns authorization.
Settings does not need a parallel Blossom application.

The session guard cancels pending approvals by stopping the broker on lock.
A GNOME Shell crash ends the session. The native lock/PAM rules are documented in
[ADR-0044](docs/decisions/0044-gnome-native-lock-and-pam.md).

## IPC and broker

The shell-service exports bounded, versioned D-Bus methods. Caller/session
binding, query generations and opaque row IDs limit command/catalogue activation.
Callers do not provide arbitrary launch commands. Verified desktop-entry launches
use user-manager transient services rather than inheriting the broker sandbox.

The code-owned capability catalogue supplies scopes and tiers. Prepared requests,
canonical preview digests, expiry and single-use decisions bind approvals to the
reviewed operation. Read-tier tools can run within their existing scope; reversible
file writes require a click. Other actions keep their authentication boundary.
[ADR-0045](docs/decisions/0045-approval-tiers.md)

## Model runtime

llama.cpp is the only runtime, with a pinned Qwen3-1.7B model record and fixed,
attested architecture-specific CPU profiles. It runs as an isolated service in a
private network namespace shared with the local gateway. The gateway validates
installed identity/artifacts and admits private inference through its bounded
Unix-socket protocol. There is no cloud runtime fallback.

Prompts, files, tool results and model output are untrusted. Text-only chat cannot
become tool execution. Eligible tool turns expose a code-owned catalogue; schema
validation is followed by scope/policy checks, not treated as authorization.
The qualified create schema is still Workspace-only; the deterministic create
parser supports the seven reviewed roots. Folder tools are an explicit feature
flag, off in the packaged default and enabled on the owner Daily VM.
[Runtime decision](docs/decisions/0047-llama-cpp-only-runtime.md)

## Execution, verification and audit

Execution is operation-specific: fixed subprocess actions use their existing
containment, while file operations use checked directory descriptors and identity
checks. There is no arbitrary shell fallback. A separate minimal privileged helper
accepts only its closed operations. The app installer retains its own reviewed
transaction and authentication path.

Successful process exit alone is not sufficient. Verifiers check expected result
shape or filesystem identities/digests. File plans stop at the first failure and
report completed work; they are not atomic transactions. Guarded Undo covers the
latest completed action in the session. Persistent automatic recovery is unfinished.

Audit records provenance, decisions and outcomes with content-minimized fields
and hash chaining. It is not immutable storage and does not resist an attacker
who can replace the entire trusted history. See [the security model](SECURITY_MODEL.md).

## Repository map

```text
core/blossom-core/       capabilities, policy, requests, resolvers, verification, audit
system/shell-service/   broker and desktop D-Bus bridge
system/gnome/           Ask Blossom UI, extensions and session integration
system/model-gateway/   private local inference boundary
system/model-runtime/   pinned runtime/model records and service packaging
system/desktop-launcher/ closed direct desktop actions
system/privileged-helper/ closed independently authorized elevated operations
system/app-installer/   reviewed application transactions
system/installer/       existing owner/install UI and retained backend consumers
apps/                   Rust command-line clients
distribution/packages/  Arch package recipes
scripts/                builders, checks and qualification tools
tests/                  behavior, packaging and regression checks
docs/decisions/         architecture decisions
docs/history/           superseded desktop/phase records
```

Material trust-boundary changes require an ADR and matching evidence. This desktop
cleanup does not change trusted approval, authentication or lock policy.

# ADR-0040: One code-owned catalogue for core tool admission

Status: Accepted (design); current core registry implemented, wider protocol integration remains separate.
Date: 2026-12-10

## Context

The project agreed to define allowed actions centrally and give the model their typed definitions, while enforcing the boundary outside the model. A prompt containing an allowed-action list cannot enforce authorization. Duplicated tool names, capability mappings and model definitions can drift. A larger catalogue also does not repair a model selecting the wrong allowed action.

## Decision

`core/blossom-core/src/capability_catalogue.rs` is the immutable registry for the existing `ToolRequest` executor surface. Its 12 entries define closed tool kinds, wire names, required capabilities, argument contracts, scope contracts, execution boundaries, approval/verification contracts and optional model aliases/descriptions. It is compiled code, serializable for inspection but not deserializable from model/IPC/configuration input. It contains implemented tools only; a future capability is not admitted by mentioning its name in documentation.

The registry now supplies:

1. Wire admission and argument-contract selection in `ToolRequestWire::parse_json`.
2. `ToolRequest::tool_name` and `PolicyEngine::required_capability`.
3. Model names/descriptions and the shipped workspace-agent catalogue projection.
4. The closed kind used by the engine's exhaustive executor dispatch.

The model receives definitions from the code-owned catalogue, never ownership of the registry. The historical unsupported sentinel was removed by the unified-turn addendum below. Unknown names and extra command, scope, executor or approval fields are rejected. Existing model/wire aliases are preserved, including `files.write:create` versus `files.write.create`.

An adversarial model cannot add an executor through this protocol, assuming the trusted code and its integrity hold. This is not protection against a compromised kernel, root replacing the program, or a person approving the wrong allowed effect.

A specification is not authority. Actual file descriptors, scope containment, policy decisions, exact prepared-request binding, origin-forced approval, fresh authentication where required, independent tool verification and audit remain enforced by their existing implementations. The scope/executor/verification labels describe those implementations; they do not replace the resolvers or authorize a call. A configured Allow still cannot bypass approval for model-originated or prompt-resolved effects. No arbitrary command line, shell or environment is added.

## Current entries

| Core tool wire name | Required capability | Scope |
|---|---|---|
| system.uname | system.read:kernel.identity | fixed sandbox command |
| system.os.identity | system.read:os.identity | fixed OS identity observation |
| system.uptime | system.read:uptime | fixed uptime observation |
| system.memory.summary | system.read:memory.summary | bounded fixed memory observation |
| system.storage.summary | system.read:storage.summary | bounded root-storage observation |
| system.battery.summary | system.read:battery.summary | fixed display battery |
| system.network.connectivity | system.read:network.connectivity | fixed connection state, no destinations |
| process.self | process.read:self | own process |
| process.list | process.read:list | bounded process list |
| files.read.content | files.read:content | retained selected-file authority |
| files.write.create | files.write:create | retained workspace authority, create only |
| services.read.status | services.read:status | selected allowlisted service |

These entries describe existing core implementations. The unified-turn addendum below supersedes the original split exposure. Image defaults still leave model routing off; qualified Daily can opt in explicitly.

## Boundaries still outside this slice

The broker's opaque app/file-launch rows, durable-memory protocol and fixed privileged Bluetooth operation have their own existing typed admission paths. They are not newly exposed to the model by this registry. The experimental root-held package installer is still experimental and is not a core model tool. Workspace-plan preparation is not plan execution. None of these is represented as a new model capability until its bridge, authority, approval, verifier and qualification are complete. This ADR does not claim a single enforcement point for every desktop or administrator operation on Linux.

Adding a tool requires typed arguments, trusted resolution, a closed executor branch, an independent verifier, scope/approval/audit rules and adversarial tests. Adding a row alone is insufficient: new kinds require exhaustive dispatch and resolution support. Model exposure is a separate code-owned projection, followed by semantic correctness qualification; a capability list cannot prevent an incorrect but allowed proposal.

## Alternatives and trade-offs

- Prompt-only list: rejected because an adversarial model can ignore it.
- Editable JSON/plugin command list: rejected for this boundary because data could introduce executable authority and arbitrary arguments.
- Separate maps in each component: replaced to reduce name/capability/schema drift.
- Generic terminal/sudo tool: rejected because it cannot provide this bounded effect contract.

The benefit is one reviewable core inventory, coupled to existing typed enforcement. The cost is that adding a capability requires code and qualification. Revisit cross-process catalogue distribution when the root installer or another separately packaged authority is integrated; do not assume copying this Rust list into Python creates a common trust boundary.

## Compatibility and validation

No model/schema/profile hash, wire tool alias, policy default, approval token format or installed image is intentionally changed. No new executor or capability is enabled. Local tests must cover unknown/unimplemented actions, authority injection, catalogue-subset rejection, existing approval/policy behavior and target-Linux providers. A refactor can be rolled back without an on-disk migration. Package/image qualification remains a separate gate.

## Unified-turn addendum — 11 December 2026

The original diagnostic/workspace model split is superseded. A single projection offers the 11 implemented Read tools plus workspace create. No auxiliary memory or plan executor is exposed. Fixed reads stay fixed; model file reads use the descriptor-root workspace text reader, rejecting paths, symlinks, hardlinks and changed identities; service requests remain exact status queries with validated `.service` units. `system.uname` still runs only `uname -s`, not an arbitrary uname command or version reader.

Tool choice is automatic, with no `blossom.unsupported` tool. Every tool turn is capped at 128 tokens; an incomplete capped call is discarded and replaced with “I can't do that yet.” Plain text is never interpreted as a tool or command. The existing model-origin click requirement remains, including reads; Tier 1 creation still skips polkit, and all Tier 2, lock and authentication policy is unchanged. Read previews bind the original request and exact selection. Verified read results are bounded plain text; overflow is visibly marked. Existing in-memory chat context is bounded and relayed as untrusted context, never part of the authority.

V1 and the first unified run remain separate evidence. The revised fixed prompts use actual tools, natural create wording and privacy synonyms. A code-exported fixture checks 20 tools, five chat requests and three additional no-tool probes for all three model artifacts. Keep 1.7B unless 4B wins at least three cases; Daily enablement requires at least 18/20 with zero capped turns, no missing cases and no tool call on the no-action probes. The final measured tool scores are 12/20, 19/20 and 20/20 respectively; 1.7B chat is only 3/5. This is bounded tool-selection evidence, not general chat or prompt-injection correctness. Installed-package/click/lock checks remain a separate deployment gate.

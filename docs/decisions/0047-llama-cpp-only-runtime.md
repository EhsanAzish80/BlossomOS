# ADR-0047: llama.cpp is the only model runtime

Status: Accepted
Date: 2026-12-13
Supersedes: Ollama-specific portions of ADR-0012, ADR-0013 and ADR-0019.

## Context

Daily uses the pinned llama.cpp runtime. Maintaining a second unused runtime adds
provider code, artifact-store validation, packaging and qualification work.

## Decision

Support llama.cpp only. Remove the Ollama adapter, service template, registry
profile/lock, package assembler and provider-selection branches. Keep the
existing llama.cpp adapter and gateway checks. Historical evidence remains history.

Retain the shared network namespace service: llama.cpp and the gateway both use
it for isolated loopback inference. Preserve the bounded HTTP transport previously
shared through the Ollama module inside the llama.cpp adapter.

No approval, authentication, lock, installer or Daily configuration changes.
Provider output remains untrusted; runtime removal grants no execution authority.

## Consequences

There is one runtime to package, attest and qualify. Ollama is no longer a runtime
fallback. Adding another runtime requires a separate reviewed decision, pinned
artifacts and isolation/compatibility evidence. Revisit only for a concrete need
that llama.cpp cannot meet.

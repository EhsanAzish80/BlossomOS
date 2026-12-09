# ADR-0021: Shell IPC and approval surfaces

- Status: Accepted
- Date: 2026-09-04
- Accepted: 2026-09-04 after project-owner review of the Phase 6 boundary
- Compatibility pin accepted: 2026-09-04 after project-owner review
- Owners: Project maintainers

## Context

Phase 6 introduces Blossom's first graphical client: a Quickshell/QML shell on
Hyprland. It will display requests, policy decisions, exact approval previews,
verified outcomes, and audit activity. It must not become a second broker or
gain ambient authority merely because it is a trusted-looking desktop surface.

The shell is a same-user process. It can be compromised, imitated, restarted,
or driven with stale state. QML text and model-generated content are untrusted.
Approval can therefore mislead unless the service binds what is displayed, what
is approved, who requested it, and what is executed to one code-owned identity.

Phase 6 also needs an IPC boundary. A generic RPC, command, or object-discovery
surface would expose more authority than the existing closed Rust types. The
first slice must prove UI integration without expanding the tool catalogue,
filesystem scopes, privilege surface, planning language, or model authority.

## Decision

### Trust boundary

The Quickshell and dedicated standard Qt UI processes are untrusted
presentation clients. The standard Qt host is used for the approval and
activity ceremony because the pinned Quickshell proxy-window hierarchy does
not publish child controls through Linux AT-SPI. Either client may request a
registered operation, render service-authored projections, submit a one-time
human decision, cancel work that has not started, and read redacted activity.
It cannot create policy decisions, capabilities, scopes, approval tokens,
execution results, verification results, or authoritative audit events.

Hyprland is the supported compositor target, but focus, window identity,
layer-shell placement, and visual prominence are usability signals rather than
authorization evidence. The broker remains authoritative.

### Session IPC

The first transport is the authenticated per-user D-Bus session bus. A
code-owned Blossom service owns a fixed name, object path, interface, and
version. It accepts only closed, size-bounded methods and signals projected from
existing typed requests and orchestration states.

The service derives the caller's unique bus name and credentials from the bus.
Payloads cannot supply or override sender identity, UID, PID, capability,
resource scope, policy result, approval lifetime, or audit identity. Unknown
interfaces, methods, fields, variants, schema versions, oversized values,
duplicate decisions, stale request IDs, and disconnected callers fail closed.

D-Bus authentication establishes a local peer, not user intent or trust in the
shell. Any same-session process may attempt a call. Every operation therefore
still enters the existing typed policy, approval, execution, verification, and
audit path. The session service has no direct privileged-helper authority.

Connection binding proves which process submitted a decision; it does not prove
that a human saw or intended that decision. Accordingly, the Phase 6 surface is
not a trusted human-presence mechanism. Capabilities that can modify system
state, disclose private content, spend money, publish externally, or broaden
privilege must remain unavailable through this protocol until a separately
reviewed trusted-input ceremony exists. The currently admitted diagnostic
slice does not imply approval readiness for those capabilities.

The initial interface is intentionally small:

- request the existing fixed `/usr/bin/uname -s` diagnostic;
- subscribe to a bounded, redacted activity projection;
- obtain a service-authored exact preview for one pending request;
- submit `approve_once` or `deny` for that request; and
- request cancellation before execution has started.

No generic command, arguments, path, D-Bus destination, tool discovery, model
prompt, arbitrary plan, audit query, or privileged operation is accepted.

The later qualification-only `StartAgentTurn1` addition admits one bounded
prompt through the same authenticated session interface. The service enforces
the shell message-size limit, permits at most one pending turn per peer, and
reserves approval capacity before resolving or retaining request authority.
The method does not accept capabilities, paths, identities, policy decisions,
approval tokens, provider selection, or execution results. Its qualification
client is packaged separately from `blossom-core`, is excluded from physical
images, and does not constitute evidence of independent human approval.

### Approval ceremony

The service creates a fresh opaque request ID and immutable approval challenge.
Its structured preview includes the operation and purpose, exact executable and
fixed arguments where applicable, capability and scope, filesystem/network/
privilege/side-effect summary, request correlation and expiry, and an opaque
digest binding the complete normalized preview.

The shell renders untrusted explanations separately from fixed security fields.
It never uses model-generated labels for an operation, scope, button, or result.
`Approve once` and `Deny` are the only Phase 6 choices. There is no permanent,
session-wide, wildcard, or bulk approval.

Approval submission contains only request ID, challenge digest, and decision.
The service checks that the challenge is pending, unexpired, unchanged, bound to
the submitting D-Bus connection, and unused, then creates the existing private
one-use grant. The approval token never crosses IPC and is never rendered,
logged, or stored by QML. Mutation, replay, timeout, shell/service restart,
connection loss, or duplicate submission invalidates the challenge and starts
nothing. When the audit boundary remains available, it records the exact
cancellation, expiry, disconnect, or rejection category rather than inventing a
user denial.

Only one approval may be visibly pending per shell connection. A new request
cannot replace or cover it. Global shortcuts, default-button activation, and an
unmodified Enter key cannot approve. After all security fields are visible,
approval requires deliberate activation of the focused `Approve once` control
through keyboard, pointer, touch, or assistive technology. Focus loss does not
approve or dismiss. Escape and window close cancel the pending challenge and
start nothing; they are recorded as cancellation rather than user denial.

### Activity and truthful outcomes

The shell reads a bounded projection of existing hash-chained audit records and
shows request, policy, approval, execution, verification, terminal outcome, and
correlation IDs. It does not treat a D-Bus reply, exit status, provider text,
notification, animation, or optimistic state as success.

Only code-owned verified outcomes render as completed. Missing events, sequence
gaps, service loss, parsing failure, and indeterminate results remain explicit.
The UI never reconstructs or repairs authoritative audit history.

### Process and packaging boundary

Quickshell and `blossom-shell-ui` are separate unprivileged processes. The Qt
host loads only the fixed installed QML entrypoint and adds no callable API.
QML does not load the Rust core as a library or spawn the CLI, Bubblewrap,
provider, helper, `systemctl`, a shell, or arbitrary executables. The service
owns no graphical surface and accepts no QML or JavaScript program as data.

Phase 6 pins supported Hyprland and Quickshell interfaces before compatibility
claims. Other hosts may use protocol fixtures, but exit evidence must use pinned
Arch userspace with real Hyprland, Quickshell, session D-Bus, and packaged
Blossom services. This is not hardware, installer, ArchISO, or release proof.

The first reviewed x86-64 compatibility set is Hyprland `0.56.2-2` and
Quickshell `0.3.1-1` from Arch `extra`, with systemd `261.2-1` and dbus-broker
`37-3` from Arch `core`. These are exact evidence inputs rather than version
ranges or permanent support promises. Updating any pin requires explicit
review and fresh installed evidence; testing repositories, AUR builds, and
moving source branches are not accepted substitutes.

### First vertical slice and non-goals

```text
shell request -> typed service request -> policy -> exact preview
              -> approve once or deny -> fixed sandboxed /usr/bin/uname -s
              -> verification -> redacted activity projection
```

The slice adds no capability. Agent chat, free-form prompts, arbitrary plans,
file portals, window control, launcher actions, notifications, system status,
durable approval, raw audit content, generic Bash, sudo, and new privileged
operations remain out of scope until separately reviewed.

## Alternatives considered

### Let QML call the CLI or Rust core directly

Rejected. It collapses presentation, authorization, token custody, and
execution into one compromise domain and makes caller identity ambiguous.

### Use a private Unix socket with a custom protocol

Deferred. It can provide strong framing but duplicates session discovery,
credential handling, activation, and schema tooling. D-Bus is adequate only
because peer identity is routing evidence rather than authorization.

### Trust only the official shell client

Rejected. Same-user clients can imitate or compromise a graphical process. The
service must remain safe when called by a hostile session peer.

### Add launcher, chat, and approvals together

Rejected. A larger first surface obscures whether approval and truthful
activity preserve the existing boundary.

## Security and privacy consequences

The design keeps approval tokens and execution authority outside QML and binds
each decision to an exact immutable preview. It limits confused-deputy, replay,
stale-state, prompt-injection, and visual-substitution risks. It cannot protect
trusted pixels or input after compositor, input stack, kernel, root, firmware,
or physical-machine compromise.

Activity remains privacy-sensitive. Its projection is bounded, local-only, and
content-minimized. The initial surface exposes no prompts, file contents,
credentials, tokens, raw output, provider reasoning, service names, process
data, or raw audit records. Phase 6 deliberately provides no durable activity
recovery: a service restart creates an empty projection, invalidates every old
preview, and starts nothing. Persistence or replay across restart requires a
separate reviewed ADR and cannot be inferred by the client.

## Operational consequences

Phase 6 adds Quickshell, Hyprland, the standard Qt security-surface host, a
per-user D-Bus service, versioned interface definitions, and UI integration
tests. Quickshell, the UI host, and the service remain independently testable
with fixed fixtures. Unsupported versions fail visibly rather than silently
weakening authorization.

## Migration and rollback

The shell and service are additive and inactive by default until packaging and
end-to-end evidence pass. Existing CLI and core tests remain reference behavior.
Removing Phase 6 packages returns to non-graphical interfaces without changing
capability, policy, approval, executor, helper, or audit formats.

The pinned Quickshell release does not expose a generic QML D-Bus client API.
The reviewed integration is therefore a separately built native Qt/QML plugin
whose complete public surface is the fixed Phase 6 start, approve-once, deny,
cancel, and bounded activity operations. All bus and method identifiers are
code-owned. The plugin may transport service-authored projections but contains
no policy, token, execution, filesystem, process-launch, network, generic D-Bus,
or privileged authority. This preserves QML as an untrusted presentation layer
rather than moving the broker into the shell process.

## Validation

Tests and evidence must prove:

- hostile same-user callers cannot forge identity, authority, approval state,
  tokens, capabilities, scopes, outcomes, or audit records;
- malformed, oversized, stale, replayed, disconnected, reordered, and
  version-mismatched IPC fails closed;
- displayed digest and fixed fields match the exact normalized executed request;
- denial, expiry, cancellation, close, service loss, bus restart, and shell
  restart start nothing when approval has not been consumed;
- approval is one-use, connection-bound, mutation-resistant, and never exposed
  to QML, logs, screenshots, or activity;
- only verified results render completed, with gaps and uncertainty explicit;
- QML cannot spawn commands or select tools, arguments, paths, plans, D-Bus
  targets, or privileged requests;
- focus, global/default keys, overlays, notification spoofing, rapid
  replacement, keyboard-only operation, and assistive-technology behavior
  receive adversarial UI tests;
- existing Phase 1-5 negative tests remain green; and
- pinned Arch/Hyprland/Quickshell installed evidence exercises both unprivileged
  presentation processes and the complete fixed diagnostic slice before Phase
  6 is marked complete.


### Phase 12.3 application catalogue

`QueryApplications1` accepts protocol version 1, a search string of up to
4096 UTF-8 bytes, and the catalogue generation the caller has displayed for
that query. An empty query lists the eligible desktop applications. The reply
is bounded to 512 rows and 512 KiB. Each row contains an opaque ID, a display
name, a theme icon name and a system or user-installed origin. Queries use the
command bar's prefix matching against plain and localized desktop names. The
client polls while the panel is visible. An unchanged response preserves its
current selection and IDs.

`ActivateApplication1` accepts version 1 and a row ID. One live set belongs
to each authenticated session-bus peer, up to 32 peers. Activating a row,
changing the query, disconnecting or publishing a changed catalogue
invalidates the relevant IDs. The command bar has its own set. Both surfaces
verify fresh desktop-entry bytes and use the same systemd transient-service
launcher. An update to a user entry's directory identity also invalidates the
selection. This surface provides no route to model inference, file effects or
approval decisions.

The broker can read system entries inside its sandbox. A separate unprivileged
socket-activated reader observes the current desktop account's application
directory and supplies bounded entry bytes. Its interface, permissions and
limits are recorded in the [shell packaging notes](../../system/shell/packaging/README.md#user-application-discovery).

# ADR-0045: Approval tiers

Status: Accepted. Supersedes only ADR-0034's requirement that every model-proposed effect use polkit.

## Decision

Reduce authentication friction without allowing the model to authorize writes. The code-owned capability catalogue (ADR-0040) owns the classification; callers cannot supply a tier. Unknown capabilities default to Tier 2 and remain subject to normal admission and policy denial.

| Tier | Capabilities | Interaction |
| --- | --- | --- |
| 0 — Read | Existing system, process, battery, network and service-status reads; workspace file reads; memory inspect/recall | No approval prompt; existing scope, policy, verification and audit still apply |
| 1 — Reversible | Workspace file create; workspace plan move/rename/mkdir; memory create/edit | One human click on the existing approval card; no polkit |
| 2 — Authenticated | Memory delete/export/disable/retention/enable; service actions; app install/remove; outside-workspace actions; everything unclassified | Existing click plus fresh polkit where that bridge exists, never cached; installer `auth_admin` unchanged |

The folder-tools release enables model-proposed Tier 0 reads without a click, only through existing fixed read capabilities or descriptor-rooted access to the seven folders in `folder_tools::ROOT_NAMES`. `openat2` containment, no-symlink resolution, hidden-name consent from the original user request, bounded output, verification and audit still apply. Its explicitly catalogued move/rename/mkdir/Trash operations within those roots are Tier 1: one complete prepared plan and one click, never model authorization. Other outside-workspace actions remain Tier 2; memory remains unexposed.

The initial implementation wired tiers only into existing desktop workspace creation, retaining its prepared request, preview digest, expiry, peer binding and single-use decision. No model write runs before the existing explicit, peer-bound `SubmitDecision1` from the UI. This is a click contract, not cryptographic evidence of a physical person: a compromised owner-UID client can forge it; the isolated model runtime still cannot authorize a write. It does not widen model exposure, add plan execution, change the durable-memory protocol or grant file authority outside the workspace. Plans and memory receive their reviewed tier here; enforcement and Undo are integrated when their executor or desktop bridge lands.

The CLI, memory and shell share one 60-second approval TTL. Authentication transport timeouts and the faillock cooldown are not approval TTLs and remain unchanged. Locking still cancels pending approvals by ending the broker; the current-session Undo record also disappears on broker restart.

## Undo

Keep at most the latest successfully verified desktop create receipt in memory, bound to its client/session. Undo is a direct user action, not model authority. It removes only that created file after checking its retained directory authority, device/inode, single-link regular-file identity and complete content digest; a changed, replaced or inaccessible file is refused with a reason. Never overwrite another entry or force recovery. New verified creates replace the previous receipt; the UI offers one Undo for the newest create only, never on older cards. Undo consumes it on success. The folder-tools release also offers the most recent completed plan prefix as the single current-session Undo, replacing the create receipt (and vice versa). It reverses in order, checks retained directories and unchanged file/Trash identities and digests, refuses occupied destinations and non-empty directories, and reports safe partial refusal. The encrypted write-ahead journal persists, but automatic crash recovery and a persistent Undo UI are not implemented. Memory Undo remains deferred.

## Trade-offs and validation

One click is less resistant to approval fatigue than no action at all, but avoids repeatedly training users to enter passwords for bounded reversible changes. Tier labels do not prove model correctness or make filesystem mutations transactional. Root/kernel compromise and other processes modifying user-owned files remain outside a claim of exclusive filesystem ownership. Revisit tiers when adding destructive actions or broader scopes; changes require review rather than per-call-site exceptions.

Test catalogue completeness/default denial tier, click-required create without polkit, retained Tier 2 authentication dispatch, safe create Undo/change refusal, and the unchanged lock-cancellation regression. Run local quality and real-PAM qualification before review; report the precise PAM boundary tested now that create no longer prompts.

## Explicit create-root extension — 2026-12-12

Owner reviewed: explicit create requests may select a filename directly in any of
the seven permitted roots, as a Tier 1 exception to the outside-workspace rule.
The existing create capability remains centrally Tier 1; no caller supplies a tier.
The trusted parser selects only a root from ROOT_NAMES and passes a validated
basename to the existing descriptor creator. Full destination/content preview,
one click, root revalidation, no overwrite, verification and guarded Undo apply.
Existing nested parents are resolved beneath the selected root and revalidated before publication. The model-facing create schema remains Workspace-only;
this change adds deterministic positive syntax, not a broader model tool contract.
Missing names and unsupported paths produce plain feedback without inference.

Forgiving-parser follow-up: parser-matched requests support human filenames (up to
255 UTF-8 bytes) and the same seven-root Tier 1 exception, including existing
nested parents. Exact final names/content remain in the bound click card. The
current Daily model create schema and its strict Workspace-only decoder stay
unchanged. The broader `path` model schema is an unexposed qualification helper;
its fresh 28/32 run (baseline 18/20) failed the bar and does not enable model
exposure. No authentication, lock or installer policy was changed.

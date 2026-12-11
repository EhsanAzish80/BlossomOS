# ADR 0043: Everyday desktop actions and reviewed app removal

Status: Accepted for bounded package qualification; not a general shell execution policy.

## Decision

Explicit user requests to open an app or standard personal folder are ordinary user actions. They require no approval token or password. Fixed GNOME actions run via the user's systemd manager, using Type=exec, ExitType=cgroup, app-graphical.slice and unique app-blossom units. The desktop bridge accepts identifiers only, not commands, paths or environment variables. Other installed apps use the broker's existing exact-name catalogue and launch-time entry digest check. Ambiguous names do not launch.

The model remains untrusted, text-only and unable to invoke tools. When an opening lookup fails, the model receives that trusted outcome and may explain or suggest alternatives. Model text is never parsed into an action. Unsupported tasks remain unsupported.

App removal extends the existing root-held libalpm transaction. The canonical version-2 removal plan includes operation=remove, the exact installed package/version/architecture/metadata digest and installed inventory snapshot. One-use approval remains bound to peer, UID, graphical session, plan digest and expiry; it is consumed before fresh PAM authorization. Native execution rechecks configuration, repositories and inventory under the held package-manager lock; success requires package absence and an otherwise unchanged installed inventory. The audit records the operation explicitly.

Version 1 installation semantics remain unchanged. Removal never enables cascade, recursive cleanup, dependency bypass, purge or arbitrary package-manager arguments. V1 removes exactly one official desktop-app package and refuses protected system/Blossom components, non-app packages and dependency-breaking removals. It does not automatically remove unused dependencies. Package removal scripts still run with administrator authority, as disclosed in the review.

## Alternatives and trade-offs

Arbitrary model-produced shell execution and an unrestricted automatic mode were rejected: model confidence is not authorization. A broad password-free change policy would require its own defined scopes and qualification, not a keyword list of dangerous commands.

A full desktop portal/semantic intent planner could broaden supported phrasings later. This slice intentionally uses explicit positive routes, a closed standard-folder list and exact installed app names. Revisit after measured coverage and usability evidence. Review removal scope separately before dependency cleanup, bulk removal or purge support.

Existing file-write approval and authentication are unchanged. Opening is not proof an application finished loading. App subprocesses retain the normal user's filesystem/network permissions; the broker sandbox is not inherited.

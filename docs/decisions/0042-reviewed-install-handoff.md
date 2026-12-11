# ADR 0042: Exact install requests use the reviewed native installer

Status: Proposed; local package qualification, 11 December 2026.

Ordinary chat has no tool authority. An exact user request `install PACKAGE`
is a positive deterministic route in `AskBlossom1`. Package names are bounded
ASCII identifiers; commands, flags, paths, URLs and multiple names are refused.
Other phrasings remain text-only chat. No model output is parsed for actions.

The broker returns a typed `install_review` offer. The native GNOME client
validates it and displays **Review installation**, not an approve or execute
button. Editing the request or dismissing clears the offer. Activating the offer
uses the fixed `ReviewPackageInstall1` desktop bridge. The system-managed broker checks host root ownership, non-writable modes and
non-symlink parent directories before offering the handoff. The desktop method
independently validates the name and fixed installer path. Its sandbox may map
host root to an overflow UID, so its namespace-visible ownership is checked
against `/usr`, not assumed to be numeric zero. It launches the installer
without a shell, in a separate graphical user-manager service. The
installer therefore inherits the graphical user manager's environment, not the
broker sandbox. An unavailable installer yields a fixed error, no fallback.

The existing root-held transaction service, described by ADR-0039, still owns
repository policy, canonical preview, database lock, peer/session/digest binding,
lease, fresh administrator authentication, execution, verification and audit.
The handoff grants none of those permissions. The complete package/dependency
list is reviewed in the native installer; the same held transaction is committed
only after explicit confirmation and real PAM. Package signatures do not make
installation scripts unprivileged: these are expressly authorized host changes.
The GNOME workspace approval cue/token is not an attestation of package installs.

The native installer handles successive command-line requests through its existing
application instance. It replaces a prepared preview only after aborting it, and
refuses to replace an in-progress operation. Merely opening it cannot install.

Arbitrary terminal commands, automatic execution of chat text, blanket unattended
root authority and cached authorization sessions are excluded. Model-driven
action routing remains disabled. A future low-risk preauthorization design needs
its own explicit scopes, expiry and revocation; it is not implemented here.

This is a Daily opt-in package slice, not a default-image or release qualification.
Remaining evidence and known limitations are recorded in the package gate report.

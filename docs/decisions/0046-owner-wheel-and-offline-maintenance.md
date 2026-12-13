# ADR-0046: Owner wheel membership and offline maintenance

- Status: Accepted
- Date: 2026-12-13
- Decision: Option (b) from the protection-health hardening proposal in PR #251.

## Context and decision

Keep the existing first owner's wheel membership and password-authorized polkit
and sudo behavior. Do not create an administrator account, change account/group
membership, alter policy contents, or change `timestamp_timeout`.

The wheel sudoers rule remains `%wheel ALL=(ALL:ALL) ALL`. Existing sudo timestamp
caching remains in effect as configured: password authorization does not mean a
fresh prompt on every invocation. Existing polkit actions remain non-cached:
`auth_self` for sensitive owner-scoped shell approvals and `auth_admin` for the
privileged helper and app installer. Do not replace either with unconditional
permission or add an authentication cache. ADR-0045's prompt-free reads and
click/Undo reversible actions remain unchanged; this is not a password prompt
for every Blossom action. PAM cooldowns and lock cancellation remain unchanged.

## Alternatives and trade-off

A separate wheel administrator with a standard daily account is a **future
optional setup choice for shared machines**, not the default or an implemented
setup flow. It would separate daily and administrative credentials, at the cost
of another credential, setup complexity and recovery responsibility. Any such
option needs its own reviewed provisioning and authentication qualification;
existing installations must not be migrated silently.

The selected default is simpler for a single owner, but a compromised daily
account may exploit an existing sudo timestamp or capture the owner's admin
password. Wheel membership is therefore not a separation of daily and admin
identities. The capability broker, approval tiers and sandbox retain their
independent limits; they do not constrain every action the owner can take with
sudo. Revisit the default for shared-machine setup or a changed threat model.

## Offline recovery and scope

Use the [owner offline maintenance guide](../OFFLINE_ACCOUNT_RECOVERY.md) for a
forgotten login password: verified compatible rescue media, positively identified
installation, authorized access to any encryption keys, an interactive password
reset for the existing owner, then clean unmount and normal login verification.
Keep root locked and preserve wheel, sudo timestamps, PAM/polkit and lock policy.
A reset does not recover encrypted data, keyrings or missing encryption keys.

This documents manual owner-authorized maintenance, not a shipped recovery UI,
one-time code, identity-verification service or automatic bypass. On an
unencrypted disk, physical write access can already defeat a login password;
trusted media alone does not authenticate an owner. ADR-0038's deferred recovery
codes and its prohibition on treating possession-only media as secure product
recovery remain in force. ADR-0029's verified slot-repair constraints and pending
physical qualification are unchanged. No account, runtime or image change is
part of recording this decision.

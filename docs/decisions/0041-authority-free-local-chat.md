# ADR 0041: Authority-free local chat

Status: Proposed; implemented for the GNOME local package fast loop, 11 December 2026.

## Decision

Ask Blossom accepts ordinary questions without an approval or password. A new
same-user authenticated `AskBlossom1` method sends bounded conversation messages
to the existing private gateway in `Text` mode with an empty intent catalogue.
The provider is the packaged, receipt-checked local llama.cpp runtime. The runtime
package starts its isolated services with the desktop broker. No cloud endpoint
or additional filesystem access is introduced.

Exact `create NAME containing CONTENT` input continues through the existing
positive parser, typed request, resolver, policy, prepared preview, authentication,
verification and audit flow. Invalid matching creates are rejected. Other text
never enters the action handler. Model-to-action routing remains off by default.
A reply containing JSON, a command, a link or apparent tool call is only text;
the client does not interpret it as an action or HTML.

## Bounds and privacy

The broker owns the system prompt and accepts only user/assistant history roles.
Inputs are at most 32 KiB of JSON, with a 4 KiB current prompt and bounded history.
Replies are nonempty plain text of at most 8 KiB. One inference may be outstanding
per broker. The gateway's existing peer checks, deadlines, provider isolation and
output limits continue to apply. The UI retains at most two conversational turns
and 8 KiB of history in memory. Dismissing the bar, clearing chat or losing the
service clears that history. Chat transcripts are not written to the audit ledger.
This is not a guarantee against swap, privileged memory inspection or model errors.

## Alternatives and limits

Reusing the action endpoint for questions would let a model invent an effect for
a conversational request; it is rejected. Granting the chat model tools or a
session authorization is also rejected. The model is untrusted and can give false
or unsafe advice, but cannot itself perform the advice. The small existing model
is suitable for a basic local-chat experiment, not qualified factual expertise.
Opening an ordinary user-controlled app remains independent of model chat.

This slice does not add document reading, transcription, retrieval, internet
access, arbitrary commands, persistent chat history, or new executable capabilities.
Revisit the context/token budget and model quality after measured daily use. Any
future tool connection needs a separate reviewed authority and approval design.

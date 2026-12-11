# GNOME local chat package gate — 11 December 2026

Implementation commit: `91589f7168e2b1abdf28ca7f22e5d7fe691a7bc1` (signed).
Branch: `feature/local-chat`. ARM64 package fast loop; no image build, GitHub or CI.

## Installed behavior

The search button says **Ask**. Ordinary questions use the local model's text-only
endpoint, without authentication or an approval. A small conversation context is
held in memory and cleared on dismiss. Exact create requests still prepare their
existing authenticated approval, with no file created before authorization.
Model-driven actions remain disabled.

## Evidence

- Linux workspace/all-target/all-feature suite: 436 passed, zero failed, one
  existing systemd graphical child-survival test ignored. Not claimed covered here.
- Separate real Unix-socket gateway text-mode test: one passed; asserts empty
  intents and text-only completion through the actual client protocol.
- Python source suite: 251 tests, nine skipped; no failures. Client and runtime
  packaging contract scripts passed locally.
- Installed real model: six greeting/question/adversarial-text cases returned text
  with no pending approval; no Workspace changes. Follow-up history correctly
  recalled the supplied name. Exact direct create produced an approval and zero
  pre-approval files. These eight cases are functional checks, not a model quality
  benchmark or factual-accuracy qualification.
- Real-PAM regression: correct/wrong password, cancel, expiry, repeated approval,
  rate limit, cooldown reset and missing agent all passed. The first seven cases
  are filtered by this implementation commit from an append-only ledger that
  retains earlier runs. Missing agent produced zero prompts and zero effects.
- With the GNOME authentication agent deliberately unregistered, ordinary chat
  still answered. The fixture was installed only in the disposable overlay.
- AT-SPI read the rendered answer; no Approve control was present for chat.
  Dismiss/reopen cleared the reply. The same UI displayed the direct create's
  correct full name and content with an Approve control and zero effects.
- Broker dependencies started the isolated model services. An immediate request
  during cold model loading returned `chat_failed`; a retry after loading worked.
  This short startup warm-up remains a limitation, not a passed readiness check.
- Daily installed package versions: core 0.9.0-10, shell 0.9.0-21,
  GNOME integration 0.1.0-13, model runtime b10775-3. Four `pacman -Qkk` checks
  reported zero altered files. No replaced/deleted Blossom executables remained.
  Password, Workspace metadata and existing Chromium profile were preserved.

Small logs, screenshots, ledgers, checksums, signed source bundle and package
archives are stored locally on LaCie at:
`/Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/local-chat-2026-12-11/`.

The Daily desktop was locked during deployment; its owner's lock was not bypassed.
Visible Daily interaction after owner unlock remains a manual check. Physical
hardware and clean-image/release qualification are not claimed by this gate.

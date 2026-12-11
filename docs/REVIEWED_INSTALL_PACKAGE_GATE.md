# Reviewed installation package gate — 11 December 2026

Implementation: signed commit `18c17f6` on `feature/reviewed-installs`.
Local ARM64 installed-package gate, no image build, GitHub or CI.

## User behavior

Type `install PACKAGE` in Ask Blossom. The deterministic broker returns a
**Review installation** offer; activating it opens the native official-repository
package preview in a separate user-manager service. **Install** requests fresh
administrator authentication; only the root-held reviewed transaction may commit.
Chat replies are never executable commands. Model-driven action routing stays off.

## Checks

- Stable Linux Rust suite: 438 passed, zero failed, one existing graphical
  child-survival test ignored. An earlier run during package replacement failed
  the real Bubblewrap diagnostic; isolated rerun and the stable full rerun passed.
- Host Python suite: 254 tests, nine skipped, no failures. Client, launcher and
  runtime packaging contract checks passed locally.
- Focused Linux Python suite: 45 tests, eight skipped, no failures. Skipped tests
  require the retired PackageKit GI adapter; the deployed installer uses libalpm.
  A broader Linux Python run was killed by the 6 GiB VM's OOM killer at about
  4.7 GiB Python RSS; that broad run is incomplete, not a passing result.
- Real native/PAM cases: wrong password, configuration mutation after preview,
  missing agent, lock before commit and two-minute expiry all produced zero
  package changes. Prompt counts were respectively 1, 1, 0, 0, 1.
- Correct authorization installed exactly Calculator 51.1-1 + libgee 0.20.8-1;
  a second independently authenticated transaction installed exactly tree 2.1.0-1.
  Both prompted once, verified the approved package set, removed nothing, and
  refused replay of the completed ID. Root coordinator/worker code was unchanged
  by this handoff slice; their installed hashes are included with the evidence.
- Full 64-package preview: AT-SPI read all 15,689 expected characters exactly.
- Actual Ask -> Review installation -> correct minizip native preview passed.
  A second request changed the existing installer to the exact apt preview rather
  than silently retaining the previous request. Neither package was installed.
- GNOME administrator dialog appeared with the password field focused without a
  click. Escape cancelled; minizip remained absent. The workspace-only trusted
  cue was hidden, as expected: it does not attest package installations.
- Making the installer executable writable in the disposable fixture caused
  `install_unavailable`; restoring its mode restored availability. The system
  broker checks host root ownership and parent modes. The user-manager sandbox's
  overflow UID initially broke a numeric-root check; the fixed launcher compares
  namespace-visible ownership to `/usr`, while the broker checks actual host UID.
- All five installed packages passed `pacman -Qkk`; no replaced Blossom executable
  remained running. Differences in shell/GUI file counts were checked: only stale
  AppleDouble `._*` metadata was removed, no product files.

## Daily deployment

core 0.9.0-11; shell 0.9.0-22; GNOME integration 0.1.0-14;
model runtime b10775-4; app installer 0.1.0-7.

Checksums were verified before installation. Password, Workspace metadata and
Chromium profile presence checks passed. No owner password was reset and no owner
lock was bypassed. The test overlay used a random RAM-only credential; the base
image remained unchanged. No apt or other requested app was installed on Daily
by this deployment: app installation still awaits its own owner confirmation.

## Limits

This is an opt-in Daily experimental capability, not default-image, hardware,
independent-security-review or release qualification. Signed package scripts run
with administrator authority; package-set verification is not proof of every
host file changed by those scripts. Root can rewrite the local audit history.
Native crash/partial-install behavior and the other ADR-0039 caveats still apply.

The small chat model remains unreliable for open-ended software advice. One
“How do I install apt?” text-only probe produced an incorrect repetitive command
list. That reply was not executed. Only exact positive `install PACKAGE` requests
bypass the model; no generic shell executor, consent bypass or model-driven
installation has been enabled.

Local evidence, ledgers, screenshots, source bundle and package checksums:
`/Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/reviewed-installs-2026-12-11/`.

# Local app installation prototype — 10 December 2026

This is an experimental native installer, **not enabled in Daily, the Ask Blossom search bar, or default images**. See ADR-0039 for the remaining root-side approval requirements.

## Implemented

- Standalone GTK/libadwaita frontend, ordinary non-root user, one exact package name.
- PackageKit ALPM resolution and simulated dependency preview; no model, shell, sudo, local archive or AUR route.
- Official `core` / `extra` / `multilib` package IDs only; refuse upgrades, removals, ambiguous IDs, wrong architecture, incomplete size data and out-of-bounds plans.
- Entire package list, versions, architecture, source and sizes visible in a scrollable plain-text preview.
- Sixty-second client preview, canonical digest and re-simulation before submission.
- PackageKit administrator authorization and signed-package installation; independent installed-version query afterward.
- Native Open app button for the fixed system desktop IDs of Chromium, Firefox and Calculator.
- Cancellation/failure never pretends a partly completed installation had zero effects.

## Evidence

All work ran locally on LaCie. A disposable qcow2 overlay backed the previously qualified GNOME image; Daily and the base were not modified. The overlay had a test-only graphical autologin fixture and random one-run password enrollment through stdin. `pkttyagent` was bound to the exact non-root client's PID/start-time. No password was stored in argv, environment, logs, ledgers or source; the account was relocked afterwards.

Nine pure plan tests passed on macOS. Eight PackageKit adapter tests were explicitly skipped there because GI was unavailable; **all 17 ran and passed in Linux**. The locally built `blossom-app-installer 0.1.0-2` package passed integrity checks (15 files, zero altered).

| Native package case | Password prompts | Result |
| --- | ---: | --- |
| Calculator, no agent | 0 | Refused; zero additions/removals |
| Calculator, wrong password | 1 | Refused; zero additions/removals |
| Calculator, correct password | 1 | Calculator 51.1-1 and libgee 0.20.8-1 installed and verified |
| Chromium, original stale index | 1 | Authorization succeeded, download returned 404; zero package changes; not counted as a pass |
| Chromium, no agent after fixture update | 0 | Refused; zero additions/removals |
| Chromium, wrong password after fixture update | 1 | Refused; zero additions/removals |
| Chromium, correct password after fixture update | 1 | Chromium 159.0.8154.58-1, minizip 1:1.4-1 and ttf-liberation 2.1.5-2 installed and verified; no removals |

The stale-index failure was resolved by a full `pacman -Syu` **only as disposable fixture setup**, not by a partial sync/update and not as an installer action. That root setup is not password-authorization evidence. The final additions were compared against a separate `pacman -Q` inventory, not merely process exit or simulation output.

The GTK window rendered the complete Chromium preview in the disposable GNOME session. No manual approval/password focus qualification is claimed. The screen capture predates the single-instance polish; the rebuilt package includes that polish.

Small ledgers, source test log, native installed-result log, screenshot, experimental package and SHA-256 list are in:

`/Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/app-install-prototype-2026-12-10/`

The harness is under `scripts/qualification/app_install/` and refuses credential enrollment without both an explicit disposable marker and CLI switch. It is excluded from the installed package.

## Not qualified / next required slice

Client re-simulation is **not** an atomic root-side exact-plan approval. PackageKit may re-resolve after the comparison and may cache administrator authorization in graphical sessions. The preview deadline is not enforced after native authentication. The root-side prepared transaction/binding, fresh authorization, expiry-after-auth check and matching adversarial gate must exist before the installer is connected to the production request bar or enabled in Daily/default images. No new root authority was added to the workspace broker.

No GitHub action, CI job or full image build was run.

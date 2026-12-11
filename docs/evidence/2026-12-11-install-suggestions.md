# Read-only app discovery and verified completion

This package-only change extends the positive `install …` handoff to bounded app descriptions. For example, `install a calculator for me` opens discovery without preparing or executing a system change. Exact package names retain the existing reviewed transaction path.

The unprivileged GTK frontend searches the local official pacman catalogue with a fixed executable and literal, escaped terms. Only core/extra/multilib metadata is listed, with bounded query, output, time and result count. The local text-only model receives the request and public shortlist, with no inventory, tools or authority. Its recommendation must select a listed package; invalid or unavailable output leaves the verified choices usable. Package metadata and model recommendations are hints, not authorization.

Selecting a choice prepares the existing root-held libalpm plan. Complete dependencies, fresh PAM authorization, mutation/replay checks, independent version verification and authoritative journaling are unchanged. The systemd launcher accepts a bounded description only as an argument to the fixed unprivileged installer; its common launch helper is private, not a D-Bus slot. The GUI clears stale generations and does not reorder action buttons when advice arrives. Queries, model replies and credentials are not added to installer history.

After verified success the close button says **Done**, with an optional **Open app** button. Cancellation, failure and expiry do not claim success.

## Local evidence

- Host Python suite: 261 tests, nine platform skips; focused final UI/routing checks also pass.
- Linux workspace Rust suite passes, one existing ignored test. The real D-Bus boundary test verifies descriptive install input has no provider call, executor call or pending workspace approval.
- Linux focused installer/suggestion suite: 45 tests, eight unavailable legacy PackageKit cases skipped.
- Real Qt plugin → real broker → fixed desktop launch bridge passes.
- Real official catalogue finds GNOME Calculator for `a calculator for me`; the local model selects its exact verified name.
- Real GTK choice → full plan → one genuine PAM prompt → installed `gnome-calculator 51.1-1` and `libgee 0.20.8-1` → **Done**, with no **Cancel**. Repeated after the final layout change.
- Package integrity checks pass for all five Blossom packages. Root service, authorization policy, coordinator and native transaction engine are unchanged from the previous reviewed-install qualification.

Evidence and archives are local on LaCie under `BlossomOS-Daily-2026-12-09/support/install-suggestions-2026-12-11/`. No GitHub, CI, full image rebuild, physical-hardware or release qualification is claimed. This is bounded catalogue discovery, not general semantic package search; unmatched requests ask the user to refine their wording.

## Daily deployment

The five qualified packages were installed locally on Daily. All report zero altered files; the broker is active and no stale Blossom executable remains. The existing password, Workspace and Chromium profile were preserved. Daily discovery returns GNOME Calculator for the descriptive request. The disposable credentialed guest was shut down and discarded after export.

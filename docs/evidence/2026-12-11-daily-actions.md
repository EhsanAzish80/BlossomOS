# Everyday desktop actions and reviewed removal: installed-package gate

Local LaCie development, no GitHub/CI or image rebuild. See ADR 0043 for scope.

## Implemented

Explicit open/launch/show requests route to fixed GNOME applications and standard folders, or one exact installed catalogue match. Console, Files, Settings, Calculator, browser, Home, Downloads, Documents, Pictures, Music, Videos, Desktop and Workspace have fixed identifiers. Other app launches reuse digest-checked desktop entries. Arbitrary paths, shell operators and flags are refused. Ambiguous/unknown names do not launch; the text-only local model receives the trusted lookup failure for feedback. Model replies cannot invoke actions.

Uninstall requests open an installed-app chooser, then a complete root-held removal plan. The user must confirm and authenticate freshly. Removal is operation-bound in canonical version-2 plans and audit, and reuses peer/session/expiry/replay/mutation protection. It removes one official desktop-app package only; system/Blossom components, libraries, dependency-breaking plans and automatic dependency cleanup are refused. After verification the UI shows Done. Existing file-write approvals and passwords remain unchanged.

## Evidence

- Host Python: 267 tests, nine platform skips; source client contract check and diff whitespace check pass.
- Linux Rust workspace suite passes, one existing ignored test. A real private-D-Bus test proves open Console calls only the fixed desktop bridge, while uninstall only hands off to review; neither calls the model or workspace executor.
- Linux focused Python: 51 tests, eight legacy PackageKit cases skipped.
- Real GNOME overlay: open Console, Downloads, Settings and Firefox return a launch result, run in independent app-blossom user units and create no pending workspace approval. No password is requested. A nonexistent app receives local-model feedback that nothing opened. Arbitrary-path requests are refused.
- Real Qt plugin -> broker -> removal handoff -> native GTK app passes.
- Genuine PAM: current install succeeds with one prompt and replay is refused; a wrong removal password produces one prompt and zero package changes.
- Native refusal: GDM and blossom-core are protected; libgee is not an app; the fourth preview is rate-limited, then a preview works after cooldown; digest mutation fails binding.
- A disposable qualification-only package requiring GNOME Calculator proves dependency-breaking removal is refused. That fixture is then removed before the successful case.
- Real GTK removal: one genuine PAM prompt, GNOME Calculator absent afterwards, libgee retained, Done present and Cancel absent. Removal success checks the complete remaining installed inventory, not just process exit.
- All five installed Blossom packages report zero altered files.

Evidence is local at `/Volumes/Lacie/Projects/BlossomOS-Daily-2026-12-09/support/daily-actions-2026-12-11/`. Credentialed overlays are discarded after export. This gate does not qualify arbitrary Linux administration, semantic autonomous tool use, bulk removal, recursive cleanup, purge, physical hardware or a clean release image.

## Daily deployment

Installed locally: core 0.9.0-13, shell 0.9.0-24, GNOME integration 0.1.0-16, model runtime b10775-6 and app installer 0.1.0-9. Integrity checks report zero altered files and no stale Blossom executable. The existing password, Workspace and Chromium profile were preserved.

Daily is locked (logind LockedHint=yes), so its active session guard correctly keeps the broker stopped. No unlock bypass was used. Interactive opening on Daily awaits the owner's normal unlock; the full real-GNOME overlay opening/removal gate passed. The exported root audit chain verifies, including the operation=remove success event. The disposable overlay was shut down and discarded after export.

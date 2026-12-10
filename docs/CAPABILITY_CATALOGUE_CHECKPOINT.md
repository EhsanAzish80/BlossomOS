# Shared core capability catalogue: local source gate

2026-12-10. ADR-0040 records the agreed design. The immutable registry covers the 12 existing generic core tools, with code-owned argument/scope/executor/approval/verification descriptions and model aliases. Wire parsing, fixed resolution, capability lookup, model definitions, the workspace projection and exhaustive executor dispatch use its closed kinds. Existing resolvers and prepared authorities still enforce actual resources.

Six new adversarial tests cover registry consistency, strict argument contracts, rejection of unimplemented/arbitrary execution names, narrower model projections, rejection of supplied authority/scope fields and rejection of a resource tool disguised as a fixed request. Existing policy, approval, mutation/replay, gateway, containment and verification tests also run.

## Final evidence

| Check | Result |
|---|---|
| Mac full workspace, Rust 1.98, serialized test concurrency | 340 passed, zero failed |
| Linux full workspace, unprivileged user, Rust 1.100.1 | 426 passed, zero failed, one normally ignored |
| Mac Clippy all targets, warnings denied | passed |
| Rust formatting and diff whitespace | passed |
| Tested Linux core source hashes versus project source | matched |

Top-level totals exclude nested helper re-executions. The ignored test is `session_bus::tests::transient_service_keeps_a_child_alive_after_its_parent_exits`, which requires a graphical user systemd manager. Explicit headless attempts failed before launch with `NameHasNoOwner` for `org.freedesktop.systemd1`; they are retained and are **not passes**. A native control could start a trivial unit through the manager's private path, but that does not qualify the broker's session-bus route. A diagnostic print was added only to the disposable source copy to identify the error, and removed before the final workspace run. Production app-launch code was not changed.

An earlier parallel Mac rerun hit its test's two-second Unix socket read deadline (`WouldBlock`) in `one_private_request_streams_one_validated_terminal_result`. Its log is retained. The final full suite passed with test concurrency set to one; production deadlines and test assertions were not relaxed. Linux Rust 1.100.1 emitted existing `fetch_update` deprecation warnings; the warning-free Clippy result is for the pinned 1.98 Mac toolchain.

All source, dependencies, build output, VM overlays and logs were local on LaCie. Local evidence: Daily project's `support/capability-catalogue-2026-12-10/`. No credential enrollment, real-model inference, GitHub, CI or full image build occurred. Daily's installed core/model settings were not changed. This is source/target-Linux test evidence, not an installed-package, clean-image, real-model correctness or physical-device gate.

The registry grants no new authority. It does not expose all 12 tools through Ask Blossom, register the experimental package installer, enable plan execution, or eliminate wrong-but-allowed model proposals. The failed model path stays off by default. External typed protocols need their own explicit catalogue integration, as described in ADR-0040.

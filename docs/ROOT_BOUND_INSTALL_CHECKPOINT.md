# Root-bound installation: local package checkpoint

2026-12-10. Experimental package `blossom-app-installer 0.1.0-6`, ARM64 disposable overlay `blossom-bound-install.saX8ULpL`, based on read-only `GNOME-approval-7114de0.qcow2`. No Daily change, GitHub, CI or image build.

| Case | Real password prompts | Package changes | Result |
|---|---:|---|---|
| Wrong password | 1 | none | authorization_denied |
| Configuration changed after preview; correct password | 1 | none | configuration_changed, started=false |
| Correct password, Calculator | 1 | gnome-calculator 51.1-1 + libgee 0.20.8-1, exact preview | verified |
| Separate tree installation | 1 fresh prompt | tree 2.1.0-1, exact preview | verified |
| Unanswered password prompt beyond 120-second lease | 1 | none | approval_no_longer_live |
| Replay completed IDs | 0 additional | none | unknown_approval |

The password was random per run, handled in RAM/private PTY and not recorded. The overlay account was relocked afterwards. Final package rebuild: 27 Linux tests passed; a subsequent Linux run with the classifier-probe tests passed 33 tests; `pacman -Qkk` found 29 package files, zero altered. Local coordinator suite includes session-switch, prompt cancellation and disconnected-result cleanup tests.

Earlier attempts are retained as diagnostic evidence, not erased: initial inactive-session refusals did not measure password rejection; native download commits failed before the service explicitly supplied UID/GID switching capabilities. The final correct-password run succeeded on an uncached native download. No downloader sandbox or NoNewPrivileges bypass was used.

This checkpoint does not qualify missing-agent, live lock, maximum UI disclosure, crash recovery, model correctness or a clean image. Root execution of signed package scripts remains administrator authority. Installed-set verification is not a complete filesystem effect proof. See ADR-0039.

A further downloader observation captured UID 970 with effective, permitted and ambient capabilities all zero and NoNewPrivileges=1. Inheritable capabilities remained nonzero; this is not described as “all capabilities cleared.” That observational run targeted gnome-clocks and its installation failed at native retrieval (code 49), with zero inventory changes. Only the privilege-drop observation passed; the installation did not. The failed run remains in the ledger.

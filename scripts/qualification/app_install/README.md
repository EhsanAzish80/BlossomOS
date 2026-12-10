# Experimental native installer PAM gate

Run only in a throwaway Linux overlay, never Daily or a real user machine. The harness enrolls a random one-run password for `blossom` via stdin, stops GDM to remove the session agent, registers `pkttyagent` for the exact non-root client PID/start-time, and tests missing agent, wrong password and correct password. It relocks the password in `finally`. No password is saved to disk, argv, environment, ledgers or authentication transcripts.

Root must create `/run/blossom-qualification/disposable-app-install` containing `DISPOSABLE_APP_INSTALL_ONLY` in the disposable guest, then invoke `python3 real_pam.py --disposable-overlay`. This explicit marker is absent from shipped packages and images. The machine must have a compatible current repository snapshot, the prototype package, `pkttyagent`, `faillock` and an uninstalled Chromium. Do not use an isolated database refresh on Arch to prepare the fixture; fully update the test system when needed.

The final positive case installs Chromium and its exact simulated dependency versions. The test compares a separate `pacman -Q` inventory before/after, counts password prompts, and retains no raw PTY transcript. The ledger is `/var/tmp/native-auth-attempts.jsonl`; summary is `/var/tmp/native-auth-summary.json`. Preserve the small evidence, then delete the credentialed overlay.

This is native PackageKit authorization evidence, not a root-side Blossom exact-plan approval qualification. The remaining gaps are in ADR-0039.

## Root-held adapter checkpoint

`root_real_pam.py --disposable-overlay` and `root_client.py` exercise the new system-bus service. The root-owned `/run/blossom-qualification/disposable-app-install` marker must contain `DISPOSABLE_APP_INSTALL_ONLY` and must not be writable by non-root users. Run only on a disposable overlay with an active, unlocked graphical session and the experimental package installed. The harness changes that overlay's blossom password temporarily, keeps it in RAM/PTY only, and locks it in `finally`. It must never be run on Daily. It installs `gnome-calculator` and `tree`, which must initially be absent; it never removes already installed packages to make a case pass. Its five cases assert exact package changes, zero-effect refusals, replay refusal and one real password request per operation, and live expiry cancelling an unanswered prompt. This is a partial adapter gate, not the full shipping or model-correctness gate.

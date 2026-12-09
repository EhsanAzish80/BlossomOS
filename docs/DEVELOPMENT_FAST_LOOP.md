# Blossom package fast loop

Use this loop for service and package changes in a disposable VM overlay. A
clean image build remains a separate qualification gate.

1. Build the changed packages locally in the ARM64 VM.
2. Install them with `pacman -U`.
3. Reload system and user-manager unit definitions.
4. Restart every user or system service supplied by the changed packages.
5. As root inside the guest, verify the specific archives passed to `pacman -U`
   against the running installation. Supply exact local artifact paths. For
   example, with the two installed archive paths held in shell variables, run
   `python3 -B scripts/verify_installed_packages.py "$core_package" "$shell_package"`.
   Each package's version must match. For the core and shell, selected broker,
   plugin, launcher and QML files must also match the archive's SHA-256 digests,
   which catches stale builds with the same package release. The check runs
   `verify_no_stale_blossom_processes.sh` after comparing files. Restart any
   affected service still running a replaced executable and repeat the check.
6. Run the relevant probe and print the journal for any failed unit.

Do not treat this loop as clean-image, boot, installer or physical-hardware
evidence. A/B updates reboot into the new deployment, so the stale-process
tripwire is specifically protection for development package iteration.

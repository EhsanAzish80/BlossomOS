# Offline owner-account maintenance

This is a manual procedure for the installation's authorized owner or maintainer.
It is not a qualified Blossom recovery wizard. No recovery account, default
password or recovery code is supplied. Physical hardware qualification remains
pending; do not assume an Arch x86 USB boots an ARM64 VM, or that a future A/B
installation has Daily's current layout.

## Before resetting anything

- For the current three-attempt PAM cooldown, wait the full 60 seconds before
  retrying. Login, unlock and polkit share the counter. Check keyboard layout,
  Caps Lock and numeric keypad input first. A PAM system error needs diagnosis,
  not repeated password changes or disabling authentication policy.
- Save the stopped VM's complete bundle or make a verified backup of the physical
  installation before maintenance. Do not overwrite current files by restoring
  an old VM rollback merely to change a password.
- Use trusted rescue media compatible with the installed architecture and verify
  its publisher signature using a trusted verification key. Keep the procedure
  offline. Do not run an installer, format partitions or guess a device name.

## Reset a forgotten owner password

1. Boot the verified rescue environment. On a VM, keep its normal disk attached
   and boot compatible rescue media; do not launch a second writer against the
   same disk. On physical hardware, positively identify the installation using
   filesystem UUIDs, its marker and recorded layout. `lsblk -f` is useful for
   inspection. A disk label by itself is not enough.
2. If encrypted, unlock the correct volume with its existing passphrase or
   separately stored recovery key. A login-password reset cannot replace this
   key. Without a usable encryption key, stop and use a separately accessible
   backup; resetting a login password does not decrypt the disk.
3. Mount the identified installation at `/mnt`, including its account-state
   filesystem and any separate filesystems needed by the installed tools. For a
   subvolume or A/B layout, identify the active root and authoritative account
   state first; do not reset an inactive slot or change boot selection casually.
   Stop for qualified assistance if the layout or write policy is unclear. This
   guide supplies no generic partition, subvolume or boot-repair command.
4. Confirm `/mnt/etc/os-release` describes the intended installation and inspect
   `/mnt/etc/passwd` to identify its existing owner login. The current Daily
   account is `blossom`; do not assume every future installation uses that name.
   From a compatible Arch rescue environment, use the installed password tool:

   ```sh
   arch-chroot /mnt passwd OWNER_LOGIN
   ```

   Replace `OWNER_LOGIN` with the verified existing owner login. The owner enters
   and confirms the new password interactively inside the rescue console. Do not
   put it in shell arguments, logs, chat or scripts. Do not delete password
   fields, edit shadow files manually, unlock root or create a replacement admin.
5. Leave group membership, sudoers and `timestamp_timeout` unchanged. Do not
   disable faillock, PAM, polkit or the screen lock. A cooldown is temporary; the
   reset must not become a permanent authentication exception. Keep a maintenance
   note recording the installation, date and password-reset action, without any
   credential material.
6. Exit maintenance, sync and unmount the installed filesystems cleanly, close
   any encryption mapping, then boot the normal installation without the rescue
   medium. Verify normal login and lock/unlock; check that Blossom reports
   healthy protections. Verify a normal privileged password prompt when no valid
   sudo timestamp exists. Do not change cache settings to manufacture a prompt.

The reset changes the login credential only. A GNOME keyring or another secret
store protected by the old password may remain locked; it may require that old
password or its own backup. Do not delete it as a login fix. Disk encryption,
encrypted application data and signing-key passphrases are separate credentials.

## Security and qualification limits

An unencrypted disk writable from rescue media is not protected from a physical
attacker by its login password. This procedure does not establish owner identity
or satisfy ADR-0038's proposed secure recovery mechanism. Encryption keys must
remain separately protected; trusted media is necessary for safe maintenance,
but is not itself proof of authorization. Follow ADR-0029's verified installation
and slot rules for any boot-selection repair; no such repair is part of this
password-only procedure.

No password reset, VM boot or account change was performed to write this guide.
A complete end-to-end recovery rehearsal and physical-machine qualification are
not claimed. References: [Arch password recovery](https://wiki.archlinux.org/title/Reset_lost_root_password)
and the [`arch-chroot` manual](https://man.archlinux.org/man/arch-chroot.8).

# ARM64 owner preview

This recipe creates a personal disk from a new copy-on-write overlay over the 9 December 2026 ARM64 labwc development image. The immutable base SHA-256 is `df4db6c2c4e5de40cfb36993960d157114ee1dc91c3d217b08615aaa453938e3`. The development and qualification image builds keep their own login flow.

Stage the files in this directory on a read-only preparation share at `/run/blossom-local-packages` inside the disposable guest. Include the three archives named in the pinned checksum manifest, the package and runtime verification scripts and their supporting modules from the matching source, and the shipped labwc greeter drop-in and desktop entry. Stage the local preparation tool `scripts/distribution/prepare_arm64_owner_overlay.sh` beside those inputs. Run it as root only inside that fresh guest. The tool stays on the preparation share. Verify the installed receipt, power down, and detach the share and guest-agent transport before first use. Keep the base and the saved overlay together on LaCie.

The first boot opens a local password prompt on tty1 for the locked `blossom` account. The owner chooses and confirms a password there. The guest then boots into the graphical greeter. Root stays locked, SSH stays disabled, and administrative commands require the owner's password. Neither a qualification account nor an authentication bypass belongs in the personal disk. Verify enrollment on a disposable child so that the actual owner's password has never been set by the tester.

For ordinary startup choose the offline launcher. The optional networked launcher grants the guest outbound access using QEMU user-mode networking. Neither launcher forwards incoming ports, shares host files, or attaches a guest agent.

## Mac launcher files

Copy the contents of `macos/` to the saved VM folder beside `daily.qcow2` and
`evidence/`. Preserve the executable permissions on the two Finder launchers.
Place `qemu_desktop.py` from this profile and
`scripts/distribution/arm64_overlay.py` in the bundle's `support/` directory.
Write the absolute path of the original backing image as one line in
`support/base-image.path` when preparing the local bundle. The launcher checks
the existing installation and enrollment receipts before opening the saved disk.

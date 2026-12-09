# Blossom OS ARM64 development image

This target is the fast local desktop-development companion to the reviewed
`x86_64` release media. It boots a native AArch64 guest under Apple's
Hypervisor Framework, so Apple-silicon Macs do not emulate an Intel CPU.

It is deliberately a generic UEFI virtual-machine image. It is not an Apple
silicon bare-metal installer and must never be written to a physical Mac disk.
The physical release path remains the separately qualified `x86_64` image.

The image starts from the official generic Arch Linux ARM root filesystem and
installs the same Blossom packages, shell, compositor, portal, and desktop
applications used by the release candidate. The source checkout is shared;
only the kernel, boot path, CPU architecture, and hardware-specific packages
differ.

Build and launch on an Apple-silicon Mac:

```sh
scripts/distribution/build_arm64_development_image_macos.sh
scripts/distribution/run_arm64_development_vm_macos.sh
```

The launcher keeps your files in the overlay under `BLOSSOM_ARM64_VM_STATE`. Keep its original base image at its original path. To try a new base, choose a new state directory. If the saved overlay names a different base or predates the base, the launcher stops and preserves the guest disk. The timestamp check is a change warning. Verify the base against its recorded checksum when restoring from backup.

Choose a fresh output directory for each image gate. A saved image may back a running VM. The builder refuses to replace an existing candidate or adopt another build’s work directory. A terminated build can leave a lock; a separate output directory lets the next run proceed while its evidence is preserved.

The builder reuses `.local-arm64/cache` and writes its result under
`.local-arm64/image`. No GitHub Actions workflow is involved.

For the ADR-0037 labwc candidate, use the trusted-approval profile. It installs
the password qualification probe, checks that the qualification bypass is
absent, and starts the desktop with the packaged labwc configuration. The
candidate selects the wlr portal for screenshots and screencasts.

```sh
BLOSSOM_ARM64_COMPOSITOR=labwc BLOSSOM_ARM64_IMAGE_MODE=trusted-approval \
  scripts/distribution/build_arm64_development_image_macos.sh
BLOSSOM_ARM64_COMPOSITOR=labwc \
  BLOSSOM_ARM64_TRUSTED_APPROVAL_STATE="$PWD/.local-arm64-labwc-trusted-approval/qualification" \
  scripts/distribution/qualify_arm64_trusted_approval_macos.sh \
  "$PWD/.local-arm64-labwc-trusted-approval/image/blossom-os-arm64-development.qcow2"
```

The candidate writes the selected compositor to
`/usr/share/blossom-os/image-compositor`. Check the compositor in the running
graphical session as part of image qualification.

For the fastest visual review on macOS, import the generated QCOW2 into UTM as
an Apple Virtualization ARM64 VM with a VirtIO GPU. Keep UTM's Retina Mode off;
the image includes the SPICE display agent for dynamic resolution and clipboard
integration and the QEMU guest agent for local VM inspection. These integrations
take effect in the next image assembled from this recipe; they do not modify an
already-built QCOW2.

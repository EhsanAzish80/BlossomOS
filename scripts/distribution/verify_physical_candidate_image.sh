#!/usr/bin/env bash
set -euo pipefail
if (($# != 1)); then echo "usage: verify_physical_candidate_image.sh ISO" >&2; exit 2; fi
iso=$(realpath "$1")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
bsdtar -xf "$iso" -C "$work" blossom/x86_64/airootfs.sfs
squashfs="$work/blossom/x86_64/airootfs.sfs"
root="$work/root"
executables=(
 usr/bin/gnome-shell usr/bin/gdm usr/bin/nautilus
 usr/lib/blossom-os/blossom-shell-service usr/lib/blossom-os/blossom-gnome-broker
 usr/lib/blossom-os/blossom-gnome-client usr/lib/blossom-os/gnome-approval-session-guard
 usr/lib/blossom-os/blossom-model-gateway usr/lib/blossom-os/blossom-privileged-helper
 usr/lib/blossom-os/blossom-desktop-launcher usr/lib/blossom-os/blossom-installer
 usr/local/bin/blossom-desktop-probe usr/local/bin/blossom-install-observe
 usr/local/libexec/blossom-graphical-install-backend
)
required_files=(
 usr/share/blossom-os/gnome/GnomeHost.qml usr/share/blossom-os/gnome/GnomeApprovalCard.qml
 usr/share/blossom-os/installer/Main.qml
 usr/lib/systemd/user/blossom-desktop-launcher.service
 usr/lib/systemd/system/blossom-shell-broker@.service
 usr/lib/systemd/system/blossom-gnome-approval-guard.service
 usr/lib/systemd/system/user@1000.service.wants/blossom-shell-broker@1000.service
 usr/share/blossom-os/protected-packages
 root/blossom-rootfs.tar.zst root/blossom-rootfs.manifest.json root/blossom-rootfs.tar.zst.sha256
)
unsquashfs -quiet -d "$root" "$squashfs" "${executables[@]}" "${required_files[@]}"
for path in "${executables[@]}"; do
 test -f "$root/$path" || { echo "candidate missing runtime: /$path" >&2; exit 1; }
 test -x "$root/$path" || { echo "candidate runtime is not executable: /$path" >&2; exit 1; }
done
(cd "$root/root"; sha256sum --check --status blossom-rootfs.tar.zst.sha256) || {
 echo "candidate embedded rootfs digest does not match" >&2; exit 1;
}
for path in "${required_files[@]}"; do
 test -f "$root/$path" || { echo "candidate missing desktop content: /$path" >&2; exit 1; }
done
grep -Fq 'GnomeApprovalCard {' "$root/usr/share/blossom-os/gnome/GnomeHost.qml"
grep -Fq 'BindsTo=user@%i.service' "$root/usr/lib/systemd/system/blossom-shell-broker@.service"
installed="$work/installed"
mkdir -p "$installed"
tar --zstd -xf "$root/root/blossom-rootfs.tar.zst" -C "$installed" \
 ./etc/gdm/custom.conf ./etc/systemd/system/default.target ./etc/systemd/system/display-manager.service \
 ./usr/share/wayland-sessions/gnome.desktop ./usr/share/blossom-os/protected-packages
grep -Fq 'AutomaticLoginEnable=False' "$installed/etc/gdm/custom.conf"
grep -Fq 'gnome-session' "$installed/usr/share/wayland-sessions/gnome.desktop"
[[ $(readlink "$installed/etc/systemd/system/display-manager.service") == /usr/lib/systemd/system/gdm.service ]]
if tar --zstd -tf "$root/root/blossom-rootfs.tar.zst" | grep -Eq 'getty@tty1.*autologin|home/blossom/'; then
 echo "installed rootfs retained a fixed user or console autologin" >&2; exit 1
fi
echo "Candidate native GNOME live and installed filesystem boundaries passed."

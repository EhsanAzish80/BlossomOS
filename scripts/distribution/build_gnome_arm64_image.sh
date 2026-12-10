#!/usr/bin/env bash
# Assemble a fresh ARM64 GNOME test image from pinned inputs and local packages.
set -euo pipefail
# Isolate all chroot mounts before creating them. PrivateTmp service namespaces
# otherwise receive shared mounts and keep the image filesystem live after unmount.
if [[ ${BLOSSOM_IMAGE_PRIVATE_MOUNT_NS:-0} != 1 ]]; then
    exec unshare --mount --propagation private env BLOSSOM_IMAGE_PRIVATE_MOUNT_NS=1 "$0" "$@"
fi
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
source "$repo/scripts/distribution/image_mounts.sh"
work=${1:?usage: build_gnome_arm64_image.sh /output/unique-directory}
case "$work" in /output/*) ;; *) echo "output must be on the isolated build disk" >&2; exit 2;; esac
[[ $(uname -m) == aarch64 && ! -e $work ]] || exit 2
mkdir -p "$work/root"
root="$work/root"
raw="$work/blossom-gnome-arm64.raw"
test -n "${BLOSSOM_IMAGE_COMMIT:-}"
[[ $BLOSSOM_IMAGE_COMMIT =~ ^[0-9a-f]{40}$ ]]
grep -q ': OK$' /output/rootfs-check.log
for file in /output/packages/blossom-core-*.pkg.tar.* /output/packages/blossom-shell-*.pkg.tar.* /output/packages/blossom-gnome-integration-*.pkg.tar.* /output/packages/blossom-gnome-desktop-defaults-*.pkg.tar.*; do test -f "$file"; done
truncate -s 20G "$raw"
sgdisk --clear --new=1:2048:+512M --typecode=1:ef00 --change-name=1:BLOSSOM_EFI --new=2:0:0 --typecode=2:8300 --change-name=2:BLOSSOM_GNOME "$raw" >/dev/null
loop=$(losetup --find --show --partscan "$raw")
cleanup() {
    status=$?
    set +e
    if mountpoint -q "$root"; then
        quiesce_image_keyrings "$root"
        for directory in opt/blossom-packages var/cache/pacman/pkg run dev proc sys boot; do
            mountpoint -q "$root/$directory" && unmount_image_tree "$root/$directory"
        done
        unmount_image_tree "$root"
    fi
    losetup -d "$loop"
    exit "$status"
}
trap cleanup EXIT
udevadm settle
mkfs.fat -F32 -n BLOSSOM_EFI "${loop}p1" >/dev/null
mkfs.ext4 -q -L BLOSSOM_GNOME "${loop}p2"
mount "${loop}p2" "$root"
bsdtar -xpf /output/cache/ArchLinuxARM-aarch64-latest.tar.gz -C "$root"
mkdir -p "$root/boot"
mount "${loop}p1" "$root/boot"
mount -t proc proc "$root/proc"
for directory in sys dev run; do mount --rbind "/$directory" "$root/$directory"; mount --make-rslave "$root/$directory"; done
mkdir -p "$root/var/cache/pacman/pkg" "$root/opt/blossom-packages"
mount --bind /output/cache/pacman/pkg "$root/var/cache/pacman/pkg"
mount --bind /output/packages "$root/opt/blossom-packages"
cp /output/cache/sync/*.db "$root/var/lib/pacman/sync/"
chroot "$root" pacman-key --init >/dev/null
chroot "$root" pacman-key --populate archlinuxarm >/dev/null
mapfile -t packages < <(sed -E '/^[[:space:]]*(#|$)/d' "$repo/distribution/arm64-dev/packages.aarch64")
mapfile -t native < "$repo/distribution/arm64-dev/packages.gnome.aarch64"
# Frozen sync databases and a populated local cache keep assembly independent of mirror changes.
chroot "$root" pacman -Su --needed --noconfirm "${packages[@]}" "${native[@]}"
chroot "$root" /bin/bash -c 'pacman -U --noconfirm /opt/blossom-packages/*.pkg.tar.*'
chroot "$root" userdel --remove alarm 2>/dev/null || true
chroot "$root" groupdel alarm 2>/dev/null || true
chroot "$root" userdel blossom 2>/dev/null || true
chroot "$root" groupadd --force blossom
if [[ $(chroot "$root" getent group blossom | cut -d: -f3) != 1000 ]]; then chroot "$root" groupmod --gid 1000 blossom; fi
chroot "$root" groupadd --system --force blossom-ai
chroot "$root" useradd --uid 1000 --gid blossom --create-home --groups wheel,audio,video,blossom-ai --shell /bin/bash blossom
chroot "$root" usermod --password '!' root
chroot "$root" usermod --password '!' blossom
install -d -m700 -o1000 -g1000 "$root/home/blossom/Workspace"
install -d -m755 -o1000 -g1000 "$root/home/blossom/Documents" "$root/home/blossom/Downloads" "$root/home/blossom/.config"
for directory in gtk-3.0 gtk-4.0; do
    install -d -m755 -o1000 -g1000 "$root/home/blossom/.config/$directory"
    printf 'file:///home/blossom/Workspace Blossom Workspace\n' >"$root/home/blossom/.config/$directory/bookmarks"
done
cat >"$root/home/blossom/.config/mimeapps.list" <<'MIME'
[Default Applications]
inode/directory=org.gnome.Nautilus.desktop;
text/plain=org.gnome.TextEditor.desktop;
x-scheme-handler/http=firefox.desktop;
x-scheme-handler/https=firefox.desktop;
MIME
chroot "$root" chown -R blossom:blossom /home/blossom
chmod 700 "$root/home/blossom"
install -d "$root/etc/gdm" "$root/var/lib/AccountsService/users"
cat >"$root/etc/gdm/custom.conf" <<'GDM'
[daemon]
DefaultSession=gnome.desktop
AutomaticLoginEnable=False
GDM
printf '[User]\nSession=gnome\nXSession=gnome\nSystemAccount=false\n' >"$root/var/lib/AccountsService/users/blossom"
chmod 600 "$root/var/lib/AccountsService/users/blossom"
for unit in greetd.service sshd.service sshd.socket; do systemctl --root="$root" disable "$unit" 2>/dev/null || true; done
systemctl --root="$root" enable gdm.service NetworkManager.service qemu-guest-agent.service blossom-gnome-approval-guard.service
systemctl --root="$root" set-default graphical.target
for unit in blossom-shell-ui.service blossom-desktop-shell.service blossom-polkit-agent.service xdg-desktop-portal-hyprland.service xdg-desktop-portal-wlr.service; do
    install -d "$root/etc/systemd/user"; ln -s /dev/null "$root/etc/systemd/user/$unit"
done
systemctl --root="$root" mask systemd-resolved.service systemd-resolved-varlink.socket systemd-resolved-monitor.socket
install -d "$root/etc/NetworkManager/conf.d"
printf '[main]\ndns=default\nrc-manager=file\n' >"$root/etc/NetworkManager/conf.d/10-blossom-dns.conf"
install -d "$root/usr/local/share/applications"
sed '/^\[Desktop Entry\]/a NotShowIn=GNOME;' "$root/usr/share/applications/org.blossomos.Settings.desktop" >"$root/usr/local/share/applications/org.blossomos.Settings.desktop"
chroot "$root" update-desktop-database /usr/local/share/applications
chroot "$root" glib-compile-schemas /usr/share/glib-2.0/schemas
install -d "$root/etc/mkinitcpio.conf.d"
cat >"$root/etc/mkinitcpio.conf.d/blossom-arm64.conf" <<'INIT'
MODULES=(virtio_pci virtio_blk virtio_gpu virtio_input virtio_net virtio_console)
HOOKS=(base udev autodetect modconf kms keyboard keymap consolefont block filesystems fsck)
INIT
chroot "$root" mkinitcpio -P
uuid=$(blkid -s UUID -o value "${loop}p2")
install -d "$root/boot/EFI/BOOT" "$root/boot/loader/entries"
cp "$root/usr/lib/systemd/boot/efi/systemd-bootaa64.efi" "$root/boot/EFI/BOOT/BOOTAA64.EFI"
printf 'default blossom-gnome.conf\ntimeout 1\neditor no\n' >"$root/boot/loader/loader.conf"
cat >"$root/boot/loader/entries/blossom-gnome.conf" <<BOOT
title Blossom OS GNOME ARM64
linux /Image
initrd /initramfs-linux.img
options root=UUID=$uuid rw quiet loglevel=3 console=tty1 console=ttyAMA0,115200
BOOT
printf 'UUID=%s / ext4 defaults,noatime,errors=remount-ro 0 1\nLABEL=BLOSSOM_EFI /boot vfat umask=0077 0 2\n' "$uuid" >"$root/etc/fstab"
printf 'blossom-gnome\n' >"$root/etc/hostname"
: >"$root/etc/machine-id"
install -d "$root/usr/share/blossom-os"
printf '%s\n' "$BLOSSOM_IMAGE_COMMIT" >"$root/usr/share/blossom-os/image-source-commit"
printf 'gnome\n' >"$root/usr/share/blossom-os/image-compositor"
chroot "$root" pacman -Q >"$work/packages.txt"
[[ $(chroot "$root" passwd -S root | awk '{print $2}') == L ]]
[[ $(chroot "$root" passwd -S blossom | awk '{print $2}') == L ]]
! chroot "$root" pacman -Q blossom-qualification >/dev/null 2>&1
! find "$root/etc/polkit-1" "$root/usr/share/polkit-1" -type f -iname '*qualification*' | grep -q .
! find "$root/usr/share/gnome-shell/extensions" -name '*missing-agent*' | grep -q .
chroot "$root" pacman -Qkk blossom-core blossom-shell blossom-gnome-integration >"$work/package-integrity.txt"
quiesce_image_keyrings "$root" || true
for directory in opt/blossom-packages var/cache/pacman/pkg run dev proc sys boot; do unmount_image_tree "$root/$directory"; done
unmount_image_tree "$root"
set +e
e2fsck -f -p "${loop}p2"
status=$?
set -e
(( status <= 1 ))
losetup -d "$loop"
trap - EXIT
sync
sha256sum "$raw" >"$work/SHA256SUMS.raw"
echo "Clean GNOME image assembled from $BLOSSOM_IMAGE_COMMIT"

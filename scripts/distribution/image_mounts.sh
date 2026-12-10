#!/usr/bin/env bash
# Helpers for a private image-build mount namespace.
quiesce_image_keyrings() {
    local root=$1
    chroot "$root" gpgconf --homedir /etc/pacman.d/gnupg --kill all 2>/dev/null || true
    chroot "$root" gpgconf --kill all 2>/dev/null || true
}
unmount_image_tree() {
    local path=$1 attempt
    # GnuPG acknowledges shutdown before all device descriptors have closed.
    for attempt in {1..50}; do
        umount -R "$path" 2>/dev/null && return 0
        sleep 0.1
    done
    umount -R "$path"
}

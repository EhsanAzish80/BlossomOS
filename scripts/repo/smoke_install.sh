#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
pacman -Syu --noconfirm --needed curl gnupg sudo python
expected=$(gpg --batch --with-colons --show-keys "$repo/distribution/repo/blossom-repo.asc" | awk -F: '$1=="fpr" {print $10; exit}')
pacman-key --init
pacman-key --populate archlinux
pacman-key --add "$repo/distribution/repo/blossom-repo.asc"
pacman-key --lsign-key "$expected"
cat >> /etc/pacman.conf <<'CONF'

[blossom]
SigLevel = Required DatabaseRequired
Server = https://github.com/EhsanAzish80/BlossomOS/releases/download/repo-x86_64
CONF
useradd -m -G wheel blossom
[[ $(id -u blossom) == 1000 ]]
mapfile -t packages < <(python3 -c 'from scripts.repo.check_artifacts import PUBLISHED; print("\n".join(PUBLISHED))')
pacman -Syu --noconfirm "${packages[@]}"
for package in "${packages[@]}"; do pacman -Q "$package"; done
test ! -d /usr/share/blossom-os/qualification
if pacman -Q blossom-qualification; then exit 1; fi
# shellcheck disable=SC2016 # Expansion belongs to the login shell.
runuser -l blossom -c 'test "$USER" = blossom && test -d "$HOME"'
echo SIGNED_CHANNEL_FRESH_ARCH_INSTALL_PASSED

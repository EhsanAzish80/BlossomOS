#!/usr/bin/env bash
# shellcheck disable=SC2034
iso_name="blossom-os"
iso_label="BLOSSOM_090"
iso_publisher="Blossom OS <https://blossom.3nsofts.com>"
iso_application="Blossom OS evidence installer"
iso_version="0.9.0-evidence"
install_dir="blossom"
buildmodes=('iso')
bootmodes=('uefi-x64.systemd-boot.esp' 'uefi-x64.systemd-boot.eltorito')
arch="x86_64"
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=(-comp zstd -Xcompression-level 15)
file_permissions=(
  ["/root/.automated_script.sh"]="0:0:755"
  ["/usr/lib/blossom-os/blossom-shell-service"]="0:0:755"
  ["/usr/lib/blossom-os/blossom-model-gateway"]="0:0:755"
  ["/usr/lib/blossom-os/blossom-privileged-helper"]="0:0:755"
  ["/usr/lib/blossom-os/blossom-gnome-client"]="0:0:755"
  ["/usr/lib/blossom-os/blossom-desktop-launcher"]="0:0:755"
  ["/usr/lib/blossom-os/blossom-installer"]="0:0:755"
  ["/usr/local/bin/blossom-desktop-probe"]="0:0:755"
  ["/usr/local/libexec/blossom-provision-live-user"]="0:0:755"
  ["/usr/local/bin/blossom-evidence-install"]="0:0:755"
  ["/usr/local/bin/blossom-install-observe"]="0:0:755"
  ["/usr/local/libexec/blossom-graphical-install-backend"]="0:0:755"
)

#!/usr/bin/bash
set -euo pipefail
cd /run/blossom-local-packages
test "$(cat /usr/share/blossom-os/image-source-commit)" = c527b9046460a11f280705e5d47390b6c5eaad3c
test "$(cat /usr/share/blossom-os/image-compositor)" = labwc
test "$(id -u blossom)" = 1000
test "$(passwd -S blossom | cut -d ' ' -f 2)" = L
test ! -e /var/lib/blossom-os/owner-enrolled
test -d /home/blossom/Workspace
workspace_entry=$(find /home/blossom/Workspace -mindepth 1 -maxdepth 1 -print -quit)
test -z "$workspace_entry"
test "$(grep '^Exec=' /usr/share/wayland-sessions/blossom.desktop)" = "Exec=/usr/bin/labwc -C /usr/share/blossom-os/labwc"
mapfile -t archives < <(awk '{print $2}' packages.sha256)
test "${#archives[@]}" = 3
for archive in "${archives[@]}"; do
  [[ $archive =~ ^blossom-(core|shell|model-runtime)-[a-z0-9.-]+-aarch64\.pkg\.tar\.(xz|zst)$ ]] || exit 17
done
sha256sum --check --strict packages.sha256
systemctl stop greetd.service
loginctl terminate-user blossom || true
systemctl stop blossom-shell-broker@1000.service blossom-privileged-helper.service blossom-model-gateway.service blossom-model-llama-cpp.service
systemctl disable --now blossom-trusted-approval-qualification.service
if pacman -Q blossom-trusted-approval-qualification >/dev/null 2>&1; then
  pacman -R --noconfirm blossom-trusted-approval-qualification
fi
if pacman -Q blossom-qualification >/dev/null 2>&1; then exit 11; fi
if find /etc/polkit-1/rules.d /usr/share/polkit-1/rules.d -name '*qualification*' -print -quit | grep -q .; then exit 12; fi
test ! -e /usr/lib/blossom-os/probe-trusted-approval
test ! -e /usr/lib/blossom-os/qualify-agent-pipeline
test ! -e /usr/lib/systemd/system/blossom-shell-broker@.service.d/50-model-routing.conf
test ! -e /usr/share/polkit-1/rules.d/49-blossom-model-effect-qualification.rules
pacman --noconfirm -U -- "${archives[@]}"
install -Dm0755 blossom-owner-setup /usr/local/libexec/blossom-owner-setup
install -Dm0644 blossom-owner-setup.service /etc/systemd/system/blossom-owner-setup.service
install -Dm0644 blossom-owner-setup.target /etc/systemd/system/blossom-owner-setup.target
install -Dm0644 50-blossom-sessions.conf /etc/systemd/system/greetd.service.d/50-blossom-sessions.conf
install -Dm0644 blossom.desktop /usr/share/blossom-os/greeter-sessions/wayland/blossom.desktop
install -d -m0755 /usr/share/blossom-os/greeter-sessions/x11
cmp blossom.desktop /usr/share/wayland-sessions/blossom.desktop
test -z "$(find /usr/share/blossom-os/greeter-sessions/x11 -mindepth 1 -print -quit)"
test "$(find /usr/share/blossom-os/greeter-sessions/wayland -mindepth 1 -printf '%f\n')" = blossom.desktop
systemctl daemon-reload
install -m0644 greetd.toml /etc/greetd/config.toml
if grep -q '^\[initial_session\]' /etc/greetd/config.toml; then exit 13; fi
test -x /usr/bin/passwd
test -x /usr/bin/regreet
test -x /usr/bin/cage
# The source image retains build artifacts in /opt. Drop the qualification
# package archive from this copy only: no test client travels in the daily VM.
for cache in /opt/blossom-packages /var/cache/pacman/pkg; do
  test -d "$cache" || continue
  find "$cache" -maxdepth 1 -type f \( -name 'blossom-trusted-approval-qualification-*.pkg.tar.*' -o -name 'blossom-qualification-*.pkg.tar.*' \) -delete
done
for unit in systemd-resolved-varlink.socket systemd-resolved-monitor.socket; do
  systemctl mask --now "$unit"
done
systemctl daemon-reload
systemd-analyze verify blossom-owner-setup.target blossom-owner-setup.service
systemctl set-default blossom-owner-setup.target
systemctl disable blossom-model-gateway.service blossom-model-llama-cpp.service blossom-model-netns.service
printf 'inherited_root_state=%s\n' "$(passwd -S root | cut -d ' ' -f 2)"
usermod --password '!' root
test "$(passwd -S root | cut -d ' ' -f 2)" = L
printf 'root_state=L\n'
for unit in sshd.service sshd.socket; do
    if systemctl is-enabled --quiet "$unit" 2>/dev/null || systemctl is-active --quiet "$unit"; then
        systemctl disable --now "$unit"
    fi
    if systemctl is-enabled --quiet "$unit" 2>/dev/null || systemctl is-active --quiet "$unit"; then exit 15; fi
done
test -z "$(ss -H -ltn '( sport = :22 )')"
id -nG blossom | tr ' ' '\n' | grep -Fx wheel
grep -Fx '%wheel ALL=(ALL:ALL) ALL' /etc/sudoers.d/10-blossom-wheel
if sudo -l -U blossom | grep -q NOPASSWD; then exit 16; fi
printf 'owner_wheel=password_required sshd=inactive_and_disabled tcp22=no_listener\n'
for acct in alarm builder; do if id "$acct" >/dev/null 2>&1; then exit 14; fi; done
systemctl preset fstrim.timer
python3 -B scripts/verify_installed_packages.py "${archives[@]}"
python3 -B scripts/package_llama_cpp_runtime.py --verify-installed-root / --architecture aarch64 --gateway-binary /usr/lib/blossom-os/blossom-model-gateway
pacman -Qkk blossom-core blossom-shell blossom-model-runtime
test "$(systemctl get-default)" = blossom-owner-setup.target
test "$(passwd -S blossom | cut -d ' ' -f 2)" = L
test ! -e /var/lib/blossom-os/owner-enrolled
sync
printf 'BLOSSOM_OWNER_ENROLLMENT_PENDING\n'

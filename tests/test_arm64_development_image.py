import configparser
import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class Arm64DevelopmentImageTests(unittest.TestCase):
    def test_both_builders_stage_the_licence_and_storage_defaults_needed_by_packages(self):
        scripts = ROOT / "scripts/distribution"
        arm = (scripts / "build_arm64_development_image.sh").read_text()
        physical = (scripts / "build_physical_candidate.sh").read_text()
        self.assertIn("Cargo.lock LICENSE apps core distribution/packages distribution/storage", arm)
        self.assertIn('"$repo/LICENSE"', physical)
        self.assertIn('"$repo/distribution" "$build/source/"', physical)
        for name in ("60-blossom-limits.conf", "60-blossom-storage.preset"):
            self.assertTrue((ROOT / "distribution/storage" / name).is_file())
        self.assertIn("preset fstrim.timer", arm)
        self.assertIn("preset fstrim.timer", physical)

    def test_blossom_packages_are_native_on_both_release_architectures(self):
        for relative in (
            "distribution/packages/blossom-core/PKGBUILD",
            "distribution/packages/blossom-shell/PKGBUILD",
            "distribution/packages/blossom-model-runtime/PKGBUILD",
            "distribution/packages/blossom-qualification/PKGBUILD",
        ):
            text = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn("arch=('x86_64' 'aarch64')", text)

    def test_arm64_package_set_contains_real_desktop_dependencies(self):
        packages = set((ROOT / "distribution/arm64-dev/packages.gnome.aarch64").read_text().splitlines()) | set(
            (ROOT / "distribution/arm64-dev/packages.aarch64")
            .read_text(encoding="utf-8")
            .splitlines()
        )
        for required in (
            "gnome-shell",
            "gnome-session",
            "qt6-wayland",
            "networkmanager",
            "curl",
            "iputils",
            "linux-aarch64",
            "qemu-guest-agent",
            "spice-vdagent",
            "xdg-desktop-portal-gnome",
        ):
            self.assertIn(required, packages)
        self.assertNotIn("intel-ucode", packages)
        self.assertNotIn("vulkan-intel", packages)

    def test_fresh_greeter_only_discovers_the_reviewed_session_in_each_image(self):
        # The ARM64 builder applies physical-rootfs first and the labwc delta
        # second. The canonical entry also remains available at the XDG path.
        common = ROOT / "distribution/physical-rootfs"
        arm = ROOT / "distribution/arm64-dev/labwc-rootfs"
        config = (common / "etc/systemd/system/greetd.service.d/50-blossom-sessions.conf").read_text()
        mounts = [line.split("=", 1)[1].split(":") for line in config.splitlines()
                  if line.startswith("BindReadOnlyPaths=")]
        self.assertEqual(mounts, [
            ["/usr/share/blossom-os/greeter-sessions/wayland", "/usr/share/wayland-sessions"],
            ["/usr/share/blossom-os/greeter-sessions/x11", "/usr/share/xsessions"],
        ])
        x11_dir = common / mounts[1][0].lstrip("/")
        self.assertTrue(x11_dir.is_dir())
        self.assertFalse(list(x11_dir.glob("*.desktop")))
        # The physical gate selectively extracts this archive. Include the link
        # target and both bind sources or the verifier cannot reproduce login.
        verifier = (ROOT / "scripts/distribution/verify_physical_candidate_image.sh").read_text()
        for resource in ("etc/systemd/system/greetd.service.d/50-blossom-sessions.conf",
                         "usr/share/wayland-sessions/blossom.desktop",
                         "usr/share/blossom-os/greeter-sessions/wayland/blossom.desktop",
                         "usr/share/blossom-os/greeter-sessions/x11/.keep"):
            self.assertIn("./" + resource, verifier)
        for root, expected_exec in (
            (common, "/usr/bin/start-hyprland"),
            (arm, "/usr/bin/labwc -C /usr/share/blossom-os/labwc"),
        ):
            with self.subTest(root=root):
                choices = list((root / mounts[0][0].lstrip("/")).glob("*.desktop"))
                self.assertEqual([entry.name for entry in choices], ["blossom.desktop"])
                canonical = root / "usr/share/wayland-sessions/blossom.desktop"
                self.assertEqual(canonical.resolve(strict=True), choices[0].resolve(strict=True))
                entry = configparser.ConfigParser(interpolation=None)
                entry.read(choices[0])
                self.assertEqual(entry["Desktop Entry"]["Name"], "Blossom OS")
                self.assertEqual(entry["Desktop Entry"]["Exec"], expected_exec)

    def test_labwc_is_opt_in_and_requires_the_no_bypass_image_mode(self):
        wrapper = ROOT / "scripts/distribution/build_arm64_development_image_macos.sh"
        guest = (ROOT / "scripts/distribution/build_arm64_development_image.sh").read_text()
        for compositor, mode in (("labwc", "pipeline-qualification"), ("other", "trusted-approval")):
            with self.subTest(compositor=compositor, mode=mode):
                result = subprocess.run(
                    ["bash", str(wrapper)],
                    env={**os.environ, "BLOSSOM_ARM64_COMPOSITOR": compositor, "BLOSSOM_ARM64_IMAGE_MODE": mode},
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn("labwc requires trusted-approval", result.stderr)
        for script in (wrapper.read_text(), guest):
            self.assertIn("BLOSSOM_ARM64_COMPOSITOR:-hyprland", script)
            self.assertIn("labwc:trusted-approval)", script)
        self.assertIn('--env BLOSSOM_ARM64_COMPOSITOR="$compositor"', wrapper.read_text())
        self.assertIn('printf \'%s\\n\' "$compositor" >"$work/root/usr/share/blossom-os/image-compositor"', guest)
        self.assertIn('! chroot "$work/root" pacman -Q blossom-qualification', guest)
        self.assertIn('[[ ! -e $qualification_rule ]]', guest)

    def test_labwc_session_uses_packaged_configuration_and_wlr_portal(self):
        profile = ROOT / "distribution/arm64-dev"
        rootfs = profile / "labwc-rootfs"
        packages = (profile / "packages.labwc.aarch64").read_text().splitlines()
        self.assertEqual(len(packages), len(set(packages)))
        self.assertTrue({"cage", "labwc", "swayidle", "wayland-utils", "wlr-randr", "xdg-desktop-portal-wlr"} <= set(packages))
        self.assertNotIn("labwc", (profile / "packages.aarch64").read_text().splitlines())

        def config(path):
            parser = configparser.ConfigParser(interpolation=None)
            parser.optionxform = str
            with path.open() as stream:
                parser.read_file(stream)
            return parser

        greetd = config(rootfs / "etc/greetd/config.toml")
        desktop = config(rootfs / "usr/share/wayland-sessions/blossom.desktop")["Desktop Entry"]
        session = ["/usr/bin/labwc", "-C", "/usr/share/blossom-os/labwc"]
        self.assertEqual(greetd["initial_session"]["user"], '"blossom"')
        self.assertEqual(shlex.split(greetd["initial_session"]["command"].strip('"')), session)
        self.assertEqual(shlex.split(desktop["Exec"]), session)
        self.assertEqual(greetd["default_session"]["user"], '"greeter"')
        self.assertEqual(shlex.split(greetd["default_session"]["command"].strip('"')),
                         ["/usr/bin/cage", "--", "/usr/bin/regreet"])
        portals = config(rootfs / "etc/xdg/xdg-desktop-portal/labwc-portals.conf")["preferred"]
        self.assertEqual(portals["default"], "gtk")
        self.assertEqual(portals["org.freedesktop.impl.portal.ScreenCast"], "wlr")
        self.assertEqual(portals["org.freedesktop.impl.portal.Screenshot"], "wlr")
        builder = (ROOT / "scripts/distribution/build_arm64_development_image.sh").read_text()
        self.assertIn('ln -sf /dev/null "$work/root/etc/systemd/user/xdg-desktop-portal-hyprland.service"', builder)
        self.assertIn('cp -a "$repo/distribution/arm64-dev/labwc-rootfs/." "$work/root/"', builder)

    def test_macos_builder_is_native_and_local(self):
        text = (
            ROOT / "scripts/distribution/build_arm64_development_image_macos.sh"
        ).read_text(encoding="utf-8")
        for required in (
            "--arch aarch64",
            "--vm-type vz",
            "--platform linux/arm64",
            "--disk 30",
            "ArchLinuxARM-aarch64-latest.tar.gz",
            "qemu-img check",
            "BLOSSOM_LLAMA_RUNTIME_ARCHIVE",
            "BLOSSOM_LLAMA_MODEL",
            "BLOSSOM_LLAMA_MODEL_LICENSE",
            "BLOSSOM_ARM64_MIN_FREE_GIB",
            "trap cleanup_build EXIT",
            "trap 'exit 130' INT",
            "trap 'exit 143' TERM",
            'rm -f "$raw" "$qcow" "$output/image/SHA256SUMS"',
            'rm -rf "$image_work"',
            "available_kib",
            "build_complete=true",
            "psmisc",
        ):
            self.assertIn(required, text)
        self.assertNotIn("github", text.lower())

    def test_build_refuses_to_replace_or_clean_an_existing_candidate(self):
        # Exercise the real preflight with local stand-ins for the Mac-only toolchain.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "checkout"
            scripts = repo / "scripts/distribution"
            scripts.mkdir(parents=True)
            wrapper = scripts / "build_arm64_development_image_macos.sh"
            wrapper.write_bytes((ROOT / "scripts/distribution" / wrapper.name).read_bytes())
            tools = root / "tools"
            tools.mkdir()
            for name in ("colima", "docker", "curl", "git", "qemu-img", "shasum", "uname"):
                stub = tools / name
                body = "exit 99"
                if name == "uname":
                    body = 'case "$1" in -s) echo Darwin;; -m) echo arm64;; esac'
                elif name == "git":
                    body = "exit 0"
                stub.write_text("#!/bin/sh\n" + body + "\n")
                stub.chmod(0o755)
            output = repo / "gate"
            for previous in ("image/blossom-os-arm64-development.qcow2", "image/SHA256SUMS",
                             "work/arm64-image/saved-assembly.log"):
                with self.subTest(previous=previous):
                    existing = output / previous
                    existing.parent.mkdir(parents=True, exist_ok=True)
                    existing.write_bytes(b"previous qualification data")
                    env = {**os.environ, "PATH": str(tools) + os.pathsep + os.environ["PATH"]}
                    result = subprocess.run(["bash", str(wrapper), str(output)], env=env,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("preserving existing build output", result.stderr)
                    self.assertEqual(existing.read_bytes(), b"previous qualification data")
                    self.assertFalse((output / ".blossom-build-in-progress").exists())
                    existing.unlink()
            linked = repo / "linked-gate"
            linked.mkdir()
            (linked / "image").symlink_to(root, target_is_directory=True)
            result = subprocess.run(["bash", str(wrapper), str(linked)], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("refusing linked build output", result.stderr)
            self.assertFalse((linked / ".blossom-build-in-progress").exists())

    def test_arm64_rootfs_discards_upstream_logins_before_provisioning_the_owner(self):
        script = (ROOT / "scripts/distribution/build_arm64_development_image.sh").read_text()
        configured = script[:script.index("useradd --uid 1000 --gid blossom")]
        self.assertIn("usermod --password '!' root", configured)
        self.assertIn('passwd -S root', configured)
        self.assertIn('getent passwd alarm', configured)
        self.assertIn("for unit in sshd.service sshd.socket sshd@.service", configured)
        self.assertIn('systemctl --root="$work/root" disable "$unit"', configured)

    def test_guest_image_uses_uefi_and_virtio(self):
        text = (
            ROOT / "scripts/distribution/build_arm64_development_image.sh"
        ).read_text(encoding="utf-8")
        for required in (
            "systemd-bootaa64.efi",
            "BOOTAA64.EFI",
            "virtio_pci",
            "virtio_blk",
            "virtio_gpu",
            "NetworkManager.service",
            "10-blossom-dns.conf",
            "rc-manager=file",
            'ln -sf /dev/null "$work/root/etc/systemd/system/systemd-resolved.service"',
            'ln -sf /dev/null "$work/root/etc/systemd/system/systemd-resolved-varlink.socket"',
            'ln -sf /dev/null "$work/root/etc/systemd/system/systemd-resolved-monitor.socket"',
            "qemu-guest-agent.service",
            "blossom-arm64-qualification.service",
            "graphical.target.wants/blossom-arm64-qualification.service",
            "virtio_console",
            'gpgconf --kill all',
            'fuser -km -M "$work/root"',
            'umount "$work/root/opt/blossom-inputs"',
            'umount -R "$work/root/dev"',
            'e2fsck -f -p "$root_loop"',
            "fsck_status <= 1",
            "blossom-model-runtime-",
            "blossom-qualification-",
            "--verify-installed-root /",
            "blossom-model-llama-cpp.service",
            "blossom-model-gateway.service",
            "image-source-commit",
            "blossom-model-runtime-b[0-9]*-aarch64.pkg.tar.*",
            'userdel blossom 2>/dev/null || true',
            "groupadd --force blossom",
            "useradd --uid 1000 --gid blossom",
        ):
            self.assertIn(required, text)
        self.assertNotIn('umount -R "$work/root" || umount -R -l "$work/root"', text)
        self.assertNotIn("blossom-model-runtime-[0-9]*-aarch64", text)

    def test_launcher_uses_hvf_without_intel_emulation(self):
        text = (
            ROOT / "scripts/distribution/run_arm64_development_vm_macos.sh"
        ).read_text(encoding="utf-8")
        for required in (
            "qemu-system-aarch64",
            "accel=hvf",
            "-cpu host",
            "virtio-gpu-pci",
            "virtio-keyboard-pci",
            "virtio-tablet-pci",
            "BLOSSOM_ARM64_VM_RESOLUTION",
            "1280x800",
            "xres=$xres,yres=$yres",
            "edid=on",
            "zoom-to-fit=off",
            "virtio-serial-pci",
            "org.qemu.guest_agent.0",
        ):
            self.assertIn(required, text)
        self.assertNotIn("qemu-system-x86_64", text)

    def test_runtime_qualification_is_headless_and_machine_readable(self):
        launcher = (
            ROOT / "scripts/distribution/qualify_arm64_development_vm_macos.sh"
        ).read_text(encoding="utf-8")
        probe = (
            ROOT / "distribution/physical-rootfs/usr/local/bin/blossom-arm64-qualification-probe"
        ).read_text(encoding="utf-8")
        service = (
            ROOT / "distribution/physical-rootfs/usr/lib/systemd/system/blossom-arm64-qualification.service"
        ).read_text(encoding="utf-8")
        for required in (
            "virtserialport",
            "org.blossomos.qualification",
            "org.qemu.guest_agent.0",
            "-display none",
            "BLOSSOM_ARM64_QUALIFICATION_READY",
            "480",
            "BLOSSOM_ARM64_AGENT_GATE_READY",
        ):
            self.assertIn(required, launcher)
        for required in (
            "curl --fail",
            "getent ahosts archlinux.org",
            "Launch1 s installer",
            "blossom-installer.service",
            "Launch1 s browser",
            "/home/blossom/.config/mozilla/firefox/profiles.ini",
            "BLOSSOM_ARM64_QUALIFICATION_READY",
            "hyprctl monitors -j",
            "display=$display",
            "qualify-agent-pipeline",
            "--qualification-provider /run/blossom-no-fixture-receipt.json",
            "for attempt in {1..20}",
            'len(entries) == 200',
        ):
            self.assertIn(required, probe)
        self.assertIn(
            "ConditionPathExists=/dev/virtio-ports/org.blossomos.qualification",
            service,
        )


if __name__ == "__main__":
    unittest.main()

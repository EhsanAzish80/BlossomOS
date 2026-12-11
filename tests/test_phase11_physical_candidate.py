import os
import tempfile
import subprocess
import unittest
from pathlib import Path


class PhysicalCandidateTests(unittest.TestCase):
    def test_desktop_runtime_packages_and_launcher_are_present(self):
        repository=Path(__file__).resolve().parents[1]
        builder=(repository/"scripts/distribution/build_physical_candidate.sh").read_text()
        packages=set((repository/"distribution/archiso/packages.x86_64").read_text().splitlines())
        required={"gnome-shell","gnome-session","gnome-settings-daemon","gdm","nautilus","mesa","polkit"}
        self.assertTrue(required <= packages)
        self.assertIn("blossom-gnome-integration",builder)
        self.assertIn("blossom-gnome-desktop-defaults",builder)
        self.assertIn("AutomaticLoginEnable=False",(repository/"distribution/physical-rootfs/etc/gdm/custom.conf").read_text())
        self.assertNotIn('useradd --root "$rootfs"',builder)
        self.assertNotIn("getty-autologin.conf",builder)
        core_package = (repository / "distribution/packages/blossom-core/PKGBUILD").read_text()
        broker_header = (repository / "system/shell/client-plugin/blossombroker.h").read_text()
        broker_source = (repository / "system/shell/client-plugin/blossombroker.cpp").read_text()
        desktop_launcher = (repository / "system/desktop-launcher/main.cpp").read_text()
        desktop_unit = (repository / "system/desktop-launcher/blossom-desktop-launcher.service").read_text()
        installer_rule = (repository / "distribution/archiso/airootfs/etc/polkit-1/rules.d/49-blossom-live-installer.rules").read_text()
        self.assertIn("--package blossom-shell-service", core_package)
        self.assertIn("--features production-dbus-service", core_package)
        self.assertNotIn("qualify_agent_pipeline.py", core_package)
        self.assertIn("blossom-shell-broker@.service", core_package)
        self.assertIn("user@1000.service.wants/blossom-shell-broker@1000.service", core_package)
        self.assertNotIn("org.blossomos.Shell1.service", core_package)
        self.assertIn("liveEnvironment", broker_header)
        self.assertIn('/usr/lib/blossom-os/blossom-installer', desktop_launcher)
        for method in ("openFiles", "openBrowser", "openEditor", "openNetworkSettings", "openAudioSettings"):
            self.assertIn(method, broker_header)
        for method in ("restartSystem", "powerOff"):
            self.assertIn(method, broker_header)
        for method in ("openBluetoothSettings", "toggleAudioMute", "lowerVolume", "raiseVolume", "toggleDoNotDisturb", "logOut"):
            self.assertIn(method, broker_header)
        self.assertNotIn("QProcess", broker_source)
        self.assertIn('QStringLiteral("Launch1")', broker_source)
        self.assertIn('/usr/bin/systemctl', desktop_launcher)
        self.assertIn('/usr/bin/systemd-run', desktop_launcher)
        self.assertIn('QStringLiteral("--user")', desktop_launcher)
        self.assertIn('QStringLiteral("--collect")', desktop_launcher)
        self.assertIn("NoNewPrivileges=yes", desktop_unit)
        self.assertIn("ProtectHome=read-only", desktop_unit)
        self.assertIn("RestrictAddressFamilies=AF_UNIX", desktop_unit)
        self.assertIn('subject.user == "blossom"', installer_rule)
        self.assertIn('action.lookup("program") == "/usr/local/libexec/blossom-graphical-install-backend"', installer_rule)

    def test_x86_candidate_builders_preserve_prior_artifacts_before_startup(self):
        source = Path(__file__).resolve().parents[1] / "scripts/distribution"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "source/scripts/distribution"
            scripts.mkdir(parents=True)
            tools = root / "tools"
            tools.mkdir()
            for name in ("colima", "docker", "shasum", "uname"):
                stub = tools / name
                answer = ('case "$1" in -s) echo Darwin;; -m) echo arm64;; esac'
                          if name == "uname" else "exit 90")
                stub.write_text("#!/bin/sh\n" + answer + "\n")
                stub.chmod(0o755)
            env = {**os.environ, "PATH": str(tools) + os.pathsep + os.environ["PATH"],
                   "BLOSSOM_CANDIDATE_MODE": "vm-qualification",
                   "BLOSSOM_LLAMA_CPP_RUNTIME_ROOT": str(root)}
            for name in ("build_physical_candidate.sh", "build_physical_candidate_macos.sh"):
                with self.subTest(builder=name):
                    wrapper = scripts / name
                    wrapper.write_bytes((source / name).read_bytes())
                    output = root / "source" / ("gate-" + name)
                    iso = output / "iso/previous.iso"
                    iso.parent.mkdir(parents=True)
                    iso.write_bytes(b"original candidate")
                    result = subprocess.run(["bash", str(wrapper), str(output)], env=env,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("preserving existing candidate", result.stderr)
                    self.assertEqual(iso.read_bytes(), b"original candidate")
                    self.assertFalse((output / "diagnostics").exists())

    def test_macos_builder_uses_an_isolated_x86_64_vm(self):
        repository = Path(__file__).resolve().parents[1]
        builder = (repository / "scripts/distribution/build_physical_candidate_macos.sh").read_text()
        self.assertIn("colima start", builder)
        self.assertIn("--arch x86_64", builder)
        self.assertIn("--platform linux/amd64", builder)
        self.assertIn("--dns 1.1.1.1", builder)
        self.assertIn('--env "BLOSSOM_CANDIDATE_MODE=$mode"', builder)
        self.assertIn("physical|vm-qualification", builder)
        self.assertIn("archlinux@sha256:", builder)
        self.assertIn("shasum -a 256 -c SHA256SUMS", builder)
        self.assertIn("--detach", builder)
        self.assertIn('logs --follow "$container"', builder)
        self.assertIn('wait "$container"', builder)
        self.assertIn("failed_or_interrupted", builder)
        self.assertIn("preserving diagnostics and Docker state", builder)

if __name__ == "__main__":
    unittest.main()

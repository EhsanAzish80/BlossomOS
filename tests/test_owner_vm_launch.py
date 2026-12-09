import importlib.util
import unittest
from pathlib import Path


source = Path(__file__).resolve().parents[1] / "distribution/arm64-dev/owner-preview/qemu_desktop.py"
spec = importlib.util.spec_from_file_location("qemu_desktop", source)
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class OwnerVmLaunchTests(unittest.TestCase):
    def test_network_requires_a_distinct_choice_and_changes_only_the_nic(self):
        offline = launcher.desktop_command([])
        self.assertEqual(offline.count("-nic"), 1)
        index = offline.index("-nic") + 1
        self.assertEqual(offline[index], "none")
        online = launcher.desktop_command(["--network"])
        self.assertEqual(online[index], "user,model=virtio-net-pci")
        self.assertEqual(online[:index] + online[index+1:], offline[:index] + offline[index+1:])
        for flag in ("-netdev", "-fsdev", "-virtfs", "-chardev", "-qmp"):
            self.assertNotIn(flag, offline)
        for flag in ("-serial", "-monitor"):
            self.assertEqual(offline[offline.index(flag) + 1], "none")

    def test_emulated_audio_matches_the_pinned_arm_kernel_and_is_output_only(self):
        command = launcher.desktop_command([])
        devices = [command[i+1] for i, arg in enumerate(command) if arg == "-device"]
        self.assertIn("ich9-intel-hda", devices)
        self.assertIn("hda-output,audiodev=audio0", devices)
        self.assertFalse(any(dev.startswith(("virtio-sound", "hda-duplex", "hda-micro")) for dev in devices))

    def test_unknown_or_repeated_arguments_do_not_launch(self):
        for options in (["--network", "--network"], ["-drive"], ["--bridged"]):
            with self.subTest(options=options), self.assertRaises(ValueError):
                launcher.desktop_command(options)

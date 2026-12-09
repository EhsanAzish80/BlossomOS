import hashlib
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from scripts.distribution.arm64_overlay import prepare


@unittest.skipUnless(shutil.which("qemu-img") and shutil.which("qemu-io"), "local QEMU disk tools required")
class SavedGuestDiskTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name) / "known good.qcow2"
        self.other = Path(directory.name) / "another.qcow2"
        self.disk = Path(directory.name) / "session" / "system.qcow2"
        for base in (self.base, self.other):
            subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", str(base), "2M"], check=True)

    def test_saved_bytes_survive_relaunch_and_newer_or_different_base_is_refused(self):
        prepare(self.base, self.disk)
        subprocess.run(["qemu-io", "-f", "qcow2", "-c", "write -P 0x42 0 4096", str(self.disk)],
                       check=True, stdout=subprocess.DEVNULL)
        expected = hashlib.sha256(self.disk.read_bytes()).digest()
        prepare(self.base, self.disk)
        with self.assertRaisesRegex(ValueError, "different base"):
            prepare(self.other, self.disk)
        future = self.disk.stat().st_mtime_ns + 10_000_000_000
        os.utime(self.base, ns=(future, future))
        with self.assertRaisesRegex(ValueError, "newer"):
            prepare(self.base, self.disk)
        self.assertEqual(hashlib.sha256(self.disk.read_bytes()).digest(), expected)
        subprocess.run(["qemu-io", "-r", "-f", "qcow2", "-c", "read -P 0x42 0 4096", str(self.disk)],
                       check=True, stdout=subprocess.DEVNULL)

    def test_refuses_base_as_overlay_and_does_not_follow_or_replace_a_link(self):
        with self.assertRaisesRegex(ValueError, "separate regular"):
            prepare(self.base, self.base)
        self.disk.parent.mkdir()
        self.disk.symlink_to(self.other)
        with self.assertRaisesRegex(ValueError, "separate regular"):
            prepare(self.base, self.disk)
        self.assertTrue(self.disk.is_symlink())

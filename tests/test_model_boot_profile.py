import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
UNITS = ("blossom-model-netns.service", "blossom-model-llama-cpp.service",
         "blossom-model-gateway.service")


class ModelBootProfileTests(unittest.TestCase):
    def test_physical_and_qualification_startup(self):
        script = (ROOT / "scripts/distribution/build_physical_candidate.sh").read_text()
        start = script.index('if [[ $mode == vm-qualification ]]; then', script.index('cp -a "$model_root/."'))
        fragment = script[start:script.index("\nfi\n", start) + 4]
        for unit in UNITS:
            self.assertIn(unit, fragment)
            self.assertEqual(script.count(unit), 1)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            unit_dir = root / "usr/lib/systemd/system"
            unit_dir.mkdir(parents=True)
            for name in (*UNITS, "multi-user.target"):
                (unit_dir / name).write_text("[Unit]\nDescription=Boot profile fixture\n")
            for mode in ("physical", "vm-qualification"):
                with self.subTest(mode=mode):
                    if mode == "vm-qualification" and not shutil.which("systemctl"):
                        continue  # Real add-wants is exercised on the Linux guest.
                    subprocess.run(["bash", "-ec", 'mode=$1; rootfs=$2\n' + fragment,
                                    "profile", mode, str(root)], check=True, capture_output=True)
                    for name in UNITS:
                        link = root / "etc/systemd/system/multi-user.target.wants" / name
                        if mode == "physical":
                            self.assertFalse(link.is_symlink())
                        else:
                            self.assertTrue(link.is_symlink())
                            target = link.readlink()
                            resolved = root / target.relative_to("/") if target.is_absolute() else link.parent / target
                            self.assertTrue(resolved.samefile(unit_dir / name))

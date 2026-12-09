import gzip
import hashlib
import io
from pathlib import Path
import tempfile
import tarfile
import unittest

from scripts import verify_installed_packages as gate


class InstalledPackagesTest(unittest.TestCase):
    def setUp(self):
        self.stage = tempfile.TemporaryDirectory()
        self.addCleanup(self.stage.cleanup)
        self.root = Path(self.stage.name)
        self.archive = self.root / "candidate.pkg.tar"
        self.package = "blossom-core"
        self.version = "0.9.0-15"
        self.installed_version = self.version
        self.lines = []
        for i, path in enumerate(gate.CRITICAL[self.package]):
            leaf = self.root / path
            leaf.parent.mkdir(parents=True, exist_ok=True)
            content = f"package build {i}".encode()
            leaf.write_bytes(content)
            self.lines.append(f"./{path} size={len(content)} sha256digest={hashlib.sha256(content).hexdigest()}")
        self.pack(self.lines)

    def pack(self, lines):
        manifest = gzip.compress(("\n".join(lines) + "\n").encode())
        with tarfile.open(self.archive, "w") as archive:
            info = tarfile.TarInfo(".MTREE")
            info.size = len(manifest)
            archive.addfile(info, io.BytesIO(manifest))

    def query(self, args):
        self.assertIn("--", args)
        return self.package, self.version if args[0] == "-Qp" else self.installed_version

    def verify(self):
        return gate.verify(self.archive, self.root, query=self.query)

    def test_identical_artifact_and_installed_bytes(self):
        self.assertEqual(self.verify(), {"package":self.package, "version":self.version, "checked":2})

    def test_macos_metadata_outside_critical_files_is_rejected(self):
        for path in ("usr/share/blossom-os/shell/._shell.qml", "usr/share/.DS_Store", "__MACOSX/data"):
            with self.subTest(path=path):
                self.pack(self.lines + [f"./{path} type=file"])
                with self.assertRaisesRegex(gate.GateError, "macOS metadata"):
                    self.verify()

    def test_wrong_release_fails(self):
        self.installed_version = "0.9.0-14"
        with self.assertRaisesRegex(gate.GateError, "installed version"):
            self.verify()

    def test_same_release_wrong_bytes_and_symlink_fail(self):
        file = self.root / gate.CRITICAL[self.package][0]
        file.write_bytes(b"older build")
        with self.assertRaisesRegex(gate.GateError, "contents differ"):
            self.verify()
        file.unlink()
        file.symlink_to(self.root / gate.CRITICAL[self.package][1])
        with self.assertRaises(OSError):
            self.verify()

    def test_missing_or_duplicate_manifest_member_is_rejected(self):
        self.pack(self.lines[:1])
        with self.assertRaisesRegex(gate.GateError, "missing critical files"):
            self.verify()
        self.pack(self.lines + self.lines)
        with self.assertRaisesRegex(gate.GateError, "ambiguous"):
            self.verify()

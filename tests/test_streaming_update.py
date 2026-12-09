import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.distribution import streaming_update as update
from scripts.distribution.blossom_lifecycle import LifecycleError, canonical


class StreamingUpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="blossom-update-test-")
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.bundle = self.directory / "bundle"
        self.bundle.mkdir()
        self.dir_fd = os.open(self.bundle, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        self.addCleanup(os.close, self.dir_fd)
        self.root = b"root-" * (update.CHUNK_BYTES // 5 + 4)
        self.uki = b"MZ-test-uki"
        (self.bundle / "root.img").write_bytes(self.root)
        (self.bundle / "slot.efi").write_bytes(self.uki)
        self.private = self.directory / "release-test-key"
        self.signers = self.directory / "trusted-signers"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.private], check=True)
        public = self.private.with_suffix(".pub").read_text()
        self.signers.write_text("blossom-release " + public)
        self.state = dict(active="a", current_sequence=4, now=100)
        self.metadata = {
            "architecture": "x86_64", "channel": "evidence", "product": "blossom-os",
            "format": "dual-root-uki-v1", "minimum_schema": 1, "target_slot": "b",
            "sequence": 5, "expires": 300, "version": "1.0.2",
            "root": self.spec(self.root), "uki": self.spec(self.uki),
        }
        self.sign()

    @staticmethod
    def spec(data):
        return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def sign(self, raw=None):
        manifest = self.bundle / "update.json"
        sig = self.bundle / "update.json.sig"
        sig.unlink(missing_ok=True)
        manifest.write_bytes(canonical(self.metadata) if raw is None else raw)
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", self.private, "-n", "blossom-update", manifest],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def prepare(self):
        return update.prepare_update(self.dir_fd, self.signers, **self.state)

    def test_retained_sources_ignore_substituted_paths_and_read_back_exact_signed_streams(self):
        real_read = os.pread
        largest = 0
        def bounded_read(fd, size, offset):
            nonlocal largest
            largest = max(largest, size)
            return real_read(fd, size, offset)
        with patch.object(update.os, "pread", bounded_read), self.prepare() as prepared:
            for name in ("update.json", "update.json.sig", "root.img", "slot.efi"):
                (self.bundle / name).rename(self.bundle / (name + ".original"))
                (self.bundle / name).write_bytes(b"replacement")
            with tempfile.TemporaryFile() as root, tempfile.TemporaryFile() as uki:
                prepared.stage_to_scratch(root.fileno(), uki.fileno(), **self.state)
                self.assertEqual(self.root, root.read())
                self.assertEqual(self.uki, uki.read())
                with self.assertRaises(LifecycleError):
                    prepared.stage_to_scratch(root.fileno(), uki.fileno(), **self.state)
        self.assertEqual(largest, update.CHUNK_BYTES)

    def test_signature_rejects_untrusted_key_and_unsigned_metadata(self):
        self.signers.write_text(self.signers.read_text().replace("blossom-release", "wrong-principal"))
        with self.assertRaisesRegex(LifecycleError, "signature"):
            with self.prepare(): pass
        self.signers.write_text("blossom-release " + self.private.with_suffix(".pub").read_text())
        self.metadata["expires"] += 100
        (self.bundle / "update.json").write_bytes(canonical(self.metadata))
        with self.assertRaisesRegex(LifecycleError, "signature"):
            with self.prepare(): pass

    def test_signed_metadata_is_canonical_closed_and_rejects_wrong_slot_channel_and_types(self):
        good = canonical(self.metadata)
        for bad in (good + b" ", good.replace(b'"channel":', b'"channel":"evidence","channel":', 1),
                    canonical(dict(self.metadata, path="/dev/root")),
                    canonical(dict(self.metadata, channel="stable")),
                    canonical(dict(self.metadata, target_slot="a")),
                    canonical(dict(self.metadata, minimum_schema=True)),
                    canonical(dict(self.metadata, expires=100)),
                    canonical(dict(self.metadata, sequence=4)),
                    canonical(dict(self.metadata, uki={"bytes": True, "sha256": "0"*64})),
                    canonical(dict(self.metadata, root={"bytes": update.ROOT_MAX_BYTES+1, "sha256": "0"*64})),
                    canonical(dict(self.metadata, uki={"bytes": 1, "sha256": "A"*64,"extra": 1}))):
            with self.subTest(raw=bad):
                self.sign(bad)
                with self.assertRaises(LifecycleError):
                    with self.prepare(): pass

    def test_initial_verification_checks_both_sources_and_refuses_symlinks_and_fifos(self):
        uki = self.bundle / "slot.efi"
        uki.write_bytes(b"Z"*len(self.uki))
        with self.assertRaisesRegex(LifecycleError, "digest"):
            with self.prepare(): pass
        uki.unlink(); uki.symlink_to(self.bundle / "root.img")
        with self.assertRaises(LifecycleError):
            with self.prepare(): pass
        uki.unlink(); os.mkfifo(uki)
        with self.assertRaises(LifecycleError):
            with self.prepare(): pass

    def test_mutated_second_artifact_invalidates_the_pair(self):
        with self.prepare() as prepared, tempfile.TemporaryFile() as root, tempfile.TemporaryFile() as uki:
            (self.bundle / "slot.efi").write_bytes(b"X"*len(self.uki))
            with self.assertRaisesRegex(LifecycleError, "digest"):
                prepared.stage_to_scratch(root.fileno(), uki.fileno(), **self.state)
            self.assertEqual(os.fstat(root.fileno()).st_size, 0)
            self.assertEqual(os.fstat(uki.fileno()).st_size, 0)

    def test_short_writes_complete_and_corrupt_destination_readback_is_rejected(self):
        original = os.pwrite
        with self.prepare() as prepared, tempfile.TemporaryFile() as root, tempfile.TemporaryFile() as uki:
            with patch.object(update.os, "pwrite", side_effect=lambda fd, data, off: original(fd, data[:100000], off)):
                prepared.stage_to_scratch(root.fileno(), uki.fileno(), **self.state)
            self.assertEqual(root.read(), self.root)
        with self.prepare() as prepared, tempfile.TemporaryFile() as root, tempfile.TemporaryFile() as uki:
            def corrupt(fd, data, off):
                return original(fd, b"?"*len(data), off)
            with patch.object(update.os, "pwrite", corrupt), self.assertRaisesRegex(LifecycleError, "digest"):
                prepared.stage_to_scratch(root.fileno(), uki.fileno(), **self.state)
            self.assertEqual(root.read(), b"")
            self.assertEqual(uki.read(), b"")

    def test_staging_refuses_named_files_shared_descriptors_and_state_changes(self):
        with self.prepare() as prepared, tempfile.NamedTemporaryFile() as named, tempfile.TemporaryFile() as uki:
            with self.assertRaisesRegex(LifecycleError, "scratch"):
                prepared.stage_to_scratch(named.fileno(), uki.fileno(), **self.state)
            self.assertEqual(named.read(), b"")
        with self.prepare() as prepared, tempfile.TemporaryFile() as both:
            with self.assertRaisesRegex(LifecycleError, "distinct"):
                prepared.stage_to_scratch(both.fileno(), both.fileno(), **self.state)
        for state in (dict(self.state, now=300), dict(self.state, current_sequence=5),dict(self.state, active="b")):
            with self.prepare() as prepared, tempfile.TemporaryFile() as root, tempfile.TemporaryFile() as uki:
                with self.assertRaises(LifecycleError):
                    prepared.stage_to_scratch(root.fileno(), uki.fileno(), **state)
                self.assertEqual(root.read(), b"")
                self.assertEqual(uki.read(), b"")

    def test_context_exit_closes_source_descriptors_and_disables_pending_work(self):
        with self.prepare() as prepared:
            root_fd, uki_fd = prepared._root, prepared._uki
        for fd in (root_fd, uki_fd):
            with self.assertRaises(OSError): os.fstat(fd)
        with tempfile.TemporaryFile() as root, tempfile.TemporaryFile() as uki, self.assertRaises(LifecycleError):
            prepared.stage_to_scratch(root.fileno(), uki.fileno(), **self.state)

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import qualify_trusted_approval_pam as pam

class SessionIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.proc = Path(self.temp.name)
        self.props = dict(Active=True, Remote=False, State="active", Class="user", Type="wayland", Leader=41)
        self.add_process(41, 1, 0)
        self.add_process(42, 41, 1000)

    def add_process(self, pid, parent, uid, scope="c7"):
        entry = self.proc / str(pid)
        entry.mkdir(exist_ok=True)
        stat = f"{pid} (name with ) parens) S {parent} " + "0 " * 17 + "12345 0"
        (entry / "stat").write_text(stat)
        (entry / "status").write_text(f"Uid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
        (entry / "cgroup").write_text(f"0::/user.slice/user-1000.slice/session-{scope}.scope\n")

    def identity(self):
        return pam.session_process_identity(self.proc, 1000, "c7", 41)

    def test_compositor_name_is_irrelevant(self):
        self.assertEqual(pam.active_session([("c7", self.props)]), ("c7", 41))
        self.assertEqual(self.identity(), (42, 12345))

    def test_no_remote_inactive_or_ambiguous_session(self):
        for key, value in dict(Remote=True, Active=False, Class="greeter", Type="tty", State="closing", Leader=0).items():
            with self.subTest(key=key), self.assertRaises(pam.QualificationError):
                pam.active_session([("c7", {**self.props, key: value})])
        for sessions in ([], [("c7", self.props), ("c8", self.props)]):
            with self.assertRaises(pam.QualificationError):
                pam.active_session(sessions)

    def test_owner_scope_parent_and_uniqueness(self):
        for parent, uid, scope in ((1, 1000, "c7"), (41, 1001, "c7"), (41, 1000, "c8")):
            self.add_process(42, parent, uid, scope)
            with self.assertRaises(pam.QualificationError):
                self.identity()
        self.add_process(42, 41, 1000)
        self.add_process(43, 41, 1000)
        with self.assertRaises(pam.QualificationError):
            self.identity()

    def test_untrusted_leader_and_reused_pid(self):
        for uid, scope in ((1000, "c7"), (0, "c8")):
            self.add_process(41, 1, uid, scope)
            with self.assertRaises(pam.QualificationError):
                self.identity()
        self.add_process(41, 1, 0)
        read_identity = pam.proc_identity
        reads = 0

        def changed(entry):
            nonlocal reads
            if entry.name == "42":
                reads += 1
                return (41, reads)
            return read_identity(entry)

        with patch.object(pam, "proc_identity", changed), self.assertRaises(pam.QualificationError):
            self.identity()

import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import struct
from unittest.mock import MagicMock, patch

from scripts import probe_labwc_desktop as desktop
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


class DesktopProbeTests(unittest.TestCase):
    report = """Virtual-1 "QEMU display"
  Enabled: yes
  Modes:
    1280x800 px, 60.000000 Hz (preferred, current)
  Position: 0,0
  Scale: 1.000000
"""

    def test_output_uses_active_mode(self):
        self.assertEqual(desktop.current_output(self.report), ("Virtual-1", "1280x800@1"))
        for before, after in (("yes", "no"), ("current", "future"), ("1280x800", "800x600"), ("1.000000", "5.000000")):
            with self.subTest(before=before), self.assertRaises(ValueError):
                desktop.current_output(self.report.replace(before, after))

    def test_every_region_must_change_and_contain_detail(self):
        width, height = 512, 360
        def frame(omit=None):
            data = bytearray(width * height * 3)
            for y in range(height):
                for x in range(width):
                    region = ("top-bar" if y < 26 else
                              "dock" if y >= height - 43 else "background")
                    if region != omit:
                        offset = (width * y + x) * 3
                        data[offset] = 1 + (x * y) % 254
            return width, height, data
        background = (width, height, bytes(width * height * 3))
        desktop.check_regions(frame(), background)
        for region in ("top-bar", "dock", "background"):
            with self.subTest(region=region), self.assertRaisesRegex(ValueError, region):
                desktop.check_regions(frame(region), background)
        with self.assertRaisesRegex(ValueError, "geometry"):
            desktop.check_regions(frame(), (10, 20, b""))

    def test_failed_stopped_frame_still_restarts_shell(self):
        error = ValueError("invalid capture")
        with patch.object(desktop, "read_frame", side_effect=[object(), error]), \
                patch.object(desktop, "command") as command, patch.object(desktop.time, "sleep"):
            with self.assertRaisesRegex(ValueError, "invalid capture"):
                desktop.check_shell_rendering("Virtual-1")
            self.assertEqual(
                [call.args[2] for call in command.call_args_list],
                ["is-active", "stop", "start"],
            )

    def test_render_peer_needs_no_access_to_compositor_exe(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.getsockopt.return_value = struct.pack("3i", 469, 1000, 1000)
        stat = "469 (lab)wc) S 41 " + "0 " * 17 + "12345 0"
        # SO_PEERCRED is a Linux socket option; macOS also runs this suite.
        with patch.object(desktop.socket, "socket", return_value=client), \
                patch.object(desktop.socket, "SO_PEERCRED", 17, create=True), \
                patch.object(Path, "read_text", return_value=stat) as stats, \
                patch.object(desktop.os, "readlink", side_effect=PermissionError) as readlink:
            with desktop.display_peer(Path("/run/user/1000"), "wayland-0", 1000) as identity:
                self.assertEqual(identity, (469, 1000, 12345))
                client.__exit__.assert_not_called()
        self.assertEqual(stats.call_count, 2)
        readlink.assert_not_called()
        client.connect.assert_called_once_with("/run/user/1000/wayland-0")

    def test_privileged_verifier_requires_matching_socket_session_and_executable(self):
        record = {"display": "wayland-0", "peer": [469, 1000, 12345], "mode": "1280x800@1"}
        session = MagicMock(return_value=("c3", 41))
        process = MagicMock(return_value=(469, 12345))
        peer = MagicMock()
        peer.return_value.__enter__.return_value = (469, 1000, 12345)
        with patch.object(desktop.os, "geteuid", return_value=0), \
                patch.object(desktop, "display_peer", peer), \
                patch.object(desktop.os, "readlink", return_value="/usr/bin/labwc") as link, \
                patch.object(Path, "samefile", return_value=True) as samefile, \
                redirect_stdout(StringIO()) as out:
            desktop.verify_render(record, session, process)
            self.assertIn("BLOSSOM_ARM64_DESKTOP_READY", out.getvalue())
            process.assert_called_once_with(Path("/proc"), 1000, "c3", 41)
            for changed in ([470, 1000, 12345], [469, 1001, 12345], [469, 1000, 12346]):
                with self.subTest(peer=changed), self.assertRaisesRegex(ValueError, "independently"):
                    desktop.verify_render({**record, "peer": changed}, session, process)
            process.return_value = (469, 12346)
            with self.assertRaisesRegex(ValueError, "graphical session"):
                desktop.verify_render(record, session, process)
            process.return_value = (469, 12345)
            samefile.return_value = False
            with self.assertRaisesRegex(ValueError, "installed labwc"):
                desktop.verify_render(record, session, process)
            link.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                desktop.verify_render(record, session, process)

    def test_graphical_socket_cannot_change_or_escape_runtime_directory(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.getsockopt.return_value = struct.pack("3i", 469, 1000, 1000)
        def stat(start):
            return "469 (labwc) S 41 " + "0 " * 17 + str(start)
        with patch.object(desktop.socket, "socket", return_value=client), \
                patch.object(desktop.socket, "SO_PEERCRED", 17, create=True), \
                patch.object(Path, "read_text", side_effect=[stat(100), stat(101)]):
            with self.assertRaisesRegex(ValueError, "changed"):
                with desktop.display_peer(Path("/run/user/1000"), "wayland-0", 1000):
                    pass
            with self.assertRaisesRegex(ValueError, "invalid"):
                with desktop.display_peer(Path("/run/user/1000"), "../wayland-0", 1000):
                    pass

    def test_trusted_policy_probe_reports_policy_before_desktop(self):
        root = Path(__file__).resolve().parents[1]
        package = root / "distribution/packages/blossom-trusted-approval-qualification"
        text = (package / "blossom-trusted-approval-qualification-probe").read_text()
        self.assertLess(text.index("BLOSSOM_ARM64_POLICY_CASES"), text.index("probe-labwc-desktop"))
        self.assertLess(text.index("probe-labwc-desktop"), text.index("BLOSSOM_ARM64_TRUSTED_APPROVAL_READY"))
        self.assertIn("|| fail labwc-desktop", text)
        self.assertIn("*) fail unknown-compositor", text)
        self.assertIn("probe_labwc_desktop.py", (package / "PKGBUILD").read_text())
        host = (root / "scripts/distribution/qualify_arm64_trusted_approval_macos.sh").read_text()
        self.assertIn('if [[ $expected_compositor == labwc ]]', host)
        self.assertIn('BLOSSOM_ARM64_DESKTOP_READY compositor=labwc', host)
        self.assertIn('required labwc desktop result missing', host)

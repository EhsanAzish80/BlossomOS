import py_compile
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class TrustedApprovalQualificationTests(unittest.TestCase):
    def test_probe_is_valid_python_and_checks_public_audit(self):
        probe = ROOT / "scripts/probe_trusted_approval.py"
        with tempfile.TemporaryDirectory() as directory:
            py_compile.compile(probe, cfile=str(Path(directory) / "probe.pyc"), doraise=True)
        source = probe.read_text(encoding="utf-8")
        for required in (
            '"StartAgentTurn1"',
            '"SubmitDecision1"',
            '"ReadActivity1"',
            '"authentication_rejected"',
            'record.get("kind") == "effect"',
            'record.get("kind") == "execution"',
            'record.get("category") == "started"',
            '"authentication_challenge_expired"',
            '"authentication_challenge_unavailable"',
            '"challenge_observed": True',
            '"AccessDenied"',
        ):
            self.assertIn(required, source)





    def test_images_require_explicit_credentialed_overlay_login(self):
        arm_builder = (
            ROOT / "scripts/distribution/build_arm64_development_image.sh"
        ).read_text(encoding="utf-8")
        physical_builder = (
            ROOT / "scripts/distribution/build_physical_candidate.sh"
        ).read_text(encoding="utf-8")
        physical_gdm = (
            ROOT / "distribution/physical-rootfs/etc/gdm/custom.conf"
        ).read_text(encoding="utf-8")
        self.assertIn('cp -a --no-preserve=ownership "$repo/distribution/physical-rootfs/."', arm_builder)
        self.assertNotIn("[initial_session]", physical_builder)
        self.assertIn("AutomaticLoginEnable=False", physical_gdm)

    def test_test_only_package_is_not_referenced_by_physical_builds(self):
        package_name = "blossom-trusted-approval-qualification"
        for relative in (
            "scripts/distribution/build_physical_candidate.sh",
            "scripts/distribution/verify_physical_candidate_image.sh",
            "distribution/manifest.json",
            "distribution/archiso/packages.x86_64",
        ):
            self.assertNotIn(
                package_name,
                (ROOT / relative).read_text(encoding="utf-8"),
                relative,
            )


if __name__ == "__main__":
    unittest.main()

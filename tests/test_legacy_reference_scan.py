import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('legacy_scan', ROOT / 'scripts/ci/check_legacy_references.py')
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)


class LegacyReferenceScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.name = 'system/shell-service/src/trusted_approval.rs'
        self.source = self.root / self.name
        self.source.parent.mkdir(parents=True)
        (self.root / 'tests').mkdir()
        self.source.write_text('retired-ui fixture')
        self.write_rules()

    def write_rules(self, term='retired-ui'):
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        (self.root / 'tests/legacy_reference_allowlist.txt').write_text(
            'term:retired-ui | Retired fixture identifier is audited.\n'
            'term:another-ui | Another retired identifier is audited.\n'
            f'file:{self.name} | term:{term} | sha256={digest} | Protected test fixture, never a runtime dependency.\n')

    def test_reviewed_term_passes(self):
        terms, exceptions = scan.load_rules(self.root)
        scan.validate_matches(self.root, [self.name], terms, exceptions)

    def test_new_term_in_exception_file_fails_even_after_repinning(self):
        self.source.write_text('retired-ui fixture; another-ui runtime')
        self.write_rules()
        terms, exceptions = scan.load_rules(self.root)
        with self.assertRaisesRegex(ValueError, 'another-ui'):
            scan.validate_matches(self.root, [self.name], terms, exceptions)

    def test_unreviewed_content_change_fails(self):
        self.source.write_text('retired-ui changed fixture')
        with self.assertRaisesRegex(ValueError, 'content changed'):
            scan.load_rules(self.root)

    def test_whole_file_exception_is_rejected(self):
        rules = self.root / 'tests/legacy_reference_allowlist.txt'
        rules.write_text(rules.read_text().replace(' | term:retired-ui | sha256=', ' | sha256='))
        with self.assertRaisesRegex(ValueError, 'one specific term'):
            scan.load_rules(self.root)

    def test_additional_exception_path_is_rejected(self):
        rules = self.root / 'tests/legacy_reference_allowlist.txt'
        rules.write_text(rules.read_text().replace('file:' + self.name, 'file:unexpected.py'))
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            scan.load_rules(self.root)

    def test_stale_exception_fails(self):
        terms, exceptions = scan.load_rules(self.root)
        with self.assertRaisesRegex(ValueError, 'stale'):
            scan.validate_matches(self.root, [], terms, exceptions)

import hashlib
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('protection_health', ROOT/'system/security/protection_health.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ProtectionHealthTests(unittest.TestCase):
    def test_manifest_comparison(self):
        path = '/usr/share/dbus-1/system.d/example.conf'
        data = b'reviewed policy'
        manifest = {'version': 1, 'files': {path: hashlib.sha256(data).hexdigest()}}
        self.assertEqual(MODULE.compare_manifest(manifest, lambda _: data), [])
        self.assertEqual(MODULE.compare_manifest(manifest, lambda _: b'changed'), ['changed '+path])
        def missing(_):
            raise FileNotFoundError()
        self.assertEqual(MODULE.compare_manifest(manifest, missing), ['missing or unsafe '+path])
        with self.assertRaises(ValueError):
            MODULE.compare_manifest({'version': 1, 'files': {'/home/blossom/policy': '0'*64}})
        with self.assertRaises(ValueError):
            MODULE.compare_manifest({'version': 1, 'files': {path: 'invalid'}})
        with self.assertRaises(ValueError):
            MODULE.compare_manifest({'version': 1, 'files': {'/': '0'*64}})
        self.assertEqual(MODULE.public_failures(['password=private-text']),
                         ['security configuration ownership or integrity failed'])

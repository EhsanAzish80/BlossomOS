"""Keep login styling declarative, greeter-only and protected by package hashes."""
import configparser
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / 'system/gnome/login-style@blossomos.local'
DEFAULTS = ROOT / 'system/gnome/desktop-defaults'

class LoginStyle(unittest.TestCase):
    def test_no_extension_logic_or_extra_files(self):
        self.assertEqual({p.name for p in EXTENSION.iterdir()},
                         {'metadata.json', 'extension.js', 'stylesheet.css'})
        self.assertEqual((EXTENSION / 'extension.js').read_text(),
                         'export default class LoginStyle {\n    enable() {}\n    disable() {}\n}\n')
        metadata = json.loads((EXTENSION / 'metadata.json').read_text())
        self.assertEqual(metadata['session-modes'], ['gdm'])
        self.assertEqual(metadata['uuid'], EXTENSION.name)
        inventory = json.loads((ROOT / 'system/security/inventory.json').read_text())
        for path in [*EXTENSION.iterdir(), DEFAULTS / '10-blossom-login', DEFAULTS / 'gdm-profile']:
            self.assertIn(str(path.relative_to(ROOT)), inventory['hash_sources'].values())
        config = configparser.ConfigParser()
        config.read(DEFAULTS / '10-blossom-login')
        self.assertEqual(config['org/gnome/shell']['enabled-extensions'],
                         "['login-style@blossomos.local']")
        self.assertEqual(config['org/gnome/desktop/interface']['accent-color'], "'teal'")
        config.read(DEFAULTS / '95-blossom-gnome-desktop.gschema.override')
        self.assertEqual(config['org.gnome.desktop.interface']['accent-color'], "'teal'")
        self.assertEqual((DEFAULTS / 'gdm-profile').read_text().splitlines(),
                         ['user-db:user', 'system-db:gdm', 'file-db:/usr/share/gdm/greeter-dconf-defaults'])

    @unittest.skipUnless(sys.platform == 'linux', 'Package recipe uses GNU install')
    def test_installed_files_and_safe_modes(self):
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory)
            recipe = ROOT / 'distribution/packages/blossom-gnome-desktop-defaults/PKGBUILD'
            subprocess.run(['bash', '-eu', '-c',
                            'source "$1"; pkgdir="$2"; BLOSSOM_REPO_ROOT="$3"; package',
                            'login-package', str(recipe), str(stage), str(ROOT)], check=True)
            for path in ['etc/dconf/db/gdm.d/10-blossom-login', 'etc/dconf/profile/gdm',
                         *['usr/share/gnome-shell/extensions/login-style@blossomos.local/' + name
                           for name in ['metadata.json', 'extension.js', 'stylesheet.css']]]:
                installed = stage / path
                self.assertTrue(installed.is_file())
                self.assertEqual(installed.stat().st_mode & 0o777, 0o644)
                # The VM runs this as root; unprivileged CI cannot stage root ownership.
                if __import__('os').geteuid() == 0:
                    self.assertEqual((installed.stat().st_uid, installed.stat().st_gid), (0, 0))

if __name__ == '__main__':
    unittest.main()

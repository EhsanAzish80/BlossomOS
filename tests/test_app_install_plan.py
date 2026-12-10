import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'system/app-installer'))
from install_plan import Package, Plan, Refused, package_name, MAX_PACKAGES, MAX_DOWNLOAD

class InstallPlanTests(unittest.TestCase):
    def package(self, name='chromium', version='1-1', repo='extra', arch='aarch64'):
        return Package.parse(f'{name};{version};{arch};{repo}', 'aarch64')

    def plan(self, packages=None, **kw):
        return Plan.create('chromium', packages or [self.package()], kw.get('download', 10), kw.get('installed', 20), now=100)

    def test_exact_positive_intents(self):
        for value in ['chromium', 'install chromium', ' Install chromium ', 'gnome-calculator', 'libc++']:
            with self.subTest(value=value):
                self.assertEqual(package_name(value), value.strip().removeprefix('install ').removeprefix('Install '))

    def test_commands_paths_urls_and_multiple_packages_rejected(self):
        for value in ['', 'install', 'INSTALL', 'Install Chromium', '-Syu', '--help', '/tmp/a.pkg.tar.zst',
                      'https://example.org/a', 'chromium firefox', 'chromium;id', '$(id)', '`id`',
                      '../chromium', 'chromium\nfirefox', '\u202echromium', 'a'*65, 'a'*100]:
            with self.subTest(value=value), self.assertRaises(Refused): package_name(value)

    def test_unofficial_or_wrong_architecture_rejected(self):
        for repo, arch in [('aur','aarch64'),('local','aarch64'),('extra','x86_64'),('extra;other','aarch64')]:
            with self.subTest(repo=repo,arch=arch), self.assertRaises(Refused): self.package(repo=repo,arch=arch)

    def test_invalid_package_metadata(self):
        for value in ['chromium', 'chromium;;aarch64;extra', 'chromium;1\n2;aarch64;extra', 'x;'*200]:
            with self.subTest(value=value), self.assertRaises(Refused): Package.parse(value,'aarch64')

    def test_canonical_digest_independent_of_order(self):
        a=self.package();b=self.package('libfoo')
        self.assertEqual(self.plan([a,b]).digest,self.plan([b,a]).digest)

    def test_changed_effect_or_size_invalidates(self):
        original=self.plan()
        for other in [self.plan([self.package(version='2-1')]),self.plan([self.package(),self.package('libfoo')]), self.plan(download=11),self.plan(installed=21)]:
            with self.subTest(other=other), self.assertRaises(Refused): original.require_current(other,now=101)

    def test_expiry_and_clock_reversal(self):
        plan=self.plan()
        for now in [99,161,100000]:
            with self.subTest(now=now),self.assertRaises(Refused):plan.require_current(plan,now=now)
        plan.require_current(plan,now=160)

    def test_missing_target_duplicate_and_size_limits(self):
        for packages,download in [([self.package('other')],10),([self.package(),self.package()],10),([self.package()],MAX_DOWNLOAD+1),([self.package()],-1)]:
            with self.subTest(packages=packages),self.assertRaises(Refused):self.plan(packages,download=download)
        with self.assertRaises(Refused): Plan.create('chromium',[],0,0)
        with self.assertRaises(Refused): self.plan([self.package()]+[self.package(f'lib{i}') for i in range(MAX_PACKAGES)])

    def test_frontend_cannot_invoke_shell_or_elevate_itself(self):
        code=(ROOT/'system/app-installer/packagekit_backend.py').read_text()
        self.assertNotIn('subprocess',code.split('"""',2)[-1])
        self.assertIn('Pk.TransactionFlagEnum.ONLY_TRUSTED',code)
        self.assertIn('item.get_info() != Pk.InfoEnum.INSTALLING',code)
        self.assertIn('approved.require_current(self.prepare(approved.requested))',code)
        self.assertIn('self.verify(approved)',code)

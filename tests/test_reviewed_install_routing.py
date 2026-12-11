import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class ReviewedInstallRouting(unittest.TestCase):
 def test_handoff_cannot_execute_model_text(self):
  q=(R/'system/gnome/GnomeHost.qml').read_text()
  self.assertIn('BlossomBroker.installPackage',q)
  self.assertIn('BlossomBroker.reviewPackageInstall()',q)
  self.assertIn('Review installation',q)
  self.assertNotIn('executeChat',q)
  c=(R/'system/shell/client-plugin/blossombroker.cpp').read_text()
  self.assertIn('QStringLiteral("install_review")',c)
  self.assertIn('result.size() != 2',c)
  self.assertIn('QStringLiteral("ReviewPackageInstall1"), name',c)
 def test_launcher_has_one_fixed_installer_and_a_checked_package(self):
  c=(R/'system/desktop-launcher/main.cpp').read_text()
  self.assertIn('bool ReviewPackageInstall1(const QString &name)',c)
  self.assertIn('target.ownerId() != rootInThisNamespace',c)
  s=(R/'system/shell-service/src/session_bus.rs').read_text()
  self.assertIn('.with_installer_check(installer_asset_is_safe)',s)
  self.assertRegex(s,r'm\.uid\(\) == 0\s+&& m\.mode\(\) & 0o022 == 0')
  self.assertIn('target.isSymLink()',c)
  self.assertIn('WriteGroup',c)
  self.assertIn('WriteOther',c)
  self.assertIn('QStringLiteral("--property=ExitType=cgroup")',c)
 def test_existing_installer_forwards_new_requests_without_auto_commit(self):
  c=(R/'system/app-installer/main.py').read_text()
  self.assertIn('HANDLES_COMMAND_LINE',c)
  self.assertIn("self.connect('command-line', self.command_line)",c)
  self.assertIn('self.entry.set_text(requested)',c)
  self.assertIn('Installer(initial).run(sys.argv)',c)

import hashlib,re,subprocess,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class NativeDesktop(unittest.TestCase):
 def test_package_allowlist_has_no_legacy_desktop_or_global_theme(self):
  package=(R/'distribution/packages/blossom-shell/PKGBUILD').read_text()
  for old in ['quickshell','ttf-ibm-plex','hyprland','Petal','blossom-lock','blossom-desktop-shell','50-blossom-fonts']:
   self.assertNotIn(old,package)
  for required in ['gnome-shell','gnome-session','polkit','ApprovalPanel.qml','SecurityField.qml','SecurityHost.qml','blossom-desktop-launcher.service']:
   self.assertIn(required,package)
 def test_only_private_application_palette_is_installed(self):
  native=(R/'system/gnome/GnomeHost.qml').read_text()
  self.assertIn('import "Appearance" as AppStyle',native);self.assertNotIn('Petal',native)
  package=(R/'distribution/packages/blossom-gnome-integration/PKGBUILD').read_text()
  self.assertNotIn('Petal',package);self.assertIn('$native/Appearance/',package)
  style=(R/'system/gnome/Appearance/Theme.qml').read_text()
  self.assertNotIn('font.family',style);self.assertNotIn('IBM Plex',style)
  colors=dict(re.findall(r'property color (\w+): "(#[0-9a-fA-F]{6})"',style))
  def lum(v):
   c=[int(v[i:i+2],16)/255 for i in (1,3,5)]
   c=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c]
   return .2126*c[0]+.7152*c[1]+.0722*c[2]
  for a,b in [('text','base'),('textSecondary','base'),('text','surface'),('textSecondary','surface'),('text','raised'),('textSecondary','raised'),('blossomForeground','blossom'),('verified','surface')]:
   lo,hi=sorted([lum(colors[a]),lum(colors[b])]);self.assertGreaterEqual((hi+.05)/(lo+.05),4.5)
 def test_approval_remains_independent_and_untruncated(self):
  security='\n'.join((R/'system/shell/qml'/x).read_text() for x in ['SecurityHost.qml','ApprovalPanel.qml','SecurityField.qml'])
  self.assertNotIn('elide:',security);self.assertNotIn('AppStyle',security);self.assertNotIn('import "Petal"',security)
  for text in ['Original request','Full destination','Complete proposed content','Content byte length','Proposal source']:
   self.assertIn(text,security)
  self.assertIn('Blossom approval · drawn by the system broker',security)
 def test_native_guard_and_pam_policy_remain(self):
  guard=(R/'system/gnome/gnome-broker.conf').read_text()
  self.assertIn('ExecCondition=/usr/bin/test -f /run/blossom-gnome-approval/unlocked',guard)
  self.assertIn('BindsTo=blossom-gnome-approval-guard.service',guard)
  policy=(R/'system/shell/packaging/org.blossomos.shell.policy').read_text()
  self.assertIn('<allow_active>auth_self</allow_active>',policy)
  self.assertNotIn('auth_self_keep',policy)
 def test_launcher_defers_lock_and_settings_to_gnome(self):
  launcher=(R/'system/desktop-launcher/main.cpp').read_text()
  self.assertIn('QStringLiteral("/usr/bin/loginctl"), QStringLiteral("lock-session")',launcher)
  self.assertNotIn('QStringLiteral("blossom-lock.service")',launcher)
  self.assertIn('/usr/bin/gnome-control-center',launcher)

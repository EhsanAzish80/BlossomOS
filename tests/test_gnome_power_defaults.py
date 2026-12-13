"""GNOME config values and their existing installed-image protection boundary."""
import configparser
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
DEFAULTS=ROOT/'system/gnome/desktop-defaults'

def ini(path):
 c=configparser.ConfigParser();c.read(path);return c

class GnomePowerDefaults(unittest.TestCase):
 def test_idle_and_only_three_lock_keys(self):
  c=ini(DEFAULTS/'95-blossom-gnome-desktop.gschema.override')
  self.assertEqual(c['org.gnome.desktop.session']['idle-delay'],'uint32 300')
  self.assertEqual(dict(c['org.gnome.desktop.screensaver']),{'lock-enabled':'true','lock-delay':'uint32 0'})
  self.assertEqual(c['org.gnome.desktop.lockdown']['disable-lock-screen'],'false')
  locks={l for l in (DEFAULTS/'00-locks').read_text().splitlines() if l and not l.startswith('#')}
  self.assertEqual(locks,{'/org/gnome/desktop/screensaver/lock-enabled','/org/gnome/desktop/screensaver/lock-delay','/org/gnome/desktop/lockdown/disable-lock-screen'})
  c=ini(ROOT/'system/gnome/lock-policy/00-lock')
  self.assertEqual(c['org/gnome/desktop/screensaver']['lock-delay'],'uint32 0')
  self.assertEqual(c['org/gnome/desktop/lockdown']['disable-lock-screen'],'false')
 def test_power_and_root_owned_manifest_packaging(self):
  self.assertEqual(dict(ini(DEFAULTS/'60-blossom-lid.conf')['Login']),{'handlelidswitch':'suspend','handlelidswitchexternalpower':'suspend','handlelidswitchdocked':'ignore'})
  self.assertEqual(dict(ini(DEFAULTS/'60-blossom-critical-power.conf')['UPower']),{'criticalpoweraction':'HybridSleep'})
  inv=json.loads((ROOT/'system/security/inventory.json').read_text())
  recipes='\n'.join(p.read_text() for p in (ROOT/'distribution/packages').glob('*/PKGBUILD'))
  sources=[str(p.relative_to(ROOT)) for p in [DEFAULTS/'95-blossom-gnome-desktop.gschema.override',DEFAULTS/'00-locks',DEFAULTS/'60-blossom-lid.conf',DEFAULTS/'60-blossom-critical-power.conf',ROOT/'system/gnome/lock-policy/00-lock']]
  for source in sources:
   dest=next(k for k,v in inv['hash_sources'].items() if v==source)
   self.assertIn('$pkgdir'+dest,recipes)
  recipe=(ROOT/'distribution/packages/blossom-gnome-desktop-defaults/PKGBUILD').read_text()
  self.assertIn("'power-profiles-daemon'",recipe)
  self.assertIn('enable power-profiles-daemon.service',(ROOT/'scripts/distribution/build_gnome_arm64_image.sh').read_text())
  self.assertIn('enable power-profiles-daemon.service',(ROOT/'scripts/distribution/build_arm64_development_image.sh').read_text())
  self.assertIn('power-profiles-daemon',(ROOT/'distribution/arm64-dev/packages.gnome.aarch64').read_text().splitlines())

if __name__=='__main__':unittest.main()

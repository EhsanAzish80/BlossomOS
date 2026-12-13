"""The paired GNOME wallpaper is selectable and all catalogue paths are packaged."""
import configparser
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
DEFAULTS=ROOT/'system/gnome/desktop-defaults'
CATALOGUE=Path('usr/share/gnome-background-properties/blossom-backgrounds.xml')

class GnomeWallpapers(unittest.TestCase):
 def test_catalogue_and_default_pair(self):
  tree=ET.parse(DEFAULTS/'blossom-backgrounds.xml')
  self.assertEqual(tree.getroot().tag,'wallpapers')
  items=tree.findall('wallpaper')
  self.assertEqual(len(items),1)
  item=items[0]
  self.assertEqual(item.findtext('name'),'Blossom')
  self.assertEqual(item.attrib.get('deleted'),'false')
  config=configparser.ConfigParser()
  config.read(DEFAULTS/'95-blossom-gnome-desktop.gschema.override')
  for field,key,name in [('filename','picture-uri','blossom-light.jpg'),('filename-dark','picture-uri-dark','blossom-dark.jpg')]:
   path='/usr/share/backgrounds/blossom/'+name
   self.assertEqual(item.findtext(field),path)
   uri=urlsplit(config['org.gnome.desktop.background'][key].strip("'"))
   self.assertEqual((uri.scheme,uri.netloc,uri.path),('file','',path))
   asset=DEFAULTS/'backgrounds'/name
   self.assertLessEqual(asset.stat().st_size,2_000_000)
   self.assertEqual(asset.read_bytes()[:2],b'\xff\xd8')

 @unittest.skipUnless(sys.platform=='linux','The package recipe uses GNU install')
 def test_package_installs_catalogue_and_all_references(self):
  with tempfile.TemporaryDirectory() as directory:
   stage=Path(directory)
   recipe=ROOT/'distribution/packages/blossom-gnome-desktop-defaults/PKGBUILD'
   subprocess.run(['bash','-eu','-c','source "$1"; pkgdir="$2"; BLOSSOM_REPO_ROOT="$3"; package','wallpaper-package',str(recipe),str(stage),str(ROOT)],check=True)
   item=ET.parse(stage/CATALOGUE).find('wallpaper')
   self.assertIsNotNone(item)
   config=configparser.ConfigParser()
   config.read(stage/'usr/share/glib-2.0/schemas/95-blossom-gnome-desktop.gschema.override')
   for field,key in [('filename','picture-uri'),('filename-dark','picture-uri-dark')]:
    name=item.findtext(field)
    installed=stage/name.lstrip('/')
    self.assertTrue(installed.is_file(),name)
    self.assertEqual(installed.read_bytes(),(DEFAULTS/'backgrounds'/installed.name).read_bytes())
    self.assertEqual(urlsplit(config['org.gnome.desktop.background'][key].strip("'")).path,name)

if __name__=='__main__':unittest.main()

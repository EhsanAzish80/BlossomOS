import importlib.util,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('image_packages',ROOT/'scripts/ci/check_image_packages.py')
gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
class ImagePackages(unittest.TestCase):
 def test_all_current_manifests_pass(self):gate.main()
 def test_each_retired_package_is_rejected(self):
  for term in gate.retired_terms():
   with self.subTest(term=term),self.assertRaises(ValueError):
    gate.validate_packages(['gnome-shell',term],'fixture')
 def test_package_names_are_not_commands(self):
  for name in ['bad package','foo;id','../foo']:
   with self.assertRaises(ValueError):gate.validate_packages([name],'fixture')

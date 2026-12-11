"""Linux-only fake-client regressions; real PAM has a separate guest gate."""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace as Obj
import sys,time,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'system/app-installer'))
try:
 from packagekit_backend import Backend,BackendError,Pk,flags
 from install_plan import Refused
except (ImportError,ValueError): Backend=None

@unittest.skipIf(Backend is None,'PackageKit GI required; run in Linux VM')
class AdapterTests(unittest.TestCase):
 def setUp(self):
  self.backend=Backend();arch=self.backend.architecture;owner=self
  def item(name,action,version='1-1',repo='extra'):
   return Obj(get_name=lambda:name,get_info=lambda:action,get_id=lambda:f'{name};{version};{arch};{repo}')
  self.item=item;self.sim=[item('chromium',Pk.InfoEnum.INSTALLING),item('minizip',Pk.InfoEnum.INSTALLING)]
  self.installed=[item('chromium',Pk.InfoEnum.INSTALLED),item('minizip',Pk.InfoEnum.INSTALLED)]
  self.missing=False;self.error=None;self.commits=0
  class Client:
   def resolve(self,filters,names,*_):return Obj(get_error_code=lambda:None,get_package_array=lambda:owner.installed if filters else [item('chromium',Pk.InfoEnum.AVAILABLE)])
   def install_packages(self,options,ids,*_):
    owner.assertTrue(options & flags(Pk.TransactionFlagEnum.ONLY_TRUSTED))
    if not options & flags(Pk.TransactionFlagEnum.SIMULATE):owner.commits+=1
    return Obj(get_error_code=lambda:owner.error,get_package_array=lambda:owner.sim)
   def get_details(self,ids,*_):
    details=[Obj(get_package_id=lambda p=p:p,get_size=lambda:20,get_property=lambda _key:10) for p in ids]
    return Obj(get_error_code=lambda:None,get_details_array=lambda:details[:-1] if owner.missing else details)
  self.backend.client=Client()
 def test_signed_install_then_verify(self):
  self.backend.install(self.backend.prepare('chromium'));self.assertEqual(self.commits,1)
 def test_removals_and_upgrades_refused(self):
  for action in [Pk.InfoEnum.REMOVING,Pk.InfoEnum.UPDATING]:
   self.sim=[self.item('chromium',action)]
   with self.assertRaises(Refused):self.backend.prepare('chromium')
   self.assertEqual(self.commits,0)
 def test_unofficial_dependency_refused(self):
  self.sim.append(self.item('untrusted',Pk.InfoEnum.INSTALLING,repo='aur'))
  with self.assertRaises(Refused):self.backend.prepare('chromium')
  self.assertEqual(self.commits,0)
 def test_missing_size_refused(self):
  self.missing=True
  with self.assertRaises(Refused):self.backend.prepare('chromium')
  self.assertEqual(self.commits,0)
 def test_changed_plan_never_commits(self):
  plan=self.backend.prepare('chromium');self.sim.append(self.item('new-dependency',Pk.InfoEnum.INSTALLING))
  with self.assertRaises(Refused):self.backend.install(plan)
  self.assertEqual(self.commits,0)
 def test_expired_plan_never_commits(self):
  plan=replace(self.backend.prepare('chromium'),created=time.monotonic()-61)
  with self.assertRaises(Refused):self.backend.install(plan)
  self.assertEqual(self.commits,0)
 def test_simulation_error_never_commits(self):
  self.error=Obj(get_code=lambda:10)
  with self.assertRaises(BackendError):self.backend.prepare('chromium')
  self.assertEqual(self.commits,0)
 def test_successful_exit_is_not_verified_without_versions(self):
  plan=self.backend.prepare('chromium');self.installed=[self.item('chromium',Pk.InfoEnum.INSTALLED,version='0-1')]
  with self.assertRaises(Refused):self.backend.install(plan)
  self.assertEqual(self.commits,1)

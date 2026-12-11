"""Exercise actual account admission and the build-time image protection set."""
import ast,importlib.util,sys,unittest
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'system/app-installer'))
from bound_install import Refusal

class OwnerAdmission(unittest.TestCase):
 def load(self,missing=False):
  source=(ROOT/'system/app-installer/root_service.py').read_text()
  tree=ast.parse(source)
  resolve=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='resolve_owner_uid')
  assignment=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='OWNER_UID' for x in n.targets))
  calls=[]
  def lookup(name):
   calls.append(name)
   if missing:raise KeyError(name)
   return SimpleNamespace(pw_uid=4242)
  ns={'pwd':SimpleNamespace(getpwnam=lookup),'Refusal':Refusal}
  exec(compile(ast.Module(body=[resolve,assignment],type_ignores=[]),'actual-owner-startup','exec'),ns)
  service=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Service')
  method=next(n for n in service.body if isinstance(n,ast.FunctionDef) and n.name=='method')
  exec(compile(ast.Module(body=[method],type_ignores=[]),'actual-service-admission','exec'),ns)
  return ns,calls
 def test_missing_owner_refuses_startup(self):
  with self.assertRaisesRegex(SystemExit,'account is missing'):self.load(missing=True)
 def test_non_blossom_uid_refused_and_uid_resolved_once(self):
  ns,calls=self.load();errors=[];prepared=[]
  service=SimpleNamespace(uid=lambda _:1000,
    reply=lambda _inv,**kw:errors.append(kw.get('error')),
    work=lambda _inv,fn:fn(),
    coordinator=SimpleNamespace(prepare=lambda *args:prepared.append(args)))
  parameters=SimpleNamespace(unpack=lambda:('gnome-calculator',))
  for caller in [0,1000,4243]:
   service.uid=lambda _,uid=caller:uid
   ns['method'](service,None,':1.9',None,None,'PrepareInstall1',parameters,object())
  self.assertEqual([str(x) for x in errors],['caller_not_allowed']*3)
  self.assertEqual(prepared,[])
  service.uid=lambda _:4242
  ns['method'](service,None,':1.9',None,None,'PrepareInstall1',parameters,object())
  self.assertEqual(prepared,[(':1.9',4242,'gnome-calculator','install')])
  self.assertEqual(calls,['blossom'])

class BaseProtection(unittest.TestCase):
 def test_generated_set_covers_every_image_base_entry(self):
  spec=importlib.util.spec_from_file_location('base_policy',ROOT/'scripts/distribution/generate_protected_packages.py')
  module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  result=module.generate(ROOT)
  actual=set(result.splitlines())
  for path in ['distribution/archiso/packages.x86_64','distribution/arm64-dev/packages.aarch64','distribution/arm64-dev/packages.gnome.aarch64']:
   required={x for x in (ROOT/path).read_text().splitlines() if x and not x.startswith('#')}
   self.assertTrue(required<=actual)
  self.assertTrue({'networkmanager','polkit','mesa','pipewire','gdm','linux-firmware'}<=actual)
  self.assertEqual(result,''.join(x+'\n' for x in sorted(actual)))
 def test_root_capability_bound_is_explicit(self):
  unit=(ROOT/'system/app-installer/root/blossom-app-install.service').read_text()
  self.assertNotIn('AmbientCapabilities=',unit)
  capline=next(x for x in unit.splitlines() if x.startswith('CapabilityBoundingSet='))
  expected={'CAP_CHOWN','CAP_DAC_OVERRIDE','CAP_FOWNER','CAP_FSETID','CAP_SETUID','CAP_SETGID','CAP_SETFCAP','CAP_SYS_CHROOT','CAP_SETPCAP'}
  self.assertEqual(set(capline.split('=',1)[1].split()),expected)
  self.assertIn('NoNewPrivileges=yes',unit)
  self.assertIn('User=root',unit)
  self.assertIn('Group=root',unit)
  self.assertIn('ExecStart=!/usr/bin/python3',unit)
  self.assertNotIn('ExecStart=+',unit)

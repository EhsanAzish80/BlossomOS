"""Permanent CI regressions: execute the real guard and real policy renderer."""
import ast
import importlib.util
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('gnome_lock_policy',ROOT/'system/gnome/lock-policy/policy.py')
policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)

class LockPolicy(unittest.TestCase):
 def test_short_faillock_is_explicit_bounded_and_idempotent(self):
  rendered=policy.render_faillock('# Arch default: unlock_time=600\n')
  self.assertIn('deny = 3\n',rendered)
  self.assertIn('fail_interval = 60\n',rendered)
  self.assertIn('unlock_time = 60\n',rendered)
  self.assertEqual(rendered,policy.render_faillock(rendered))
 def test_conflicting_admin_policy_is_not_overwritten(self):
  for text in ['deny = 5\n','unlock_time=0\n','fail_interval = 1000\n',policy.BEGIN+'\n']:
   with self.assertRaises(ValueError):policy.render_faillock(text)
 def test_dconf_system_default_keeps_user_and_admin_priority(self):
  self.assertEqual(policy.render_profile(''),'user-db:user\nsystem-db:blossom\n')
  rendered=policy.render_profile('user-db:user\nsystem-db:company\n')
  self.assertEqual(rendered,'user-db:user\nsystem-db:company\nsystem-db:blossom\n')
  self.assertEqual(rendered,policy.render_profile(rendered))
 def test_service_include_chain_and_module_override_are_checked(self):
  with tempfile.TemporaryDirectory() as d:
   etc=Path(d)/'etc';vendor=Path(d)/'vendor';etc.mkdir();vendor.mkdir()
   (vendor/'gdm-password').write_text('auth include system-login\n')
   (etc/'system-login').write_text('auth include system-auth\n')
   (etc/'system-auth').write_text('auth required pam_faillock.so preauth\n')
   paths=policy.stack_files('gdm-password',etc,vendor)
   self.assertEqual(len(paths),3);policy.validate_stack(paths)
   (etc/'system-auth').write_text('auth required pam_faillock.so deny=50\n')
   with self.assertRaises(ValueError):policy.validate_stack(paths)

class GuardApprovalCancellation(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.ready=Path(self.temp.name)/'unlocked'
  self.props={'Active':True,'Remote':False,'Class':'user','State':'active','Type':'wayland','LockedHint':False}
  self.sessions=[('3',1000,'blossom','seat0','/session/3')]
  self.actions=[];self.error=False
  def call(path,interface,method,args=None):
   if self.error:raise OSError('logind unavailable')
   return (self.sessions,) if method=='ListSessions' else (dict(self.props),)
  def run(command,**kwargs):
   self.actions.append((command[2],self.ready.exists()))
   return SimpleNamespace(returncode=0)
  source=(ROOT/'system/gnome/gnome-approval-session-guard').read_text()
  tree=ast.parse(source)
  functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {"available","reconcile"}]
  self.ns={'UID':1000,'READY':self.ready,'UNIT':'blossom-shell-broker@1000.service','last':None,
           'call':call,'GLib':SimpleNamespace(Variant=lambda *_:None),
           'subprocess':SimpleNamespace(run=run,DEVNULL=None)}
  exec(compile(ast.fix_missing_locations(ast.Module(body=functions,type_ignores=[])),'real-gnome-guard','exec'),self.ns)
 def test_lock_removes_authority_before_stopping_pending_approval_broker(self):
  self.ns['reconcile']();self.assertEqual(self.actions[-1],('start',True))
  self.props['LockedHint']=True
  self.ns['reconcile']()
  self.assertEqual(self.actions[-1],('stop',False))
  self.assertFalse(self.ready.exists())
  count=len(self.actions);self.ns['reconcile']();self.assertEqual(len(self.actions),count)
  self.props['LockedHint']=False;self.ns['reconcile']()
  self.assertEqual(self.actions[-1],('start',True))
 def test_gnome_session_loss_or_ambiguous_session_revokes_authority(self):
  self.ns['reconcile']()
  self.sessions=[]
  self.ns['reconcile']();self.assertEqual(self.actions[-1],('stop',False))
  self.sessions=[('3',1000,'blossom','seat0','/session/3'),('9',1000,'blossom','seat1','/session/9')]
  self.assertFalse(self.ns['available']())
 def test_logind_error_fails_closed(self):
  self.ns['reconcile']();self.error=True;self.ns['reconcile']()
  self.assertEqual(self.actions[-1],('stop',False))

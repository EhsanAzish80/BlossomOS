from pathlib import Path
import hashlib,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'system/app-installer'))
from bound_install import Coordinator,Refusal

class Engine:
 def __init__(self,name):
  self.commits=0;self.aborted=False;self.closed=False
  p={'version':1,'requested':name,'packages':[{'name':name,'version':'1-1','architecture':'aarch64','repository':'extra','sha256':'a'*64,'download_bytes':10,'installed_bytes':20}],'download_bytes':10,'installed_bytes':20}
  self.reply={'status':'prepared','plan':p,'digest':hashlib.sha256(json.dumps(p,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
 def prepared(self):return self.reply
 def commit(self,digest):self.commits+=1;return {'status':'verified','digest':digest,'started':True}
 def abort(self):self.aborted=True
 def close(self):self.closed=True

class BoundInstallTests(unittest.TestCase):
 def setUp(self):
  self.now=100;self.live=True;self.connected=True;self.engines=[];self.events=[];self.audit_ok=True
  def factory(name):
   e=Engine(name);self.engines.append(e);return e
  def audit(event,r,started):
   if not self.audit_ok:raise OSError('audit broken')
   self.events.append((event,started))
  self.c=Coordinator(factory,lambda _uid:self.live,lambda _peer,_uid:self.connected,audit,lambda:self.now)
 def prepare(self):return self.c.prepare(':1.1',1000,'chromium')
 def authorize(self,p):return self.c.authorize(':1.1',p['id'],p['digest'])
 def test_one_use_exact_root_binding(self):
  p=self.prepare();r=self.authorize(p);result=self.c.finish_authorization(r,True)
  self.assertEqual(result['status'],'verified');self.assertEqual(self.engines[0].commits,1)
  self.assertEqual(self.events[-2:],[('commit_intent',False),('verified',True)])
  with self.assertRaises(Refusal):self.authorize(p)
 def test_peer_cannot_use_other_peers_id(self):
  p=self.prepare()
  with self.assertRaises(Refusal):self.c.authorize(':1.2',p['id'],p['digest'])
  self.assertEqual(self.engines[0].commits,0)
 def test_digest_mutation_aborts(self):
  p=self.prepare()
  with self.assertRaises(Refusal):self.c.authorize(':1.1',p['id'],'b'*64)
  self.assertTrue(self.engines[0].aborted);self.assertEqual(self.engines[0].commits,0)
 def test_authentication_cannot_be_replayed_while_prompt_pending(self):
  p=self.prepare();self.authorize(p)
  with self.assertRaises(Refusal):self.authorize(p)
 def test_denial_starts_no_execution(self):
  r=self.authorize(self.prepare())
  with self.assertRaises(Refusal):self.c.finish_authorization(r,False)
  self.assertTrue(self.engines[0].aborted);self.assertEqual(self.engines[0].commits,0)
 def test_expiry_rechecked_after_correct_password(self):
  r=self.authorize(self.prepare());self.now+=121
  with self.assertRaises(Refusal):self.c.finish_authorization(r,True)
  self.assertEqual(self.engines[0].commits,0)
 def test_lock_during_password_prompt_denies(self):
  r=self.authorize(self.prepare());self.live=False
  with self.assertRaises(Refusal):self.c.finish_authorization(r,True)
  self.assertEqual(self.engines[0].commits,0)
 def test_disconnect_during_password_prompt_denies(self):
  p=self.prepare();r=self.authorize(p);self.c.disconnected(':1.1')
  with self.assertRaises(Refusal):self.c.finish_authorization(r,True)
  self.assertEqual(self.engines[0].commits,0)
 def test_no_effect_without_durable_intent_audit(self):
  r=self.authorize(self.prepare());self.audit_ok=False
  with self.assertRaises(Refusal):self.c.finish_authorization(r,True)
  self.assertEqual(self.engines[0].commits,0)
 def test_single_global_transaction(self):
  self.prepare()
  with self.assertRaises(Refusal):self.c.prepare(':1.2',1000,'firefox')
  self.assertEqual(len(self.engines),1)
 def test_rate_limit_binds_uid_not_reconnectable_peer(self):
  for i in range(3):
   peer=f':1.{i}';p=self.c.prepare(peer,1000,'chromium');self.c.abort(peer,p['id'])
  with self.assertRaises(Refusal):self.c.prepare(':1.new',1000,'chromium')
  self.now+=61;self.c.prepare(':1.new',1000,'chromium')
 def test_invalid_or_privileged_callers_never_start_worker(self):
  for uid,name in [(0,'chromium'),(1001,'chromium'),(1000,'--help'),(1000,'chromium;id'),(1000,'/tmp/a'),(1000,'chromium firefox')]:
   with self.subTest(uid=uid,name=name),self.assertRaises(Refusal):self.c.prepare(':1.2',uid,name)
  self.assertEqual(len(self.engines),0)
 def test_worker_digest_is_checked_independently(self):
  original=self.c.factory
  def broken(name):
   e=original(name);e.reply['digest']='0'*64;return e
  self.c.factory=broken
  with self.assertRaises(Refusal):self.prepare()
  self.assertTrue(self.engines[0].aborted)
 def test_result_binding_mismatch_never_reports_verified(self):
  p=self.prepare();self.engines[0].commit=lambda _: {'status':'verified','digest':'0'*64,'started':True}
  result=self.c.finish_authorization(self.authorize(p),True)
  self.assertEqual(result['status'],'failed');self.assertTrue(result['started'])
 def test_lost_worker_after_authorization_is_indeterminate(self):
  p=self.prepare()
  def lost(_):raise ConnectionError()
  self.engines[0].commit=lost
  result=self.c.finish_authorization(self.authorize(p),True)
  self.assertEqual(result['status'],'indeterminate');self.assertTrue(result['started'])

 def test_switch_to_different_active_session_invalidates_approval(self):
  self.live='session-one';p=self.prepare();r=self.authorize(p)
  self.live='session-two'
  with self.assertRaises(Refusal):self.c.finish_authorization(r,True)
  self.assertEqual(self.engines[0].commits,0)
 def test_expiring_prompt_cancels_authorization_once(self):
  cancelled=[];self.c.on_abort=lambda r:cancelled.append(r.identity)
  p=self.prepare();self.authorize(p);self.now+=121
  self.c.expire();self.c.expire()
  self.assertEqual(cancelled,[p['id']]);self.assertTrue(self.engines[0].aborted)
  self.assertEqual(self.engines[0].commits,0)
 def test_disconnected_peer_results_are_not_retained(self):
  p=self.prepare();self.c.finish_authorization(self.authorize(p),True)
  self.assertEqual(len(self.c.last),1)
  self.c.disconnected(':1.1');self.assertEqual(self.c.last,{})

import copy,hashlib,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'system/app-installer'))
from bound_install import Coordinator,Refusal,validate_reply
from software_suggestions import arguments,discover
from unittest.mock import patch
def reply(name='gnome-calculator',operation='remove'):
 p={'version':2,'operation':operation,'requested':name,
    'packages':[{'name':name,'version':'51.1-1','architecture':'aarch64','repository':'installed',
                 'sha256':'a'*64,'download_bytes':0,'installed_bytes':20}],
    'download_bytes':0,'installed_bytes':20}
 return {'status':'prepared','plan':p,'digest':hashlib.sha256(json.dumps(p,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
class Engine:
 def __init__(self,name,operation='install'):self.reply=reply(name,operation);self.commits=0
 def prepared(self):return self.reply
 def commit(self,digest):self.commits+=1;return {'status':'verified','digest':digest}
 def abort(self):pass
 def close(self):pass
class Removal(unittest.TestCase):
 def setUp(self):
  self.engines=[]
  def factory(*args):
   e=Engine(*args);self.engines.append(e);return e
  self.c=Coordinator(factory,lambda _:True,lambda *_:True,lambda *_:None)
 def test_operation_is_part_of_the_digest_and_cannot_cross_authorize(self):
  r=reply()
  self.assertEqual(validate_reply(r,'gnome-calculator','remove')[0]['operation'],'remove')
  with self.assertRaises(Refusal):validate_reply(r,'gnome-calculator','install')
  tampered=copy.deepcopy(r);tampered['plan']['operation']='install'
  with self.assertRaises(Refusal):validate_reply(tampered,'gnome-calculator','remove')
 def test_removal_requires_fresh_authorization_and_one_use(self):
  p=self.c.prepare(':1.1',1000,'gnome-calculator','remove')
  self.assertEqual(self.engines[0].commits,0)
  r=self.c.authorize(':1.1',p['id'],p['digest'])
  self.assertEqual(self.c.finish_authorization(r,True)['status'],'verified')
  with self.assertRaises(Refusal):self.c.authorize(':1.1',p['id'],p['digest'])
 def test_denial_and_foreign_peer_have_no_effect(self):
  p=self.c.prepare(':1.1',1000,'gnome-calculator','remove')
  with self.assertRaises(Refusal):self.c.authorize(':1.foreign',p['id'],p['digest'])
  r=self.c.authorize(':1.1',p['id'],p['digest'])
  with self.assertRaises(Refusal):self.c.finish_authorization(r,False)
  self.assertEqual(self.engines[0].commits,0)
 def test_cascading_and_unknown_operations_refused(self):
  r=reply();r['plan']['packages'].append(dict(r['plan']['packages'][0],name='other'))
  with self.assertRaises(Refusal):validate_reply(r,'gnome-calculator','remove')
  with self.assertRaises(Refusal):self.c.prepare(':1.1',1000,'gnome-calculator','purge')
 def test_removal_discovery_only_lists_installed_matches(self):
  text='extra/gnome-calculator 51.1-1\n    GNOME Scientific calculator\nextra/calc 1-1\n    Console calculator\n'
  with patch('software_suggestions.bounded_command',side_effect=['gnome-calculator\n',text]):
   self.assertEqual([r.name for r in discover('calculator',True)],['gnome-calculator'])
  self.assertEqual(arguments(['--remove-request','calculator']),'calculator')
 def test_native_worker_never_disables_dependencies_or_cascades(self):
  s=(Path(__file__).resolve().parents[1]/'system/app-installer/root/alpm_engine.cpp').read_text()
  self.assertIn('protectedApps',s);self.assertIn('required_by_other_packages',s)
  self.assertIn('alpm_list_count(alpm_trans_get_remove(tx.handle)) != 1',s)
  for flag in ['ALPM_TRANS_FLAG_NODEPS','ALPM_TRANS_FLAG_CASCADE','ALPM_TRANS_FLAG_RECURSE']:self.assertNotIn(flag,s)

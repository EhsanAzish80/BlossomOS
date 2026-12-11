"""Root-only DISPOSABLE OVERLAY test. Replaces blossom's password in RAM only."""
import json,os,secrets,subprocess,time
from pathlib import Path
assert os.geteuid()==0
assert Path('/run/blossom-disposable-qualification').is_file(), 'Disposable marker required'
probe=Path('/output/gnome-pam-probe')
subprocess.run(['cc','-O2','-Wall','-Wextra',str(Path(__file__).with_name('pam-probe.c')),'-lpam','-o',str(probe)],check=True)
password=secrets.token_hex(24)
subprocess.run(['chpasswd'],input='blossom:'+password+'\n',text=True,check=True)
subprocess.run(['faillock','--user','blossom','--reset'],check=True)
def auth(service,value):
 return int(subprocess.check_output([str(probe),service],input=value+'\n',text=True).strip())
results={}
results['correct_baseline']=auth('polkit-1',password)==0
results['three_wrong_rejected']=all(auth('polkit-1','not-the-password')!=0 for _ in range(3))
started=time.monotonic()
results['correct_gdm_blocked_during_shared_cooldown']=auth('gdm-password',password)!=0
# No faillock reset, crash, account replacement, or policy edit between attempts.
time.sleep(61)
results['correct_gdm_accepted_after_cooldown']=auth('gdm-password',password)==0
results['elapsed_seconds']=round(time.monotonic()-started,2)
password=None
Path('/output/cleanup-short-pam.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results),flush=True)
assert all(v for k,v in results.items() if k!='elapsed_seconds')

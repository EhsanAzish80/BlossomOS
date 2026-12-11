"""Disposable-overlay-only genuine PAM probe. Password never leaves RAM/PTY."""
import json,os,pwd,secrets,subprocess,sys,select,time,pty,fcntl,termios,signal
from pathlib import Path
assert os.geteuid()==0
marker=Path('/run/blossom-qualification/disposable-app-install')
if '--disposable-overlay' not in sys.argv or not marker.is_file() or marker.stat().st_uid != 0 or marker.read_text().strip() != 'DISPOSABLE_APP_INSTALL_ONLY':
 raise SystemExit('Refusing credential enrollment outside an explicitly marked disposable overlay.')
account=pwd.getpwnam('blossom')
password=secrets.token_urlsafe(24)
subprocess.run(['/usr/bin/chpasswd'],input=f'blossom:{password}\n',text=True,check=True)
# Explicit test-only account enrollment. No polkit bypass or allow rule.
env={'PATH':'/usr/bin','HOME':'/home/blossom','LANG':'C.UTF-8','XDG_RUNTIME_DIR':'/run/user/1000'}
def demote():
 os.initgroups('blossom',account.pw_gid);os.setgid(account.pw_gid);os.setuid(account.pw_uid)
def inventory():
 return set(subprocess.check_output(['/usr/bin/pacman','-Q'],text=True).splitlines())
def line(proc,timeout=30):
 if not select.select([proc.stdout],[],[],timeout)[0]:raise RuntimeError('client response timeout')
 return json.loads(proc.stdout.readline())
def case(name,answer=None):
 before=inventory(); agent=None;master=None;slave=None;notify_r=None;notify_w=None
 p=subprocess.Popen(['/usr/bin/python3','-B',str(Path(__file__).with_name('client.py'))],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env,preexec_fn=demote)
 try:
  ready=line(p)
  if not ready.get('ready'):raise RuntimeError('preview failed: '+str(ready))
  if answer:
   master,slave=pty.openpty();notify_r,notify_w=os.pipe()
   start=Path(f'/proc/{p.pid}/stat').read_text().rsplit(')',1)[1].split()[19]
   def agent_setup():
    os.setsid();fcntl.ioctl(0,termios.TIOCSCTTY,0);demote()
   agent=subprocess.Popen(['/usr/bin/pkttyagent','--process',f'{p.pid},{start}','--notify-fd',str(notify_w)],stdin=slave,stdout=slave,stderr=slave,pass_fds=(notify_w,),env=env,preexec_fn=agent_setup)
   os.close(notify_w);notify_w=None;os.close(slave);slave=None
   if not select.select([notify_r],[],[],10)[0]:raise RuntimeError('agent registration timeout')
   os.read(notify_r,1)
  p.stdin.write('GO\n');p.stdin.flush()
  prompts=0; pending=b'';deadline=time.monotonic()+240
  while p.poll() is None and time.monotonic()<deadline:
   if master is None:
    time.sleep(.1);continue
   if select.select([master],[],[],.1)[0]:
    try:pending+=os.read(master,4096)
    except OSError:break
    # Only aggregate counts are retained, never raw authentication transcripts.
    while b'Password:' in pending:
     pending=pending.split(b'Password:',1)[1];prompts+=1
     value=password if answer=='correct' else secrets.token_urlsafe(24)
     os.write(master,(value+'\n').encode())
   if prompts>3:raise RuntimeError('too many password prompts')
  if p.poll() is None:raise RuntimeError('authorization timeout')
  output=p.stdout.read(); result=json.loads(output.strip().splitlines()[-1]) if output.strip() else {'result':'no_result'}
  after=inventory();added=sorted(after-before);removed=sorted(before-after)
  record={'case':name,'prompts':prompts,'result':result,'added':added,'removed':removed,'plan_digest':ready['digest']}
  expected=name=='correct_password'
  record['passed']=(result['result']=='verified' and prompts==1 and added==sorted(' '.join(x.split(';')[:2]) for x in ready['packages']) and not removed) if expected else (result['result']!='verified' and not added and not removed)
  print(json.dumps(record),flush=True)
  with Path('/var/tmp/native-auth-attempts.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
  return record
 finally:
  if p.poll() is None:p.terminate();p.wait(timeout=5)
  if agent and agent.poll() is None:agent.terminate();agent.wait(timeout=5)
  for fd in [master,slave,notify_r,notify_w]:
   if fd is not None:
    try:os.close(fd)
    except OSError:pass

results=[]
try:
 subprocess.run(['/usr/bin/systemctl','stop','gdm'],check=True)
 results.append(case('missing_agent'))
 results.append(case('wrong_password','wrong'))
 subprocess.run(['/usr/bin/faillock','--user','blossom','--reset'],check=True)
 results.append(case('correct_password','correct'))
 Path('/var/tmp/native-auth-summary.json').write_text(json.dumps({'cases':results,'all_passed':all(x['passed'] for x in results)},indent=2))
finally:
 # Return the throwaway account to a locked password, even after a failed gate.
 subprocess.run(['/usr/bin/usermod','--password','!','blossom'],check=True)

"""Disposable-overlay-only genuine PAM probe. Password never leaves RAM/PTY."""
import json,os,pwd,secrets,subprocess,sys,select,time,pty,fcntl,termios,signal
from pathlib import Path
assert os.geteuid()==0
marker=Path('/run/blossom-qualification/disposable-app-install')
if '--disposable-overlay' not in sys.argv or not marker.is_file() or marker.is_symlink() or marker.stat().st_uid != 0 or marker.stat().st_mode & 0o022 or marker.read_text().strip() != 'DISPOSABLE_APP_INSTALL_ONLY':
 raise SystemExit('Refusing credential enrollment outside an explicitly marked disposable overlay.')
account=pwd.getpwnam('blossom')
password=secrets.token_urlsafe(24)
subprocess.run(['/usr/bin/chpasswd'],input=f'blossom:{password}\n',text=True,check=True)
# Explicit test-only account enrollment. No polkit bypass or allow rule.
env={'PATH':'/usr/bin','HOME':'/home/blossom','LANG':'C.UTF-8','XDG_RUNTIME_DIR':'/run/user/1000','DBUS_SESSION_BUS_ADDRESS':'unix:path=/run/user/1000/bus'}
def demote():
 os.initgroups('blossom',account.pw_gid);os.setgid(account.pw_gid);os.setuid(account.pw_uid)
def inventory():
 return set(subprocess.check_output(['/usr/bin/pacman','-Q'],text=True).splitlines())
def line(proc,timeout=30):
 if not select.select([proc.stdout],[],[],timeout)[0]:raise RuntimeError('client response timeout')
 return json.loads(proc.stdout.readline())
def case(name,answer=None,target="minizip",mutate=False):
 before=inventory(); agent=None;master=None;slave=None;notify_r=None;notify_w=None
 p=subprocess.Popen(['/usr/bin/systemd-run','--user','--pipe','--wait','--collect','--quiet','--unit=app-blossom-install-test-'+secrets.token_hex(4),'/usr/bin/python3','-B',str(Path(__file__).with_name('root_client.py')),target],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env,preexec_fn=demote)
 try:
  ready=line(p)
  if not ready.get('ready'):raise RuntimeError('preview failed: '+str(ready))
  if answer:
   master,slave=pty.openpty();notify_r,notify_w=os.pipe()
   client_pid=ready['pid']
   start=Path(f'/proc/{client_pid}/stat').read_text().rsplit(')',1)[1].split()[19]
   def agent_setup():
    os.setsid();fcntl.ioctl(0,termios.TIOCSCTTY,0);demote()
   agent=subprocess.Popen(['/usr/bin/pkttyagent','--process',f'{client_pid},{start}','--notify-fd',str(notify_w)],stdin=slave,stdout=slave,stderr=slave,pass_fds=(notify_w,),env=env,preexec_fn=agent_setup)
   os.close(notify_w);notify_w=None;os.close(slave);slave=None
   if not select.select([notify_r],[],[],10)[0]:raise RuntimeError('agent registration timeout')
   os.read(notify_r,1)
  if mutate:
   config=Path('/etc/pacman.conf'); original=config.read_bytes();config.write_bytes(original.replace(b'[options]',b'[options]\nIgnorePkg = '+target.encode(),1))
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

     if answer!='withhold':os.write(master,(value+'\n').encode())
   if prompts>3:raise RuntimeError('too many password prompts')
  if p.poll() is None:raise RuntimeError('authorization timeout')
  output=p.stdout.read(); result=json.loads(output.strip().splitlines()[-1]) if output.strip() else {'result':'no_result'}
  after=inventory();added=sorted(after-before);removed=sorted(before-after)
  record={'case':name,'prompts':prompts,'result':result,'added':added,'removed':removed,'plan_digest':ready['digest']}
  expected=name in {'correct_password','repeated_authentication'}
  record['passed']=(result['result']=='verified' and prompts==1 and added==sorted(' '.join(x.split(';')[:2]) for x in ready['packages']) and not removed and result.get('replay_refused')) if expected else (result['result']!='verified' and prompts==1 and not added and not removed)
  print(json.dumps(record),flush=True)
  with Path('/var/tmp/native-auth-attempts.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
  return record
 finally:
  if mutate and 'original' in locals():Path('/etc/pacman.conf').write_bytes(original)
  if p.poll() is None:p.terminate();p.wait(timeout=5)
  if agent and agent.poll() is None:agent.terminate();agent.wait(timeout=5)
  for fd in [master,slave,notify_r,notify_w]:
   if fd is not None:
    try:os.close(fd)
    except OSError:pass

results=[]
try:
 results.append(case('wrong_password','wrong','gnome-calculator'))
 subprocess.run(['/usr/bin/faillock','--user','blossom','--reset'],check=True)
 results.append(case('configuration_mutation','correct','gnome-calculator',mutate=True))
 results.append(case('correct_password','correct','gnome-calculator'))
 # The admission budget is three previews/minute. Wait asynchronously inside this probe.
 time.sleep(61)
 results.append(case('repeated_authentication','correct','tree'))
 results.append(case('expiry','withhold','gnome-clocks'))
 Path('/var/tmp/native-auth-summary.json').write_text(json.dumps({'cases':results,'passed':all(r['passed'] for r in results)},indent=2))
 if not all(r['passed'] for r in results):raise SystemExit(1)
finally:
 # Return the throwaway account to a locked password, even after a failed gate.
 subprocess.run(['/usr/bin/usermod','--password','!','blossom'],check=True)

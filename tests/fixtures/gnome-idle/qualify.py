"""Manual disposable/Daily gate, never installed: 60-second idle, observe at 75s."""
import json,os,re,subprocess,time
from pathlib import Path
assert os.geteuid()==0
OUT=Path(os.environ['BLOSSOM_IDLE_EVIDENCE'])
USER=['runuser','-u','blossom','--','env','XDG_RUNTIME_DIR=/run/user/1000','DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus']
def run(args):
 return subprocess.check_output(args,text=True).strip()
def user(*args):return run(USER+list(args))
for _ in range(180):
 try:
  sid=next(l.split()[0] for l in run(['loginctl','list-sessions','--no-legend']).splitlines() if 'blossom seat0' in l and ' user ' in l)
  assert run(['loginctl','show-session',sid,'-p','LockedHint','--value'])=='no'
  running=user('gdbus','call','--session','--dest','org.gnome.SessionManager','--object-path','/org/gnome/SessionManager','--method','org.gnome.SessionManager.IsSessionRunning')
  if Path('/run/blossom-gnome-approval/unlocked').is_file() and running=='(true,)':break
 except (subprocess.CalledProcessError,StopIteration,AssertionError):pass
 time.sleep(.5)
else:raise AssertionError('Unlocked graphical session required')
for schema,key,expected in [('org.gnome.desktop.screensaver','lock-enabled','false'),('org.gnome.desktop.screensaver','lock-delay','false'),('org.gnome.desktop.lockdown','disable-lock-screen','false'),('org.gnome.desktop.session','idle-delay','true')]:
 assert user('gsettings','writable',schema,key)==expected,(schema,key)
for _ in range(1200):
 try:
  value=user('gdbus','call','--session','--dest','org.gnome.Mutter.IdleMonitor','--object-path','/org/gnome/Mutter/IdleMonitor/Core','--method','org.gnome.Mutter.IdleMonitor.GetIdletime')
  if int(re.search(r'uint64 (\d+)',value).group(1))<20000:break
 except subprocess.CalledProcessError:pass
 time.sleep(.5)
else:raise AssertionError('Move the pointer once before the no-input interval')
for schema,key,expected in [('org.gnome.desktop.screensaver','lock-enabled','true'),('org.gnome.desktop.screensaver','lock-delay','uint32 0'),('org.gnome.desktop.lockdown','disable-lock-screen','false')]:
 assert user('gsettings','get',schema,key)==expected,(schema,key)
old=user('dconf','read','/org/gnome/desktop/session/idle-delay')
pending=Path('/run/user/1000/cleanup-pending.json');pending.unlink(missing_ok=True)
target=Path('/home/blossom/Workspace/cleanup-lock-proof.txt');assert not target.exists()
try:
 user('gsettings','set','org.gnome.desktop.session','idle-delay','uint32 60')
 start=time.monotonic()
 # No injected input. Create the pending request 35s into the interval, so
 # its 60s approval expiry cannot explain cancellation at the idle lock.
 while time.monotonic()-start<35:time.sleep(.2)
 user('systemd-run','--user','--collect','--unit=app-blossom-idle-pending','/usr/bin/python3','-B',str(Path(__file__).resolve().parents[1]/'gnome-sleep-ordering/hold-approval.py'))
 for _ in range(100):
  if pending.exists():break
  time.sleep(.05)
 assert pending.exists()
 pid=run(['systemctl','show','blossom-shell-broker@1000','-p','MainPID','--value']);assert int(pid)>0
 created=time.monotonic()
 while time.monotonic()-start<75:time.sleep(.2)
 hint=run(['loginctl','show-session',sid,'-p','LockedHint','--value'])
 active=user('gdbus','call','--session','--dest','org.gnome.ScreenSaver','--object-path','/org/gnome/ScreenSaver','--method','org.gnome.ScreenSaver.GetActive')
 inactive=subprocess.run(['systemctl','is-active','--quiet','blossom-shell-broker@1000']).returncode!=0
 idle_reply=user('gdbus','call','--session','--dest','org.gnome.Mutter.IdleMonitor','--object-path','/org/gnome/Mutter/IdleMonitor/Core','--method','org.gnome.Mutter.IdleMonitor.GetIdletime')
 idle_ms=int(re.search(r'uint64 (\d+)',idle_reply).group(1))
 OUT.write_text(json.dumps(dict(passed=False,LockedHint=hint,screen_saver_reply=active,broker_inactive=inactive,idle_ms=idle_ms,elapsed=time.monotonic()-start,pending_age=time.monotonic()-created,no_effect=not target.exists())))
 assert idle_ms>=60000,'Idle interval was disturbed; this run cannot qualify automatic locking'
 assert hint=='yes' and 'true' in active and inactive
 assert not Path('/proc/'+pid).exists() and not Path('/run/blossom-gnome-approval/unlocked').exists() and not target.exists()
 assert time.monotonic()-created<60,'Approval expired rather than being revoked by locking'
 OUT.write_text(json.dumps(dict(passed=True,LockedHint=hint,screen_saver_active=True,pending_cancelled_before_expiry=True,no_effect=True,idle_ms=idle_ms,elapsed=time.monotonic()-start)))
finally:
 if old:user('dconf','write','/org/gnome/desktop/session/idle-delay',old)
 else:user('gsettings','reset','org.gnome.desktop.session','idle-delay')
 subprocess.run(USER+['systemctl','--user','stop','app-blossom-idle-pending.service'],check=False)
 pending.unlink(missing_ok=True)

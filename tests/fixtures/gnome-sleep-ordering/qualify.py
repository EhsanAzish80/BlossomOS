"""Disposable GNOME VM only; tests sleep ordering, never actual suspension."""
import json,os,subprocess,time
from pathlib import Path

assert os.geteuid()==0
assert Path('/run/blossom-disposable-qualification').is_file()
DROP=Path('/run/systemd/system/systemd-suspend.service.d/90-blossom-test-ordering.conf')
assert not DROP.exists()
OUT=Path('/output/sleep-ordering.json')
events=[]
def run(args,check=True):
 return subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=check).stdout.strip()
USER=['runuser','-u','blossom','--','env','XDG_RUNTIME_DIR=/run/user/1000','DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus']
def event(kind,**fields):
 item={'kind':kind,'monotonic':time.monotonic(),**fields};events.append(item);return item
def bus_active():
 return 'true' in run(USER+['gdbus','call','--session','--dest','org.gnome.ScreenSaver','--object-path','/org/gnome/ScreenSaver','--method','org.gnome.ScreenSaver.GetActive'])
sid=next(line.split()[0] for line in run(['loginctl','list-sessions','--no-legend']).splitlines() if 'blossom seat0' in line and ' user ' in line)
def locked():
 return run(['loginctl','show-session',sid,'-p','LockedHint','--value'])=='yes'
ready=Path('/run/blossom-gnome-approval/unlocked')
target=Path('/home/blossom/Workspace/cleanup-lock-proof.txt')
# The guard can become ready before GNOME registers ScreenSaver on fresh login.
for _ in range(150):
 try:
  if ready.is_file() and not locked() and not bus_active():break
 except subprocess.CalledProcessError:
  pass
 time.sleep(.1)
else:raise AssertionError('Unlocked GNOME ScreenSaver endpoint did not become ready')
assert not target.exists()
pending=Path('/run/user/1000/cleanup-pending.json')
pending.unlink(missing_ok=True)
run(USER+['systemd-run','--user','--collect','--unit=app-blossom-sleep-pending','/usr/bin/python3','-B',str(Path(__file__).with_name('hold-approval.py'))])
for _ in range(100):
 if pending.exists():break
 time.sleep(.05)
assert pending.exists()
oldpid=int(run(['systemctl','show','blossom-shell-broker@1000','-p','MainPID','--value']))
assert oldpid>0
event('pending_approval',broker_pid=oldpid)
inhibitors=run(['systemd-inhibit','--list','--no-pager'])
assert any('sleep' in line and 'delay' in line and 'GNOME needs to lock the screen' in line for line in inhibitors.splitlines()),inhibitors
event('gnome_sleep_delay_inhibitor',listing=inhibitors)
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
kernel_before=run(['journalctl','-b','-k','--no-pager','--grep=PM: suspend'],check=False)
monitor=Path('/output/sleep-ordering-signals.log').open('w')
mon=subprocess.Popen(['busctl','monitor','org.freedesktop.login1'],stdout=monitor,stderr=subprocess.STDOUT)
proc=None;result={'passed':False,'events':events}
try:
 DROP.parent.mkdir(parents=True,exist_ok=True)
 DROP.write_text('[Service]\nExecStart=\nExecStart=/usr/bin/sleep 3\n')
 run(['systemctl','daemon-reload'])
 effective=run(['systemctl','show','systemd-suspend.service','-p','ExecStart','--value'])
 assert 'path=/usr/bin/sleep' in effective and 'argv[]=/usr/bin/sleep 3' in effective,effective
 time.sleep(.2)
 event('suspend_requested')
 proc=subprocess.Popen(['systemctl','suspend'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 deadline=time.monotonic()+15
 while time.monotonic()<deadline:
  pid=int(run(['systemctl','show','systemd-suspend.service','-p','MainPID','--value']))
  if pid:
   try:
    cmd=Path('/proc',str(pid),'cmdline').read_bytes().split(b'\0')[:2]
   except FileNotFoundError:continue
   if cmd==[b'/usr/bin/sleep',b'3']:
    # All observations below must occur while this same sleep process remains alive.
    hint=locked();active=bus_active()
    inactive=run(['systemctl','is-active','blossom-shell-broker@1000'],check=False)!='active'
    old_gone=not Path('/proc',str(oldpid)).exists()
    revoked=not ready.exists()
    if hint and active and inactive and old_gone and revoked:
     assert Path('/proc',str(pid),'cmdline').read_bytes().split(b'\0')[:2]==[b'/usr/bin/sleep',b'3']
     assert not target.exists()
     event('locked_and_approval_cancelled_during_sleep',sleep_pid=pid,LockedHint=hint,screen_saver_active=active,broker_inactive=inactive,old_broker_gone=old_gone,readiness_revoked=revoked,no_effect=True)
     break
  time.sleep(.03)
 else:raise AssertionError('No complete lock/cancellation observation during the three-second sleep')
 for _ in range(100):
  if not Path('/proc',str(pid)).exists():break
  time.sleep(.05)
 assert not Path('/proc',str(pid)).exists()
 event('replacement_sleep_finished')
 time.sleep(.3)
 signals=Path('/output/sleep-ordering-signals.log').read_text()
 assert 'Member=PrepareForSleep' in signals and 'BOOLEAN true' in signals and 'BOOLEAN false' in signals
 assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==boot
 assert run(['journalctl','-b','-k','--no-pager','--grep=PM: suspend'],check=False)==kernel_before
 assert locked() and bus_active() and not target.exists()
 result.update(passed=True,real_suspend_tested=False,real_logind_prepare_for_sleep=True,kernel_never_suspended=True,effective_test_command=effective)
finally:
 DROP.unlink(missing_ok=True)
 run(['systemctl','daemon-reload'])
 restored=run(['systemctl','show','systemd-suspend.service','-p','ExecStart','--value'])
 result['test_drop_in_removed']=not DROP.exists()
 result['original_suspend_command_restored']='path=/usr/lib/systemd/systemd-sleep' in restored
 mon.terminate();mon.wait(timeout=5);monitor.close()
 OUT.write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
assert result['test_drop_in_removed'] and result['original_suspend_command_restored']

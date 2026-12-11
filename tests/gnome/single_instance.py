"""Run under a fresh dbus-run-session; real installed UI, no credentials."""
import os,subprocess,time,json
os.environ['QT_QPA_PLATFORM']='offscreen'
BINARY='/usr/lib/blossom-os/blossom-gnome-client'
def owner():
 r=subprocess.run(['busctl','--user','call','org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','GetConnectionUnixProcessID','s','org.blossomos.AskBlossom.Window'],capture_output=True,text=True)
 return int(r.stdout.split()[1]) if r.returncode==0 else None
# GNOME/GTK may already own the desktop application ID. Window ownership
# must remain independent of that name.
from gi.repository import Gio,GLib
connection=Gio.bus_get_sync(Gio.BusType.SESSION,None)
connection.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','RequestName',GLib.Variant('(su)',('org.blossomos.AskBlossom',0)),None,Gio.DBusCallFlags.NONE,3000,None)
with open('/var/tmp/bar-single-instance-client.log','w') as log:
 first=subprocess.Popen([BINARY],stdout=log,stderr=log)
 try:
  deadline=time.monotonic()+15
  while owner()!=first.pid and time.monotonic()<deadline:
   if first.poll() is not None:raise RuntimeError('primary exited')
   time.sleep(.1)
  assert owner()==first.pid
  launches=[subprocess.Popen([BINARY],stdout=log,stderr=log) for _ in range(8)]
  assert all(p.wait(timeout=15)==0 for p in launches)
  assert owner()==first.pid and first.poll() is None
  for method in ['Dismiss','Activate','Dismiss','Activate']:
   subprocess.run(['busctl','--user','call','org.blossomos.AskBlossom.Window','/org/blossomos/AskBlossom','org.blossomos.AskBlossom',method],check=True,capture_output=True)
  bad=subprocess.run(['busctl','--user','call','org.blossomos.AskBlossom.Window','/org/blossomos/AskBlossom','org.blossomos.AskBlossom','Approve'],capture_output=True)
  assert bad.returncode!=0
  assert owner()==first.pid
  print(json.dumps({'parallel_launches':8,'owners':1,'reopen_and_dismiss':True,'approval_method_absent':True,'passed':True}))
 finally:
  first.terminate();first.wait(timeout=5)

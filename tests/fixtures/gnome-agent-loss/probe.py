import importlib.util,json,os,secrets,subprocess
from pathlib import Path
from gi.repository import Gio,GLib
spec=importlib.util.spec_from_file_location('pamgate','/var/tmp/gnome-pam/qualify.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.Gio=Gio;m.GLib=GLib
sid,leader=m.graphical_session(os.getuid())
pid,start=m.session_process_identity(Path('/proc'),os.getuid(),sid,leader)
bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
props=bus.call_sync('org.freedesktop.login1','/org/freedesktop/login1/session/'+sid,'org.freedesktop.DBus.Properties','Get',GLib.Variant('(ss)',('org.freedesktop.login1.Session','LockedHint')),None,Gio.DBusCallFlags.NONE,3000,None).unpack()[0]
assert props is False
args=GLib.Variant('((sa{sv})sa{ss}us)',(('unix-process',{'pid':GLib.Variant('u',pid),'uid':GLib.Variant('i',os.getuid()),'start-time':GLib.Variant('t',start)}),'org.blossomos.shell.approve-model-effect',{},0,''))
response=bus.call_sync('org.freedesktop.PolicyKit1','/org/freedesktop/PolicyKit1/Authority','org.freedesktop.PolicyKit1.Authority','CheckAuthorization',args,None,Gio.DBusCallFlags.NONE,3000,None).unpack()[0]
assert response[0] is False and response[1] is True,response
print(json.dumps(dict(active_local_session=sid,locked=False,authorized=response[0],challenge=response[1],agent='GNOME component unregistered')),flush=True)
r,w=os.pipe();os.write(w,secrets.token_bytes(32).hex().encode()+b'\n');os.close(w)
try:
 subprocess.run(['/usr/bin/python3','/var/tmp/gnome-pam/qualify.py','--case','missing_agent','--password-fd',str(r),'--ledger','/var/tmp/gnome-pam/attempts.jsonl','--commit',os.environ.get('BLOSSOM_GATE_COMMIT') or Path('/usr/share/blossom-os/image-source-commit').read_text().strip(),'--overlay-id',os.environ.get('BLOSSOM_GATE_ID','cue-and-missing-agent')],pass_fds=(r,),check=True)
finally:os.close(r)

import json,time
from pathlib import Path
from gi.repository import Gio,GLib
bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
payload=json.dumps({'version':1,'prompt':'create cleanup-lock-proof.txt containing must not execute'}).encode()
r=bus.call_sync('org.blossomos.Shell1','/org/blossomos/Shell1','org.blossomos.Shell1','StartAgentTurn1',GLib.Variant('(ay)',(payload,)),GLib.VariantType.new('(ay)'),Gio.DBusCallFlags.NONE,10000,None)
result=json.loads(bytes(r.unpack()[0]))
assert result.get('status')=='awaiting_approval',result
Path('/run/user/1000/cleanup-pending.json').write_text(json.dumps({'pending':True}))
GLib.MainLoop().run()

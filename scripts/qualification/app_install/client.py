import json,sys
sys.path.insert(0,'/usr/share/blossom-os/app-installer')
from packagekit_backend import Backend
b=Backend()
try:
 p=b.prepare('chromium')
 print(json.dumps({'ready':True,'digest':p.digest,'packages':[x.id for x in p.packages]}),flush=True)
 if sys.stdin.readline().strip()!='GO':raise SystemExit(2)
 b.install(p)
 print(json.dumps({'result':'verified'}),flush=True)
except Exception as e:
 print(json.dumps({'result':'failed','type':type(e).__name__,'code':getattr(e,'code',None)}),flush=True)
 raise SystemExit(1)

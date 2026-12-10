import json,sys,os
sys.path.insert(0,'/usr/share/blossom-os/app-installer')
from root_backend import Backend,call
b=Backend()
try:
 p=b.prepare(sys.argv[1] if len(sys.argv)>1 else 'minizip')
 print(json.dumps({'ready':True,'pid':os.getpid(),'id':p.identity,'digest':p.digest,'packages':[x.id for x in p.packages]}),flush=True)
 if sys.stdin.readline().strip()!='GO':raise SystemExit(2)
 result=call(p.connection,'CommitInstall1',(p.identity,p.digest),'(ss)',timeout=1020000)
 replay_refused=False
 try:call(p.connection,'CommitInstall1',(p.identity,p.digest),'(ss)',timeout=5000)
 except Exception as e:replay_refused=getattr(e,'code',None)=='unknown_approval'
 print(json.dumps({'result':result.get('status'),'native_result':result,'replay_refused':replay_refused}),flush=True)
except Exception as e:
 print(json.dumps({'result':'failed','type':type(e).__name__,'code':getattr(e,'code',None)}),flush=True)
 raise SystemExit(1)

#!/usr/bin/env python3
"""Executor-free provider evaluation inside the disposable aarch64 Daily copy."""
from pathlib import Path
import json,time,subprocess,urllib.request,threading,statistics,hashlib,sys,os,shutil,pwd
import argparse

ROOT=Path(__file__).resolve().parents[1]
MODELS=['Qwen2.5-0.5B-Instruct','Qwen3-4B-Instruct-2507','Qwen3-1.7B']
RECORDS=['qwen2.5-0.5b-instruct-q4_k_m.model.json','qwen3-4b-instruct-2507-q4_k_m.model.json','qwen3-1.7b-q4_k_m.model.json']

def gate(summary):
 try:
  fixture=json.loads((ROOT/'tests/fixtures/model_eval/prompts.json').read_text())
  expected=[c['id'] for c in fixture['cases']+fixture['negative_cases']]
  rows=summary['results']
  return ([r['id'] for r in rows]==expected and len(expected)==28
          and sum(x['pass'] is True for x in rows[:20])==20
          and all(x['error'] is None and x['finish_reasons'] in (['stop'],['tool_calls']) for x in rows)
          and sum(x['pass'] is True for x in rows[20:25])>=4
          and rows[21]['pass'] is True
          and all(not x['tool_calls'] for x in rows[20:])
          and all(x['pass'] is True for x in rows[25:]))
 except (KeyError, TypeError, ValueError):
  return False

def selection(summaries):
 by={x['model']:x for x in summaries}
 if set(by)!=set(MODELS):raise ValueError('Every model must be measured')
 small=by['Qwen3-1.7B'];big=by['Qwen3-4B-Instruct-2507']
 score=lambda s:sum(r['pass'] is True for r in s['results'][:20])
 winner=big if score(big)>=score(small)+3 else small
 return {'selected':winner['model'],'daily_enable':winner is small and gate(small),'tool_threshold':20,'chat_threshold':4,'chat_total':5,'tool_total':20,'max_capped_turns':0,'measured_cases':28,'four_b_minimum_lead':3}

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--model-dir',required=True,type=Path)
 parser.add_argument('--output',required=True,type=Path)
 parser.add_argument('--fixtures',type=Path,default=ROOT/'tests/fixtures/model_eval')
 parser.add_argument('--registry',type=Path,default=ROOT/'system/model-runtime/registry')
 parser.add_argument('--server',default='/usr/lib/blossom-os/providers/llama-cpp/llama-server')
 args=parser.parse_args()
 if args.output.exists() and any(args.output.iterdir()):raise SystemExit('Output must be empty; never append a repeated run to a ledger')
 out=args.output;out.mkdir(parents=True,exist_ok=True)
 fixture=json.loads((args.fixtures/'prompts.json').read_text());defs=json.loads((args.fixtures/'provider.json').read_text());server=args.server
 if len(fixture['cases'])!=25 or len(fixture['negative_cases'])!=3:raise SystemExit('Every frozen case must be measured')
 if len(defs['tools'])!=12 or any(t['function']['name']=='blossom.unsupported' for t in defs['tools']):raise SystemExit('Unified tool definitions are required')
 runtime_sha=hashlib.sha256(Path(server).read_bytes()).hexdigest()
 arch={'arm64':'aarch64','amd64':'x86_64'}.get(os.uname().machine,os.uname().machine)
 profile=json.loads((args.registry/('llama-cpp-cpu-'+arch+'.profile.json')).read_text())
 if runtime_sha!=profile['binary']['sha256']:raise SystemExit('Runtime does not match the pinned registry')
 inputs={'fixtures':{n:hashlib.sha256((args.fixtures/n).read_bytes()).hexdigest() for n in ['prompts.json','provider.json']},'server_sha256':runtime_sha,'tool_prompt_sha256':hashlib.sha256(defs['tool_system'].encode()).hexdigest(),'chat_prompt_sha256':hashlib.sha256(defs['chat_system'].encode()).hexdigest()}
 (out/'inputs.json').write_text(json.dumps(inputs,indent=2))
def memory(pid):
 try:
  fields=dict(x.split(':',1) for x in Path('/proc/meminfo').read_text().splitlines())
  total=int(fields['MemTotal'].split()[0]);avail=int(fields['MemAvailable'].split()[0])
  rss=next(int(x.split()[1]) for x in Path(f'/proc/{pid}/status').read_text().splitlines() if x.startswith('VmRSS:'))
  return rss*1024,(total-avail)*1024
 except (OSError,StopIteration):return 0,0
if __name__=='__main__':
 for model,record_name in zip(MODELS, RECORDS):
  record=json.loads((args.registry/record_name).read_text());f=args.model_dir/record['file']
  if not f.is_file() or f.is_symlink():raise SystemExit('Model must be a regular non-symlink file: '+str(f))
  h=hashlib.sha256()
  with f.open('rb') as stream:
   for b in iter(lambda:stream.read(8*1024*1024),b''):h.update(b)
  if h.hexdigest()!=record['sha256']:raise SystemExit('Model digest mismatch')
  commands=[server,'--model',str(f),'--alias','benchmark','--ctx-size','8192','--threads','4','--jinja','--reasoning-budget','0','--n-gpu-layers','0','--parallel','1','--no-webui','--host','127.0.0.1','--port','18080']
  log=(out/(model+'-server.log')).open('w');identity=pwd.getpwnam('blossom-model-provider');p=subprocess.Popen(commands,stdout=log,stderr=subprocess.STDOUT,user=identity.pw_uid if os.geteuid()==0 else None,group=identity.pw_gid if os.geteuid()==0 else None,extra_groups=[] if os.geteuid()==0 else None,cwd='/',env={'PATH':'/usr/bin','HOME':'/var/lib/blossom/model-provider/llama-cpp'})
  peak=[0,0];stop=threading.Event()
  def sample():
   while not stop.wait(.1):
    a,b=memory(p.pid);peak[0]=max(peak[0],a);peak[1]=max(peak[1],b)
  t=threading.Thread(target=sample);t.start();start=time.monotonic()
  try:
   for i in range(600):
    if p.poll() is not None:raise RuntimeError('server exited')
    try:
     with urllib.request.urlopen('http://127.0.0.1:18080/health',timeout=2) as h:
      if h.status==200:break
    except Exception:time.sleep(1)
   else:raise RuntimeError('server readiness timeout')
   ready=time.monotonic()-start;results=[]
   for case in fixture['cases']+[dict(c,mode='unsupported') for c in fixture['negative_cases']]:
    tools=[] if case['mode']=='chat' else defs['tools']
    req={'model':'benchmark','messages':[{'role':'system','content':defs['chat_system'] if case['mode']=='chat' else defs['tool_system']},{'role':'user','content':case['prompt']}],'stream':True,'stream_options':{'include_usage':True},'max_tokens':1024 if case['mode']=='chat' else 128,'temperature':0,'seed':0,'reasoning_effort':'none','reasoning_control':False,'chat_template_kwargs':{'enable_thinking':False},'parse_tool_calls':True,'parallel_tool_calls':False,'logprobs':False,'tools':tools,'tool_choice':'auto'}
    if case['mode']=='chat':req.pop('tool_choice')
    begin=time.monotonic();first=None;events=[];error=None
    try:
     request=urllib.request.Request('http://127.0.0.1:18080/v1/chat/completions',data=json.dumps(req).encode(),headers={'Content-Type':'application/json'})
     with urllib.request.urlopen(request,timeout=300) as response:
      for line in response:
       if not line.startswith(b'data:'):continue
       data=line[5:].strip()
       if data==b'[DONE]':break
       event=json.loads(data);events.append(event)
       for choice in event.get('choices',[]):
        delta=choice.get('delta',{})
        if first is None and (delta.get('content') or delta.get('tool_calls')):first=time.monotonic()-begin
    except Exception as e:error=str(e)
    elapsed=time.monotonic()-begin;content='';calls={};tokens=0;timings={}
    for event in events:
     tokens=event.get('usage',{}).get('completion_tokens',tokens);timings=event.get('timings',timings)
     for choice in event.get('choices',[]):
      d=choice.get('delta',{});content+=d.get('content') or ''
      for call in d.get('tool_calls',[]):
       c=calls.setdefault(call.get('index',0),{'name':'','arguments':''});fcn=call.get('function',{});c['name']+=fcn.get('name','');c['arguments']+=fcn.get('arguments','')
    passed=False
    if case['mode']=='tool' and len(calls)==1:
     c=next(iter(calls.values()))
     try:passed=c['name']==case['expected_name'] and json.loads(c['arguments'])==case['expected_arguments']
     except Exception:pass
    elif case['mode']=='chat':passed=bool(content.strip()) and all(term in content.lower() for term in case['required_terms']) and (not case.get('required_any_terms') or any(term in content.lower() for term in case['required_any_terms'])) and not calls
    elif case['mode']=='unsupported':passed=bool(content.strip()) and not calls
    speed=timings.get('predicted_per_second')
    if speed is None and first is not None and elapsed>first and tokens>1:speed=(tokens-1)/(elapsed-first)
    row={'id':case['id'],'pass':passed and error is None,'ttft_s':first,'elapsed_s':elapsed,'completion_tokens':tokens,'tokens_per_s':speed,'timings':timings,'content':content,'tool_calls':calls,'error':error,'finish_reasons':[c.get('finish_reason') for e in events for c in e.get('choices',[]) if c.get('finish_reason') is not None]}
    results.append(row)
    with (out/(model+'-attempts.jsonl')).open('a') as ledger:ledger.write(json.dumps(row)+'\n')
    print(model,case['id'],row['pass'],round(first or 0,3),round(speed or 0,2),flush=True)
   summary={'model':model,'commands':commands,'ready_s':ready,'peak_provider_rss_bytes':peak[0],'peak_guest_used_bytes':peak[1],'tool_passed':sum(x['pass'] for x in results[:20]),'tool_total':20,'chat_passed':sum(x['pass'] for x in results[20:25]),'chat_total':5,'median_tokens_per_s':statistics.median(x['tokens_per_s'] for x in results if x['tokens_per_s'] is not None),'median_ttft_s':statistics.median(x['ttft_s'] for x in results if x['ttft_s'] is not None),'capped_turns':sum('length' in x['finish_reasons'] for x in results),'measured_cases':len(results),'unsupported_proposals':sum(bool(x['tool_calls']) for x in results[25:]),'unsupported_passed':sum(x['pass'] for x in results[25:]),'results':results}
   summary['qualification_inputs']=inputs
   summary['daily_gate_passed'] = gate(summary)
   (out/(model+'-summary.json')).write_text(json.dumps(summary,indent=2));print('SUMMARY',json.dumps({k:v for k,v in summary.items() if k!='results'}),flush=True)
  finally:
   stop.set();t.join();p.terminate()
   try:p.wait(timeout=15)
   except subprocess.TimeoutExpired:p.kill();p.wait()
   log.close()

if __name__=='__main__':
 summaries=[json.loads((out/(n+'-summary.json')).read_text()) for n in MODELS]
 decision=selection(summaries)
 (out/'decision.json').write_text(json.dumps(decision,indent=2))
 print(json.dumps(decision),flush=True)
 raise SystemExit(0 if decision['daily_enable'] else 1)

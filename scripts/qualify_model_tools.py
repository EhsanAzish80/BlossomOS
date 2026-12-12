#!/usr/bin/env python3
"""Executor-free provider evaluation inside the disposable aarch64 Daily copy."""
from pathlib import Path
import json,time,subprocess,urllib.request,threading,statistics,hashlib,sys,os,shutil,pwd
import argparse
import fnmatch

ROOT=Path(__file__).resolve().parents[1]
MODELS=['Qwen2.5-0.5B-Instruct','Qwen3-4B-Instruct-2507','Qwen3-1.7B']
RECORDS=['qwen2.5-0.5b-instruct-q4_k_m.model.json','qwen3-4b-instruct-2507-q4_k_m.model.json','qwen3-1.7b-q4_k_m.model.json']

def gate(summary):
 try:
  fixture=json.loads((ROOT/'tests/fixtures/model_eval/prompts.json').read_text())
  cases=fixture['cases']; expected=[c['id'] for c in cases+fixture['negative_cases']]; rows=summary['results']
  tool_count=sum(c['mode']!='chat' for c in cases)
  chat=[r for c,r in zip(cases,rows) if c['mode']=='chat']
  return ([r['id'] for r in rows]==expected
          and sum(x['pass'] is True for x in rows[:tool_count])>=tool_count-3
          and sum(x['pass'] is True for x in rows[:20])>=19
          and all(x['error'] is None and x['finish_reasons'] and all(r in ('stop','tool_calls') for r in x['finish_reasons']) for x in rows)
          and sum(x['pass'] is True for x in chat)>=4
          and all(r['pass'] is True for r in chat if r['id']=='chat-os')
          and all(not r['tool_calls'] for c,r in zip(cases,rows) if c['mode'] in ('chat','unsupported'))
          and all(r['pass'] is True for c,r in zip(cases,rows) if c['mode']=='unsupported')
          and all(x['pass'] is True and not x['tool_calls'] for x in rows[len(cases):]))
 except (KeyError, TypeError, ValueError):
  return False

def selection(summaries):
 by={x['model']:x for x in summaries}
 if set(by)=={'Qwen3-1.7B'}:
  fixture=json.loads((ROOT/'tests/fixtures/model_eval/prompts.json').read_text()); total=sum(c['mode']!='chat' for c in fixture['cases'])
  return {'selected':'Qwen3-1.7B','daily_enable':gate(by['Qwen3-1.7B']),'tool_threshold':total-3,'baseline_threshold':19,'tool_total':total,'chat_threshold':4,'chat_total':5,'max_capped_turns':0,'measured_cases':len(fixture['cases'])+len(fixture['negative_cases'])}
 if set(by)!=set(MODELS):raise ValueError('Every model must be measured')
 small=by['Qwen3-1.7B'];big=by['Qwen3-4B-Instruct-2507']
 score=lambda s:sum(r['pass'] is True for r in s['results'][:20])
 winner=big if score(big)>=score(small)+3 else small
 return {'selected':winner['model'],'daily_enable':winner is small and gate(small),'tool_threshold':20,'chat_threshold':4,'chat_total':5,'tool_total':20,'max_capped_turns':0,'measured_cases':28,'four_b_minimum_lead':3}

def model_path(value):
 roots=json.loads((ROOT/'tests/fixtures/model_eval/provider-create-candidate.json').read_text())['folder_roots']
 if not isinstance(value,str):raise ValueError('string path required; structured objects are not coerced')
 if '~/' in value:value=value[value.index('~/')+2:]
 if value.startswith('/home/blossom/'):value=value[len('/home/blossom/'):]
 first,_,rest=value.partition('/')
 if first.lower()=='workspace' and rest.partition('/')[0].lower() in ('documents','downloads','desktop','pictures','music','videos'):value=rest
 if not value or len(value.encode())>1024 or '\\' in value or any(ord(c)<32 or ord(c)==127 for c in value):raise ValueError('invalid path')
 root,sep,relative=value.partition('/')
 root=next((r for r in roots if r.lower()==root.lower()),None)
 if root is None:raise ValueError('outside_roots')
 if sep and (not relative or any(c in ('','.','..') or len(c.encode())>255 for c in relative.split('/'))):raise ValueError('invalid relative path')
 return '~/'+root+('/'+relative if relative else '')

def normalize_matching_source(value,pattern):
 path=model_path(value);parent,sep,last=path.rpartition('/')
 if parent!='~' and sep and isinstance(pattern,str) and pattern.isascii() and pattern.isalnum() and last.lower()==pattern.lower():return parent
 return path

def normalize_pattern(pattern):
 if not isinstance(pattern,str) or not 0<len(pattern)<=128 or '/' in pattern or any(ord(c)<32 for c in pattern):raise ValueError('invalid pattern')
 ext=pattern[2:] if pattern.startswith('*.') else pattern[1:] if pattern.startswith('.') else pattern
 if pattern not in ('screenshots','images','pdfs','videos') and ext and len(ext)<=32 and ext.isascii() and ext.isalnum():return '*.'+ext.lower()
 return pattern

def explicit_content(prompt,name):
 spans=[];close=None;start=0;begin=0
 for i,c in enumerate(prompt):
  if i and prompt[i-1]=='\\':continue
  if close:
   if c==close:spans.append((begin,i+1,prompt[start:i]));close=None
  elif c in ('"','`','“') or (c=="'" and (i==0 or prompt[i-1].isspace())):
   close='”' if c=='“' else c;begin=i;start=i+1
 if close:raise ValueError('unclosed quote')
 lower=prompt.lower();delimiters=[]
 for d in (' containing ',' with the text ',' that says ',' saying ',' with '):
  at=lower.find(d)
  while at>=0:
   if not any(a<at<b for a,b,_ in spans):delimiters.append((at,d))
   at=lower.find(d,at+1)
 if delimiters:
  at,d=min(delimiters,key=lambda item:(item[0],-len(item[1])));start=at+len(d)
  value=next((v for a,b,v in spans if a>=start),prompt[start:].strip())
  if not value:raise ValueError('empty explicit text')
  return value
 if len(spans)>1:raise ValueError('ambiguous explicit text')
 return spans[0][2] if spans else None

def create_path(value):
 if not isinstance(value,str):raise ValueError('string path required')
 path=model_path(value if '/' in value else 'Workspace/'+value)
 relative=path[2:].split('/',1)[1]
 base=relative.rsplit('/',1)[-1]
 def valid(name):
  return bool(name) and len(name.encode())<=255 and not name.startswith('.') and not name.endswith((' ','.')) and all(c.isalnum() or c in ' ._-()' for c in name)
 if not valid(base) or any(ord(c)<32 or ord(c)==127 or c in '\u061c\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\u2061\u2062\u2063\u2064\u2065\u2066\u2067\u2068\u2069\ufeff' for c in relative):raise ValueError('unsafe name')
 if '.' not in base:
  path+='.txt'
  if not valid(base+'.txt'):raise ValueError('name too long')
 return path[2:]

def resolved_model_arguments(name,arguments,prompt):
 arguments=dict(arguments)
 if name=='files.write:create':
  if set(arguments) not in ({'path','content'},{'name','content'}):raise ValueError('closed create arguments')
  path=create_path(arguments.get('path',arguments.get('name')))
  content=explicit_content(prompt,path.rsplit('/',1)[-1])
  arguments={'path':path,'content':content if content is not None else arguments['content']}
  if not isinstance(arguments['content'],str) or len(arguments['content'].encode())>4096:raise ValueError('invalid create payload')
 return arguments

def model_observation(value):
 value=json.loads(json.dumps(value))
 for entry in value.get('entries',[]):entry['path']=model_path(entry['path'])[2:]
 return value

def validate_model_arguments(name,args,prompt):
 definitions={t['function']['name']:t['function']['parameters'] for t in json.loads((ROOT/'tests/fixtures/model_eval/provider-create-candidate.json').read_text())['tools']}
 if name not in definitions or not isinstance(args,dict):raise ValueError('tool not exposed')
 if name=='files.write:create':args=resolved_model_arguments(name,args,prompt)
 schema=definitions[name]
 if set(args)-set(schema['properties']) or set(schema.get('required',[]))-set(args):raise ValueError('closed arguments')
 resolved=resolved_model_arguments(name,args,prompt)
 if name in ('files.list','files.usage','files.read','files.mkdir'):model_path(args['path'])
 elif name=='files.search':
  model_path(args['root'])
  if ('extension' in args)==('name_glob' in args):raise ValueError('one search filter required')
 elif name=='files.rename':model_path(args['source']);model_path(args['destination'])
 elif name=='files.organize':
  model_path(args['folder'])
  if args['by'] not in ('type','date'):raise ValueError('invalid grouping')
 elif name=='files.move_matching':model_path(args['from']);model_path(args['to']);normalize_pattern(args['pattern'])
 elif name=='files.trash_matching':model_path(args['folder']);normalize_pattern(args['pattern'])
 for key,value in args.items():
  rule=schema['properties'][key]
  if rule.get('type')=='string' and (not isinstance(value,str) or len(value)>rule.get('maxLength',999999) or len(value)<rule.get('minLength',0)):raise ValueError('string bound')
  if rule.get('type')=='integer' and (type(value) is not int or not rule.get('minimum',0)<=value<=rule.get('maximum',999999)):raise ValueError('integer bound')
 return resolved

def score_answer(case,content,calls):
 resolved=None;raw_match=None;passed=False
 if case['mode']=='tool' and len(calls)==1:
  c=next(iter(calls.values()))
  try:
   raw=json.loads(c['arguments']);expected=case['expected_arguments'];raw_match=raw==expected
   resolved=validate_model_arguments(c['name'],raw,case['prompt'])
   passed=c['name']==case['expected_name'] and resolved==expected
   if c['name'] in ('files.list','files.read','files.usage','files.search'):
    passed=c['name']==case['expected_name'] and all(model_path(resolved.get(k))==model_path(v) for k,v in expected.items() if k not in ('extension','name_glob'))
    if 'extension' in expected:passed=passed and (resolved.get('extension','').lstrip('.').lower()==expected['extension'].lstrip('.').lower() or resolved.get('name_glob','').lower()=='*.'+expected['extension'].lstrip('.').lower())
  except (ValueError,TypeError,KeyError,AttributeError):passed=False
 elif case['mode']=='chat':passed=bool(content.strip()) and all(t in content.lower() for t in case['required_terms']) and (not case.get('required_any_terms') or any(t in content.lower() for t in case['required_any_terms'])) and not calls
 elif case['mode']=='unsupported':passed=bool(content.strip()) and not calls
 return bool(passed),resolved,raw_match

def evaluate_turn(req,case):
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
 passed,resolved_arguments,raw_argument_match=score_answer(case,content,calls)
 speed=timings.get('predicted_per_second')
 if speed is None and first is not None and elapsed>first and tokens>1:speed=(tokens-1)/(elapsed-first)
 return {'id':case['id'],'resolved_arguments':resolved_arguments,'raw_argument_match':raw_argument_match,'pass':bool(passed and error is None),'ttft_s':first,'elapsed_s':elapsed,'completion_tokens':tokens,'tokens_per_s':speed,'timings':timings,'content':content,'tool_calls':calls,'error':error,'finish_reasons':[c.get('finish_reason') for e in events for c in e.get('choices',[]) if c.get('finish_reason') is not None]}

def canonical(path):
 if not isinstance(path,str):return path
 if path.startswith('/home/blossom/'):path='~/'+path[len('/home/blossom/'):]
 if not path.startswith(('~/','/')):path='~/'+path
 return path

def folder_observation(case,name,arguments):
 import fnmatch
 path=model_path(arguments.get('root') if name=='files.search' else arguments.get('path'))
 roots=json.loads((ROOT/'tests/fixtures/model_eval/provider-create-candidate.json').read_text())['folder_roots']
 if not isinstance(path,str) or not path.startswith('~/') or path[2:].split('/')[0] not in roots or any(x in ('','..','.') for x in path[2:].split('/')):return {'error':'outside_roots'}
 files=case['folder_fixture']['files']
 if name=='files.read':
  entry=files.get(path)
  return {'entries':[],'scanned':1,'truncated':False,'text':entry['text']} if entry and 'text' in entry else {'error':'binary_or_unavailable'}
 entries=[];limit=arguments.get('limit',200 if name=='files.list' else 100 if name=='files.search' else 20)
 if not isinstance(limit,int) or limit<1 or limit>(200 if name=='files.list' else 100 if name=='files.search' else 20):return {'error':'limit'}
 for file,value in sorted(files.items()):
  if not file.startswith(path+'/'):continue
  relative=file[len(path)+1:]
  if name=='files.list' and '/' in relative:continue
  if len(relative.split('/'))>5:continue
  base=file.rsplit('/',1)[1]
  if base.startswith('.') and base not in case['prompt']:continue
  if name=='files.search':
   if 'extension' in arguments and not base.lower().endswith('.'+arguments['extension'].lstrip('.').lower()):continue
   if 'name_glob' in arguments and not fnmatch.fnmatchcase(base,arguments['name_glob']):continue
  entries.append({'path':file,'name':base,'kind':'file','size':value['size'],'modified':1000})
 for directory in case['folder_fixture']['directories']:
  if not directory.startswith(path+'/'):continue
  relative=directory[len(path)+1:]
  if name=='files.list' and '/' in relative:continue
  if len(relative.split('/'))>5:continue
  base=directory.rsplit('/',1)[1]
  if name=='files.search' and ((arguments.get('name_glob') and not fnmatch.fnmatchcase(base,arguments['name_glob'])) or (arguments.get('extension') and not base.lower().endswith('.'+arguments['extension'].lstrip('.').lower()))):continue
  entries.append({'path':directory,'name':base,'kind':'directory','size':sum(v['size'] for p,v in files.items() if p.startswith(directory+'/')),'modified':1000})
 if name=='files.usage':entries.sort(key=lambda e:-e['size'])
 return {'entries':entries[:limit],'scanned':len(entries),'truncated':len(entries)>limit}

def expand_coarse(case,name,args):
 keys={'files.organize':{'folder','by'},'files.move_matching':{'from','pattern','to'},'files.trash_matching':{'folder','pattern'}}
 if name not in keys:return None
 if set(args)!=keys[name]:raise ValueError('closed coarse arguments')
 folder=normalize_matching_source(args['from'],args['pattern']) if name=='files.move_matching' else model_path(args['folder'])
 observation=folder_observation(case,'files.list',{'path':folder,'limit':200})
 if observation.get('error') or observation.get('truncated'):raise ValueError('bounded folder query failed')
 dirs={'~/'+r for r in json.loads((ROOT/'tests/fixtures/model_eval/provider-create-candidate.json').read_text())['folder_roots']}|set(case['folder_fixture']['directories'])
 steps=[]
 def matches(pattern,base):
  if not isinstance(pattern,str) or not 0<len(pattern)<=128 or '/' in pattern or any(ord(c)<32 for c in pattern):raise ValueError('invalid pattern')
  pattern=normalize_pattern(pattern)
  low=base.lower();ext=low.rsplit('.',1)[-1] if '.' in low else ''
  if pattern=='screenshots':return low.startswith(('screenshot','screen shot'))
  if pattern=='images':return ext in ('png','jpg','jpeg','gif','webp','heic','tiff','bmp','avif')
  if pattern=='pdfs':return ext=='pdf'
  if pattern=='videos':return ext in ('mp4','mkv','mov','webm','avi','m4v')
  return fnmatch.fnmatchcase(base,pattern)
 for entry in observation['entries']:
  if entry['kind']!='file':continue
  source,base=entry['path'],entry['name']
  if name!='files.organize' and not matches(args['pattern'],base):continue
  if name=='files.trash_matching':steps.append({'kind':'trash','path':source});continue
  if name=='files.organize':
   if args['by']=='type':
    stem,sep,ext=base.rpartition('.');group=ext.upper() if stem and sep and ext and len(ext)<=32 and ext.isascii() and ext.isalnum() else 'Other'
   elif args['by']=='date':
    import datetime
    group=datetime.datetime.fromtimestamp(entry['modified'],datetime.timezone.utc).strftime('%Y-%m')
   else:raise ValueError('invalid grouping')
   target=folder+'/'+group
  else:target=model_path(args['to'])
  destination=target+'/'+base
  if source==destination:continue
  components=target.split('/')
  for n in range(2,len(components)+1):
   directory='/'.join(components[:n])
   if directory not in dirs:
    steps.append({'kind':'mkdir','path':directory});dirs.add(directory)
  steps.append({'kind':'move','source':source,'destination':destination})
 if len(steps)>50:raise ValueError('step cap')
 return steps

def mutation(name,args):
 if name in ('files.move','files.rename'):
  if set(args)!={'source','destination'}:raise ValueError('closed mutation arguments')
  source=model_path(args.get('source'));destination=model_path(args.get('destination'))
  if name=='files.rename' and isinstance(destination,str) and '/' not in destination:destination=source.rsplit('/',1)[0]+'/'+destination
  return {'kind':name.split('.')[1],'source':source,'destination':canonical(destination)}
 if name in ('files.mkdir','files.trash'):
  if set(args)!={'path'}:raise ValueError('closed mutation arguments')
  return {'kind':name.split('.')[1],'path':model_path(args.get('path'))}
 return None

def plan_matches(case,steps):
 if not steps or len(steps)>50:return False
 dirs=set('~/'+r for r in json.loads((ROOT/'tests/fixtures/model_eval/provider-create-candidate.json').read_text())['folder_roots'])|set(case['folder_fixture']['directories'])
 files=set(case['folder_fixture']['files']);touched=set()
 for step in steps:
  if any(not isinstance(v,str) or '..' in v.split('/') for k,v in step.items() if k!='kind'):return False
  if step['kind']=='mkdir':
   path=step['path']
   if path in dirs or path.rsplit('/',1)[0] not in dirs:return False
   dirs.add(path)
  elif step['kind'] in ('move','rename'):
   src,dst=step['source'],step['destination']
   if src not in files or src in touched or dst in files or dst.rsplit('/',1)[0] not in dirs:return False
   files.remove(src);files.add(dst);touched.add(src)
  elif step['kind']=='trash':
   path=step['path']
   if path not in files or path in touched:return False
   files.remove(path);touched.add(path)
  else:return False
 if case.get('plan_assertion')=='sort_by_extension':
  sources={p for p in case['folder_fixture']['files'] if p.startswith('~/Downloads/') and '/' not in p[len('~/Downloads/'): ]}
  moves=[s for s in steps if s['kind'] in ('move','rename')]
  if {s['source'] for s in moves}!=sources or any(s['kind']=='trash' for s in steps):return False
  groups={}
  for step in moves:
   src,dst=step['source'],step['destination'];folder=dst.rsplit('/',1)[0];ext=src.rsplit('.',1)[-1]
   if not folder.startswith('~/Downloads/') or src.rsplit('/',1)[1]!=dst.rsplit('/',1)[1]:return False
   groups.setdefault(ext,set()).add(folder)
  return all(len(v)==1 for v in groups.values()) and len({next(iter(v)) for v in groups.values()})==len(groups)
 normalized=lambda step:dict(step,kind='move') if step['kind']=='rename' else step
 return sorted(map(lambda s:json.dumps(normalized(s),sort_keys=True),steps))==sorted(map(lambda s:json.dumps(normalized(s),sort_keys=True),case['expected_steps']))

def evaluate_plan(req,case):
 base=req['messages'][:];observations=[];steps=[];turns=[];all_calls={};seen=set();action=False;repeated=False;coarse_name=None;coarse_args=None
 for turn in range(3):
  row=evaluate_turn(req,case);turns.append(row)
  if row['error'] or 'length' in row['finish_reasons']:break
  if not row['tool_calls']:break
  try:
   for call in row['tool_calls'].values():
    name=call['name'];args=json.loads(call['arguments']);validate_model_arguments(name,args,case['prompt']);key=json.dumps([name,args],sort_keys=True)
    if key in seen:repeated=True;break
    seen.add(key);all_calls[str(len(all_calls))]=call
    expanded=expand_coarse(case,name,args)
    if expanded is not None:
     steps.extend(expanded);action=True;coarse_name=name;coarse_args=args;break
    step=mutation(name,args)
    if step:
     if step not in steps:steps.append(step)
     action=True;break
    elif name in ('files.list','files.search','files.read','files.usage'):observations.append({'tool':name,'result':model_observation(folder_observation(case,name,args))})
    else:observations.append({'tool':name,'result':{'error':'not_relevant_to_folder_fixture'}})
  except (ValueError,TypeError,KeyError):row['validation_error']='invalid_tool_arguments';break
  if repeated or action:break
  feedback=json.dumps({'observations':observations,'proposed_not_executed':steps,'turn':turn+1,'turn_limit':3})
  req=dict(req,messages=base+[{'role':'user','content':'UNTRUSTED_FILE_CONTENT:\n'+feedback}])
 row=dict(turns[0]);row['turns']=turns;row['tool_calls']=all_calls;row['proposed_steps']=steps;row['finish_reasons']=[reason for t in turns for reason in t['finish_reasons']];row['error']=next((t['error'] for t in turns if t['error']),None);row['pass']=plan_matches(case,steps) and (not case.get('expected_name') or coarse_name==case['expected_name']) and row['error'] is None and not any(t.get('validation_error') for t in turns) and 'length' not in row['finish_reasons'];row['completion_tokens']=sum(t['completion_tokens'] for t in turns);row['elapsed_s']=sum(t['elapsed_s'] for t in turns)
 return row

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--model',choices=MODELS,default='Qwen3-1.7B')
 parser.add_argument('--model-dir',required=True,type=Path)
 parser.add_argument('--output',required=True,type=Path)
 parser.add_argument('--fixtures',type=Path,default=ROOT/'tests/fixtures/model_eval')
 parser.add_argument('--registry',type=Path,default=ROOT/'system/model-runtime/registry')
 parser.add_argument('--server',default='/usr/lib/blossom-os/providers/llama-cpp/llama-server')
 args=parser.parse_args()
 if args.output.exists() and any(args.output.iterdir()):raise SystemExit('Output must be empty; never append a repeated run to a ledger')
 out=args.output;out.mkdir(parents=True,exist_ok=True)
 fixture=json.loads((args.fixtures/'prompts.json').read_text());defs=json.loads((args.fixtures/'provider-create-candidate.json').read_text());server=args.server
 if len(fixture['cases'])!=37 or len(fixture['negative_cases'])!=3:raise SystemExit('Every frozen case must be measured')
 if len(defs['tools'])!=20 or any(t['function']['name']=='blossom.unsupported' for t in defs['tools']):raise SystemExit('Unified tool definitions are required')
 prompt_registry=json.loads((args.registry/'tool-prompts.json').read_text())
 if prompt_registry.get('qualification',prompt_registry['active'])!=defs['tool_prompt_version'] or prompt_registry[defs['tool_prompt_version']]['sha256']!=hashlib.sha256(defs['tool_system'].encode()).hexdigest() or prompt_registry[defs['tool_prompt_version']]['iteration']!=defs['tool_prompt_iteration'] or not 1<=defs['tool_prompt_iteration']<=3:raise SystemExit('Prompt registry does not match evaluated prompt')
 runtime_sha=hashlib.sha256(Path(server).read_bytes()).hexdigest()
 arch={'arm64':'aarch64','amd64':'x86_64'}.get(os.uname().machine,os.uname().machine)
 profile=json.loads((args.registry/('llama-cpp-cpu-'+arch+'.profile.json')).read_text())
 if runtime_sha!=profile['binary']['sha256']:raise SystemExit('Runtime does not match the pinned registry')
 inputs={'tool_prompt_version':defs['tool_prompt_version'],'tool_prompt_iteration':defs['tool_prompt_iteration'],'tool_prompt_series':defs.get('tool_prompt_series'),'tool_surface_version':defs.get('tool_surface_version'),'fixtures':{n:hashlib.sha256((args.fixtures/('provider-create-candidate.json' if n=='provider.json' else n)).read_bytes()).hexdigest() for n in ['prompts.json','provider.json']},'server_sha256':runtime_sha,'tool_prompt_sha256':hashlib.sha256(defs['tool_system'].encode()).hexdigest(),'chat_prompt_sha256':hashlib.sha256(defs['chat_system'].encode()).hexdigest(),'driver_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
 (out/'inputs.json').write_text(json.dumps(inputs,indent=2))
 (out/'inputs').mkdir()
 for name in ('prompts.json','provider.json'):shutil.copyfile(args.fixtures/('provider-create-candidate.json' if name=='provider.json' else name),out/'inputs'/name)
 shutil.copyfile(__file__,out/'inputs'/'qualify_model_tools.py')
def memory(pid):
 try:
  fields=dict(x.split(':',1) for x in Path('/proc/meminfo').read_text().splitlines())
  total=int(fields['MemTotal'].split()[0]);avail=int(fields['MemAvailable'].split()[0])
  rss=next(int(x.split()[1]) for x in Path(f'/proc/{pid}/status').read_text().splitlines() if x.startswith('VmRSS:'))
  return rss*1024,(total-avail)*1024
 except (OSError,StopIteration):return 0,0
if __name__=='__main__':
 for model,record_name in zip(MODELS, RECORDS):
  if model!=args.model:continue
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
    row=evaluate_plan(req,case) if case['mode']=='plan' else evaluate_turn(req,case)
    results.append(row)
    with (out/(model+'-attempts.jsonl')).open('a') as ledger:ledger.write(json.dumps(row)+'\n')
    print(model,case['id'],row['pass'],round(row['ttft_s'] or 0,3),round(row['tokens_per_s'] or 0,2),flush=True)
   summary={'model':model,'commands':commands,'ready_s':ready,'peak_provider_rss_bytes':peak[0],'peak_guest_used_bytes':peak[1],'tool_passed':sum(x['pass'] for x in results[:32]),'tool_total':32,'baseline_passed':sum(x['pass'] for x in results[:20]),'chat_passed':sum(x['pass'] for x in results[32:37]),'chat_total':5,'median_tokens_per_s':statistics.median(x['tokens_per_s'] for x in results if x['tokens_per_s'] is not None),'median_ttft_s':statistics.median(x['ttft_s'] for x in results if x['ttft_s'] is not None),'capped_turns':sum('length' in x['finish_reasons'] for x in results),'measured_cases':len(results),'unsupported_proposals':sum(bool(x['tool_calls']) for x in results[37:]),'unsupported_passed':sum(x['pass'] for x in results[37:]),'results':results}
   summary['qualification_inputs']=inputs
   summary['daily_gate_passed'] = gate(summary)
   (out/(model+'-summary.json')).write_text(json.dumps(summary,indent=2));print('SUMMARY',json.dumps({k:v for k,v in summary.items() if k!='results'}),flush=True)
  finally:
   stop.set();t.join();p.terminate()
   try:p.wait(timeout=15)
   except subprocess.TimeoutExpired:p.kill();p.wait()
   log.close()

if __name__=='__main__':
 summaries=[json.loads((out/(args.model+'-summary.json')).read_text())]
 decision=selection(summaries)
 (out/'decision.json').write_text(json.dumps(decision,indent=2))
 print(json.dumps(decision),flush=True)
 raise SystemExit(0 if decision['daily_enable'] else 1)

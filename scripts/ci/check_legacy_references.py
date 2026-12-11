#!/usr/bin/env python3
"""Fail on unreviewed legacy references; exceptions are exact-content bound."""
import hashlib,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ALLOW=ROOT/'tests/legacy_reference_allowlist.txt'
def main():
    terms=[];allowed={}
    for line in ALLOW.read_text().splitlines():
        fields=line.split(' | ')
        if fields[0].startswith(('term:','package:')):
            if len(fields)!=2 or len(fields[1])<20:raise ValueError('missing identifier reason')
            if fields[0].startswith('term:'):terms.append(fields[0].split(':',1)[1])
        elif fields[0].startswith('file:'):
            if len(fields)!=3 or len(fields[2])<20:raise ValueError('missing exception reason')
            name=fields[0].split(':',1)[1]
            if name in allowed or not re.fullmatch(r'sha256=[a-f0-9]{64}',fields[1]):
                raise ValueError('invalid or duplicate exact-content exception')
            expected=fields[1].split('=',1)[1]
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:
                raise ValueError('reviewed legacy exception changed: '+name)
            allowed[name]=fields[2]
        else:raise ValueError('unrecognized exception format')
    if not terms:raise ValueError('empty audit identifier set')
    result=subprocess.run(['git','grep','-il','\\|'.join(re.escape(x) for x in terms),
                           '--',':!docs',':!*.md'],cwd=ROOT,text=True,stdout=subprocess.PIPE,check=False)
    if result.returncode not in {0,1}:raise ValueError('git reference scan failed')
    matches=set(result.stdout.splitlines())-{'tests/legacy_reference_allowlist.txt'}
    if matches-set(allowed):raise ValueError('unreviewed legacy references: '+', '.join(sorted(matches-set(allowed))))
    if set(allowed)-matches:raise ValueError('stale exceptions must be removed: '+', '.join(sorted(set(allowed)-matches)))
    print(f'Zero unallowlisted references; {len(allowed)} exact-content exceptions with reasons')
if __name__=='__main__':main()

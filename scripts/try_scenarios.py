#!/usr/bin/env python3
"""Manual, inference-only observations of the already-running Daily model. No scoring."""
import argparse
import html
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', default='http://127.0.0.1:8080')
    parser.add_argument('--scenarios', type=Path, default=ROOT/'scenarios')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    url = urllib.parse.urlsplit(args.endpoint)
    if url.scheme != 'http' or url.hostname not in ('127.0.0.1', '::1') or url.username or url.password or url.query or url.fragment or url.path not in ('', '/'):
        parser.error('Only a local loopback provider endpoint is allowed')
    if args.output.exists():
        parser.error('Report already exists; use a new output path')
    defs = json.loads((ROOT/'tests/fixtures/model_eval/provider.json').read_text())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(args.endpoint.rstrip('/')+'/v1/models', timeout=10) as response:
        model = json.load(response)['data'][0]['id']
    report = ['# Daily scenario observations', '',
              'Inference only: tool calls are proposals, never executed. No read results are fed back; no approvals or Undo run. No pass/fail. Each line starts a fresh conversation.', '']
    def block(value):
        return '<pre>'+html.escape(value)+'</pre>'
    for path in sorted(args.scenarios.glob('*.txt')):
        for request in path.read_text().splitlines():
            if not request.strip() or request.lstrip().startswith('#'):
                continue
            chat = path.stem == 'chat'
            payload = {'model': model, 'messages': [
                {'role': 'system', 'content': defs['chat_system'] if chat else defs['tool_system']},
                {'role': 'user', 'content': request}], 'temperature': 0, 'seed': 0,
                'max_tokens': 1024 if chat else 128, 'stream': False}
            if not chat:
                payload.update(tools=defs['tools'], tool_choice='auto')
            start = time.monotonic()
            try:
                req = urllib.request.Request(args.endpoint.rstrip('/')+'/v1/chat/completions', data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'})
                with opener.open(req, timeout=180) as response:
                    data = json.load(response)
                message = data['choices'][0]['message']
                calls = message.get('tool_calls', [])
                answer = message.get('content') or ''
                tokens = data.get('usage', {})
                reason = data['choices'][0].get('finish_reason')
            except (OSError, ValueError, KeyError, IndexError) as error:
                calls, answer, tokens, reason = [], 'Request error: '+str(error), {}, 'error'
            report.extend(['## Request', block(request), '**Tool calls**', block(json.dumps(calls, ensure_ascii=False, indent=2)),
                           '**Answer**', block(answer), 'Tokens: '+json.dumps(tokens)+
                           ' · Time: %.3f s · Finish: %s' % (time.monotonic()-start, reason), ''])
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text('\n'.join(report)+'\n')
    print('Observation report:', args.output)

if __name__ == '__main__':
    main()

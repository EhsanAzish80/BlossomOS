#!/usr/bin/env python3
"""Manual scored-eval wrapper: run only when prompt/schema/model-record identity changes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default='Qwen3-1.7B', choices=['Qwen2.5-0.5B-Instruct','Qwen3-4B-Instruct-2507','Qwen3-1.7B'])
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=ROOT/'tests/fixtures/model_eval')
    parser.add_argument('--registry', type=Path, default=ROOT/'system/model-runtime/registry')
    parser.add_argument('--server', default='/usr/lib/blossom-os/providers/llama-cpp/llama-server')
    args = parser.parse_args()
    records = dict(zip(['Qwen2.5-0.5B-Instruct','Qwen3-4B-Instruct-2507','Qwen3-1.7B'],
                       ['qwen2.5-0.5b-instruct-q4_k_m.model.json','qwen3-4b-instruct-2507-q4_k_m.model.json','qwen3-1.7b-q4_k_m.model.json']))
    defs = json.loads((args.fixtures/'provider-create-candidate.json').read_text())
    identity = {'tool_prompt': defs['tool_system'], 'tool_schemas': defs['tools'],
                'model_registry_record': json.loads((args.registry/records[args.model]).read_text())}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    try:
        previous = json.loads(args.state.read_text())
        receipt = Path(previous['summary'])
        if previous['sha256'] == digest and hashlib.sha256(receipt.read_bytes()).hexdigest() == previous['summary_sha256']:
            print('SKIP: tool prompt, tool schemas and model registry record are unchanged. Previous measured gate:', previous['gate_passed'], 'Receipt:', receipt)
            return 0 if previous['gate_passed'] is True else 1
    except (OSError, ValueError, KeyError, TypeError):
        pass
    command = [sys.executable, str(ROOT/'scripts/qualify_model_tools.py'), '--model', args.model,
               '--model-dir', str(args.model_dir), '--output', str(args.output), '--fixtures', str(args.fixtures),
               '--registry', str(args.registry), '--server', args.server]
    result = subprocess.run(command, check=False)
    receipt = args.output/(args.model+'-summary.json')
    decision_path = args.output/'decision.json'
    if receipt.is_file() and decision_path.is_file():
        summary = json.loads(receipt.read_text())
        decision = json.loads(decision_path.read_text())
        if summary.get('measured_cases') == len(json.loads((args.fixtures/'prompts.json').read_text())['cases']) + len(json.loads((args.fixtures/'prompts.json').read_text())['negative_cases']) and len(summary.get('results', [])) == summary['measured_cases'] and all(r.get('error') is None for r in summary['results']):
            state = {'sha256': digest, 'summary': str(receipt.resolve()),
                     'summary_sha256': hashlib.sha256(receipt.read_bytes()).hexdigest(),
                     'gate_passed': decision['daily_enable']}
            args.state.parent.mkdir(parents=True, exist_ok=True)
            args.state.write_text(json.dumps(state, indent=2)+'\n')
    return result.returncode

if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""Fetch package inputs; registry SHA256 and byte length are the trust anchors."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / 'system/model-runtime/registry'

def fetch(record, url, destination):
    temporary = destination.with_suffix(destination.suffix + '.part')
    subprocess.run(['curl', '--fail', '--location', '--retry', '3', '--proto', '=https',
                    '--proto-redir', '=https', '--output', str(temporary), url], check=True)
    digest = hashlib.sha256()
    with temporary.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != record['sha256'] or temporary.stat().st_size != record['bytes']:
        temporary.unlink()
        raise ValueError('pinned input digest/size mismatch: ' + destination.name)
    temporary.replace(destination)

if __name__ == '__main__':
    output = Path(sys.argv[1]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    model = json.loads((REGISTRY / 'qwen3-1.7b-q4_k_m.model.json').read_text())
    runtime = json.loads((REGISTRY / 'llama-cpp-b10775-x86_64.runtime.json').read_text())
    fetch(model, model['download_url'], output / model['file'])
    fetch(model['license'], model['license']['url'], output / 'Qwen.LICENSE')
    fetch(runtime, runtime['url'], output / runtime['archive'])

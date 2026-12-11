#!/usr/bin/env python3
"""Build-time closed image base package set; no runtime inventory guessing."""
import argparse,json,re
from pathlib import Path

def generate(repo):
    packages=set()
    for relative in ('distribution/archiso/packages.x86_64','distribution/arm64-dev/packages.aarch64',
                     'distribution/arm64-dev/packages.gnome.aarch64'):
        packages.update(line.strip() for line in (repo/relative).read_text().splitlines()
                        if line.strip() and not line.lstrip().startswith('#'))
    packages.update(json.loads((repo/'distribution/manifest.json').read_text())['packages'])
    for name in packages:
        if not re.fullmatch(r'[a-z0-9][a-z0-9@+_.-]{0,127}',name):
            raise ValueError('invalid base package name')
    required={'networkmanager','polkit','mesa','pipewire','gdm','linux-firmware'}
    if not required<=packages or not packages & {'linux','linux-lts','linux-aarch64'}:
        raise ValueError('image base omits mandatory protected system packages')
    return ''.join(name+'\n' for name in sorted(packages))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=generate(args.repo);args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(result);args.output.chmod(0o644)
if __name__=='__main__':main()

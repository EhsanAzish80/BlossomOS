#!/usr/bin/env python3
"""Reject retired desktop packages in every active image package manifest."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def retired_terms():
    return [line.split(' | ',1)[0].split(':',1)[1] for line in
            (ROOT/'tests/legacy_reference_allowlist.txt').read_text().splitlines()
            if line.startswith(('term:','package:'))]
def validate_packages(packages,origin):
    retired=retired_terms()
    for package in packages:
        name=package.strip()
        if not name or name.startswith('#'):continue
        if not re.fullmatch(r'[a-z0-9][a-z0-9@+_.-]*',name):
            raise ValueError(f'{origin}: invalid package name {name!r}')
        if any(term in name.lower() for term in retired):
            raise ValueError(f'{origin}: retired package {name}')
def main():
    paths=sorted(set(ROOT.glob('distribution/**/packages.*')))
    for path in paths:
        if path.is_file() and path.suffix in {'.aarch64','.x86_64'}:validate_packages(path.read_text().splitlines(),str(path.relative_to(ROOT)))
    manifest=json.loads((ROOT/'distribution/manifest.json').read_text())
    validate_packages(manifest['packages'],'distribution/manifest.json')
    native=set((ROOT/'distribution/arm64-dev/packages.gnome.aarch64').read_text().splitlines())
    x86=set((ROOT/'distribution/archiso/packages.x86_64').read_text().splitlines())
    if not native<=x86:raise ValueError('x86 image omits GNOME package set')
    if not {'blossom-gnome-integration','blossom-gnome-desktop-defaults'}<=set(manifest['packages']):
        raise ValueError('image manifest omits Blossom GNOME packages')
    print('GNOME image package manifests verified')
if __name__=='__main__':main()

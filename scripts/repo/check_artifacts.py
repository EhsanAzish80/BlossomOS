#!/usr/bin/env python3
"""Reject qualification archives, including a renamed archive's package metadata."""
from pathlib import Path
import subprocess
import sys

PUBLISHED = ('blossom-core', 'blossom-shell', 'blossom-gnome-integration',
             'blossom-gnome-desktop-defaults', 'blossom-app-installer', 'blossom-model-runtime')

def check(directory):
    found = set()
    for path in Path(directory).rglob('*.pkg.tar.zst'):
        if path.name.startswith('blossom-qualification'):
            raise ValueError('qualification archive must never be published: ' + path.name)
        info = subprocess.check_output(['bsdtar', '-xOf', str(path), '.PKGINFO'], text=True)
        names = [line.removeprefix('pkgname = ') for line in info.splitlines()
                 if line.startswith('pkgname = ')]
        if len(names) != 1 or names[0] not in PUBLISHED or names[0] in found:
            raise ValueError('unexpected or duplicate published package: ' + path.name)
        found.add(names[0])
    if found != set(PUBLISHED):
        raise ValueError('published package set incomplete: ' + ', '.join(sorted(set(PUBLISHED) - found)))

if __name__ == '__main__':
    check(sys.argv[1])

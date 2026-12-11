#!/usr/bin/env python3
"""Reject retired identifiers except reviewed, term-specific protected sources."""
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROTECTED_PATHS = {
    'system/shell-service/src/trusted_approval.rs',
    'distribution/packages/blossom-gnome-integration/PKGBUILD',
    'scripts/ci/check_shell_packaging.py',
}


def load_rules(root):
    terms, exceptions = [], {}
    for line in (root / 'tests/legacy_reference_allowlist.txt').read_text().splitlines():
        fields = line.split(' | ')
        if fields[0].startswith(('term:', 'package:')):
            if len(fields) != 2 or len(fields[1]) < 20:
                raise ValueError('missing identifier reason')
            if fields[0].startswith('term:'):
                terms.append(fields[0].split(':', 1)[1])
        elif fields[0].startswith('file:'):
            if len(fields) != 4 or len(fields[3]) < 20 or not fields[1].startswith('term:'):
                raise ValueError('exception must identify one specific term and reason')
            name = fields[0].split(':', 1)[1]
            term = fields[1].split(':', 1)[1]
            if name not in PROTECTED_PATHS or name in exceptions:
                raise ValueError('unexpected or duplicate protected-source exception')
            if not re.fullmatch(r'sha256=[a-f0-9]{64}', fields[2]):
                raise ValueError('invalid exact-content pin')
            expected = fields[2].split('=', 1)[1]
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
                raise ValueError('reviewed exception content changed: ' + name)
            exceptions[name] = term
        else:
            raise ValueError('unrecognized rule format')
    if not terms or len(set(terms)) != len(terms):
        raise ValueError('empty or duplicate identifier set')
    if any(term not in terms for term in exceptions.values()):
        raise ValueError('exception term is not audited')
    return terms, exceptions


def validate_matches(root, paths, terms, exceptions):
    observed = set()
    for name in paths:
        if name == 'tests/legacy_reference_allowlist.txt':
            continue
        text = (root / name).read_text().lower()
        for term in terms:
            if term in text:
                if exceptions.get(name) != term:
                    raise ValueError(f'unreviewed retired identifier: {name}: {term}')
                observed.add(name)
    if set(exceptions) != observed:
        raise ValueError('stale exceptions must be removed')


def main():
    terms, exceptions = load_rules(ROOT)
    result = subprocess.run(
        ['git', 'grep', '-il', '\\|'.join(re.escape(x) for x in terms),
         '--', ':!docs', ':!*.md'], cwd=ROOT, text=True, stdout=subprocess.PIPE,
        check=False)
    if result.returncode not in {0, 1}:
        raise ValueError('git reference scan failed')
    validate_matches(ROOT, result.stdout.splitlines(), terms, exceptions)
    print(f'Zero unreviewed references; {len(exceptions)} term-specific protected-source exceptions')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Packaging-only boundary for the fixed security inventory; no policy rewrites."""
import importlib.util
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
source = ROOT/'system/security/protection_health.py'
spec = importlib.util.spec_from_file_location('security_health', source)
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)
inv = json.loads((ROOT/'system/security/inventory.json').read_text())
recipes = '\n'.join(p.read_text() for p in (ROOT/'distribution/packages').glob('*/PKGBUILD'))
for name in [*inv['required'], *inv['trees'], *inv['globs'], *inv['hash_sources']]:
    health.fixed_path(name)
for dest, src in inv['hash_sources'].items():
    assert (ROOT/src).is_file(), src
    assert '$pkgdir'+dest in recipes, 'missing protected install: '+dest
core = (ROOT/'distribution/packages/blossom-core/PKGBUILD').read_text()
for dest in ('/usr/lib/blossom-os/protection-health.py', '/usr/share/blossom-os/security/inventory.json',
             '/usr/share/blossom-os/security/expected.json', '/usr/lib/systemd/system/blossom-protection-health@.service'):
    assert re.search(r'install -Dm0?644 [^\n]+"\$pkgdir'+re.escape(dest)+r'"', core), dest
assert '--build-manifest "$repo_root"' in core
for recipe in (ROOT/'distribution/packages').glob('*/PKGBUILD'):
    assert not re.search(r'\bchown\b[^\n]*\$pkgdir', recipe.read_text()), recipe
    for line in recipe.read_text().splitlines():
        if any(x in line for x in ('polkit-1/', 'dbus-1/', 'model-profiles/', 'sudoers', 'pacman.conf')):
            assert not re.search(r'(?:chmod|install -\w*m)\s*0?[0-7]*[2367][0-7]\b', line), line
            assert '$pkgdir/home/' not in line and 'XDG_CONFIG_HOME' not in line, line
for name in ('build_arm64_development_image.sh', 'build_gnome_arm64_image.sh'):
    builder = (ROOT/'scripts/distribution'/name).read_text()
    assert 'protection-health.py --verify-installed /' in builder
    assert 'protection-health.py --add-hold /etc/pacman.conf' in builder
    if 'physical-rootfs/.' in builder:
        assert 'cp -a --no-preserve=ownership' in builder
assert 'protection-health.py --add-hold /etc/pacman.conf' in (ROOT/'scripts/distribution/build_physical_candidate.sh').read_text()
for name in ('distribution/archiso/pacman.conf', 'distribution/evidence/pacman-snapshot.conf'):
    text = (ROOT/name).read_text()
    held = {v for line in text.splitlines() if line.startswith('HoldPkg =') for v in line.split('=', 1)[1].split()}
    assert set(health.HOLD.split()) <= held
# Production security configuration is fixed, not a user preference lookup.
profile = (ROOT/'core/blossom-core/src/model_runtime.rs').read_text()
features = (ROOT/'core/blossom-core/src/model_runtime/provider_profile.rs').read_text()
assert '"/etc/blossom-os/model-profiles/active.json"' in profile
assert '"/etc/blossom-os/model-profiles/features.json"' in features
for filename in ('system/security/protection_health.py', 'system/security/blossom-protection-health@.service'):
    text = (ROOT/filename).read_text()
    assert 'XDG_CONFIG_HOME' not in text and "os.environ" not in text, filename
unit = (ROOT/'system/security/blossom-protection-health@.service').read_text()
for directive in ('User=%i', 'Group=%i', 'PrivateUsers=no', 'ProtectSystem=strict',
                  'ProtectHome=yes', 'PrivateTmp=yes', 'CapabilityBoundingSet=',
                  'NoNewPrivileges=yes', 'BindsTo=user@%i.service',
                  'BindReadOnlyPaths=/run/user/%i/bus:/run/blossom-protection-health-%i/bus'):
    assert directive in unit, directive
health.build_manifest(ROOT, inv)
print('Fixed security inventory, root-install recipes, HoldPkg and ARM64 verification hooks passed')

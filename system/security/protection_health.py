#!/usr/bin/python3
"""Fixed-path security inventory, package-build receipt and login health warning.

This reports configuration damage; it is not an independent root of trust.
No user-controlled configuration, policy repair or broker authorization occurs here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import time

INVENTORY = Path('/usr/share/blossom-os/security/inventory.json')
MANIFEST = Path('/usr/share/blossom-os/security/expected.json')
HOLD = 'pacman glibc blossom-core blossom-shell blossom-gnome-integration blossom-model-runtime'
MAX_BYTES = 1024 * 1024


def fixed_path(name):
    if not isinstance(name, str):
        raise ValueError('security path is not text')
    p = PurePosixPath(name)
    if not p.is_absolute() or len(p.parts) < 2 or p.parts[1] not in ('usr', 'etc') or '..' in p.parts:
        raise ValueError('security file outside /usr or /etc')
    return p


def trusted_bytes(path, root=Path('/')):
    """Check each ancestor as well as the file; never follow a config symlink."""
    relative = fixed_path(str(path))
    p = root
    for part in relative.parts[1:]:
        p = p / part
        s = p.lstat()
        if s.st_uid != 0 or s.st_mode & 0o022 or stat.S_ISLNK(s.st_mode):
            raise ValueError('unsafe owner, mode or symlink')
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid or s.st_gid or s.st_mode & 0o022:
            raise ValueError('not a root:root protected regular file')
        b = f.read(MAX_BYTES + 1)
        if len(b) > MAX_BYTES:
            raise ValueError('security config exceeds bound')
        return b


def compare_manifest(manifest, read=trusted_bytes):
    if not isinstance(manifest, dict) or set(manifest) != {'version', 'files'} or manifest['version'] != 1:
        raise ValueError('invalid security receipt')
    if not isinstance(manifest['files'], dict) or not 1 <= len(manifest['files']) <= 64:
        raise ValueError('invalid security receipt entries')
    failures = []
    for name, expected in manifest['files'].items():
        fixed_path(name)
        if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
            raise ValueError('invalid security digest')
        try:
            if hashlib.sha256(read(Path(name))).hexdigest() != expected:
                failures.append('changed ' + name)
        except (OSError, ValueError):
            failures.append('missing or unsafe ' + name)
    return failures


def build_manifest(repo, inventory):
    return {'version': 1, 'files': {
        dest: hashlib.sha256((repo / src).read_bytes()).hexdigest()
        for dest, src in inventory['hash_sources'].items()
    }}


def verify_installed(root, inventory):
    """Root-run image gate: all installed entries and parents must be protected."""
    failures = []
    paths = {root / str(fixed_path(n)).lstrip('/') for n in inventory['required']}
    paths.update(root / str(fixed_path(n)).lstrip('/') for n in inventory['hash_sources'])
    # Follow Pacman's declared includes too; a protected top-level config must
    # not delegate repository/security settings to a user-writable home file.
    pending = [root / 'etc/pacman.conf']
    seen = set()
    while pending:
        config = pending.pop()
        if config in seen:
            continue
        seen.add(config)
        if len(seen) > 64:
            failures.append('too many pacman includes')
            break
        try:
            for line in config.read_text().splitlines():
                match = re.match(r'^\s*Include\s*=\s*(\S+)', line)
                if match:
                    pattern = str(fixed_path(match[1]))
                    matches = list(root.glob(pattern.lstrip('/')))
                    if not matches:
                        raise ValueError('missing pacman include')
                    paths.update(matches)
                    pending.extend(matches)
        except (OSError, ValueError):
            failures.append('unsafe or missing pacman include')
    try:
        for line in (root / 'etc/sudoers').read_text().splitlines():
            match = re.match(r'^\s*(?:@|#)include(?:dir)?\s+(\S+)', line)
            if match:
                included = root / str(fixed_path(match[1])).lstrip('/')
                paths.add(included)
                if included.is_dir():
                    paths.update(included.rglob('*'))
    except (OSError, ValueError):
        failures.append('unsafe sudoers include')
    for name in inventory['trees']:
        p = root / str(fixed_path(name)).lstrip('/')
        if p.exists():
            paths.add(p)
            paths.update(p.rglob('*'))
    for pattern in inventory['globs']:
        fixed_path(pattern)
        for p in root.glob(pattern.lstrip('/')):
            paths.add(p)
            if p.is_dir() and not p.is_symlink():
                paths.update(p.rglob('*'))
    # A unit/drop-in symlink is permitted only if both link and target are
    # root-owned and the target remains inside /usr or /etc in the image.
    for original in sorted(paths):
        p = original
        try:
            # Check the link's containing path as well as its resolved target.
            for parent in original.parents:
                if parent == root:
                    break
                ps = parent.lstat()
                if not stat.S_ISDIR(ps.st_mode) or ps.st_uid or ps.st_mode & 0o022:
                    raise ValueError('unsafe original parent')
            for _ in range(8):
                s = p.lstat()
                if not stat.S_ISLNK(s.st_mode):
                    break
                if s.st_uid or s.st_gid:
                    raise ValueError('non-root symlink')
                target = os.readlink(p)
                if target == '/dev/null' and '/systemd/' in str(p) and p.suffix in ('.service', '.socket', '.target'):
                    # A root-owned systemd mask is a disabled unit, not a
                    # configuration read from /dev. Its containing dirs still
                    # must be protected; never unmask it as a "repair".
                    for parent in p.parents:
                        if parent == root:
                            break
                        ps = parent.lstat()
                        if not stat.S_ISDIR(ps.st_mode) or ps.st_uid or ps.st_mode & 0o022:
                            raise ValueError('unsafe mask parent')
                    p = None
                    break
                p = (root / target.lstrip('/')) if target.startswith('/') else p.parent / target
                p = Path(os.path.normpath(p))
                fixed_path('/' + str(p.relative_to(root)))
            else:
                raise ValueError('symlink chain too long')
            if p is None:
                continue
            s = p.lstat()
            if s.st_uid or s.st_mode & 0o022:
                raise ValueError('owner/mode')
            if not stat.S_ISDIR(s.st_mode) and (not stat.S_ISREG(s.st_mode) or s.st_gid):
                raise ValueError('not root:root regular file')
            for parent in [p.parent, *p.parents]:
                if parent == root or root not in parent.parents:
                    break
                ps = parent.lstat()
                if not stat.S_ISDIR(ps.st_mode) or ps.st_uid or ps.st_mode & 0o022:
                    raise ValueError('unsafe parent')
        except (OSError, ValueError):
            failures.append('unsafe or missing ' + str(original.relative_to(root)))
    try:
        m = json.loads(trusted_bytes(MANIFEST, root))
        if set(m['files']) != set(inventory['hash_sources']):
            raise ValueError('receipt inventory differs')
        failures.extend(compare_manifest(m, lambda p: trusted_bytes(p, root)))
        config = trusted_bytes(Path('/etc/pacman.conf'), root).decode()
        held = {p for line in config.splitlines() if line.strip().startswith('HoldPkg')
                for p in line.split('=', 1)[-1].split() if not p.startswith('#')}
        if not set(HOLD.split()) <= held:
            failures.append('pacman HoldPkg incomplete')
    except (OSError, ValueError, KeyError):
        failures.append('invalid receipt or pacman config')
    return failures


def add_hold(path):
    # Image/deploy operation only: keep every existing entry and repository.
    text = path.read_text()
    lines = text.splitlines()
    if not any(line.strip() == '[options]' for line in lines):
        raise ValueError('pacman options section missing')
    present = set()
    for line in lines:
        if re.match(r'^\s*HoldPkg\s*=', line):
            present.update(line.split('=', 1)[1].split('#', 1)[0].split())
    missing = [p for p in HOLD.split() if p not in present]
    if missing:
        at = next(i for i, line in enumerate(lines) if line.strip() == '[options]') + 1
        lines.insert(at, 'HoldPkg = ' + ' '.join(missing))
        path.write_text('\n'.join(lines) + '\n')
    path.chmod(0o644)
    os.chown(path, 0, 0)


def health(inventory):
    failures = []
    unit = f'blossom-shell-broker@{os.getuid()}.service'
    for _ in range(15):
        r = subprocess.run(['/usr/bin/systemctl', 'is-active', '--quiet', unit], timeout=5)
        if r.returncode == 0:
            break
        time.sleep(1)
    else:
        failures.append('broker inactive')
    try:
        manifest = json.loads(trusted_bytes(MANIFEST))
        if set(manifest['files']) != set(inventory['hash_sources']):
            raise ValueError('receipt inventory differs')
        failures.extend(compare_manifest(manifest))
    except (OSError, ValueError, KeyError):
        failures.append('security manifest missing or unsafe')
    for package in inventory['packages']:
        r = subprocess.run(['/usr/bin/pacman', '-Q', '--', package],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        if r.returncode:
            failures.append('missing package ' + package)
    return failures


def public_failures(failures):
    # Only code-owned labels cross the journal/notification boundary. Even a
    # damaged administrator file must not turn its text into an audit payload.
    messages = {
        'broker inactive': 'broker inactive',
        'security inventory missing or unsafe': 'security inventory missing or unsafe',
        'security manifest missing or unsafe': 'security manifest missing or unsafe',
        'health check command failed or timed out': 'health check command failed or timed out',
        'pacman HoldPkg incomplete': 'pacman HoldPkg incomplete',
        'unsafe or missing pacman include': 'Pacman security include invalid',
        'unsafe sudoers include': 'sudoers include invalid',
        'invalid receipt or pacman config': 'security receipt or Pacman config invalid',
        'too many pacman includes': 'Pacman include limit exceeded',
    }
    for path, label in (
        ('/usr/share/dbus-1/system.d/org.blossomos.Privileged1.conf', 'broker D-Bus policy'),
        ('/usr/share/dbus-1/system.d/org.blossomos.AppInstall1.conf', 'installer D-Bus policy'),
        ('/usr/share/polkit-1/actions/org.blossomos.shell.policy', 'broker approval action'),
        ('/usr/share/polkit-1/actions/org.blossomos.privileged1.policy', 'helper authorization action'),
        ('/usr/share/polkit-1/actions/org.blossomos.app-install.policy', 'installer authorization action'),
        ('/usr/lib/systemd/system/blossom-shell-broker@.service', 'broker unit'),
        ('/usr/lib/systemd/system/blossom-shell-broker@1000.service.d/60-gnome-guard.conf', 'GNOME guard drop-in'),
    ):
        messages['changed ' + path] = label + ' changed'
        messages['missing or unsafe ' + path] = label + ' missing or unsafe'
    result = []
    for failure in failures:
        message = messages.get(failure, 'security configuration ownership or integrity failed')
        if message not in result:
            result.append(message)
    return result


def report(failures):
    failures = public_failures(failures)
    # A separate structured journal audit event, available even if the broker
    # or its own chained audit is unavailable. No user content is recorded.
    print(json.dumps({'event': 'protection_health', 'healthy': not failures,
                      'reasons': failures}, separators=(',', ':')), flush=True)
    if failures:
        from gi.repository import Gio, GLib
        connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        connection.call_sync('org.freedesktop.Notifications', '/org/freedesktop/Notifications',
            'org.freedesktop.Notifications', 'Notify',
            GLib.Variant('(susssasa{sv}i)', ('Blossom', 0, 'dialog-warning',
                'Blossom protections are off: ' + '; '.join(failures)[:600],
                'Do not approve actions until an administrator checks this. Nothing was repaired.',
                [], {'urgency': GLib.Variant('y', 2), 'resident': GLib.Variant('b', True),
                     'transient': GLib.Variant('b', False)}, 0)),
            GLib.VariantType.new('(u)'), Gio.DBusCallFlags.NONE, 5000, None)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--build-manifest', type=Path)
    p.add_argument('--verify-installed', type=Path)
    p.add_argument('--add-hold', type=Path)
    args = p.parse_args()
    if sum(x is not None for x in vars(args).values()) > 1:
        p.error('choose one operation')
    if args.add_hold:
        add_hold(args.add_hold)
        return
    if args.build_manifest:
        inv = json.loads((args.build_manifest / 'system/security/inventory.json').read_text())
        print(json.dumps(build_manifest(args.build_manifest, inv), sort_keys=True, indent=2))
        return
    try:
        inv = json.loads(trusted_bytes(INVENTORY, args.verify_installed or Path('/')))
        failures = verify_installed(args.verify_installed, inv) if args.verify_installed else health(inv)
    except (OSError, ValueError, KeyError, TypeError):
        failures = ['security inventory missing or unsafe']
    except subprocess.SubprocessError:
        failures = ['health check command failed or timed out']
    if args.verify_installed:
        print(json.dumps({'security_config_failures': public_failures(failures)}, sort_keys=True))
    else:
        report(failures)
    raise SystemExit(bool(failures))


if __name__ == '__main__':
    main()

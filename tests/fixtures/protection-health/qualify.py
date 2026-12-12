#!/usr/bin/python3
"""Root-run, test-only GNOME fault probe; never installed in a product image."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


def run(args, expected=0):
    r = subprocess.run(args, text=True, capture_output=True, timeout=45)
    if expected is not None and r.returncode != expected:
        raise RuntimeError(r.stdout + r.stderr)
    return r


def check():
    r = run(['/usr/bin/systemctl', 'restart', 'blossom-protection-health@1000.service'], None)
    invocation = run(['/usr/bin/systemctl', 'show', 'blossom-protection-health@1000.service',
                      '-p', 'InvocationID', '--value']).stdout.strip()
    lines = run(['/usr/bin/journalctl', '_SYSTEMD_INVOCATION_ID='+invocation,
                 '--no-pager', '-o', 'cat']).stdout.splitlines()
    events = [json.loads(s) for s in lines if s.startswith('{"event":"protection_health"')]
    if len(events) != 1 or any('Traceback' in s or 'GError' in s for s in lines):
        raise RuntimeError('missing health event or notification delivery failed: '+repr(lines))
    return r.returncode, events[0]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    assert os.geteuid() == 0
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    before, healthy = check()
    assert before == 0 and healthy['healthy'], healthy
    server = run(['/usr/sbin/runuser', '-u', 'blossom', '--', '/usr/bin/env',
                  'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus',
                  '/usr/bin/gdbus', 'call', '--session', '--dest', 'org.freedesktop.Notifications',
                  '--object-path', '/org/freedesktop/Notifications', '--method',
                  'org.freedesktop.Notifications.GetServerInformation']).stdout.strip()
    assert 'gnome-shell' in server, server
    policy = Path('/usr/share/dbus-1/system.d/org.blossomos.Privileged1.conf')
    backup = policy.with_name(policy.name+'.blossom-health-test')
    assert not backup.exists()
    digest = hashlib.sha256(policy.read_bytes()).hexdigest()
    result = {'healthy': healthy, 'notification_server': server}
    try:
        policy.rename(backup)
        code, broken = check()
        assert code != 0 and not broken['healthy'], broken
        assert 'broker D-Bus policy missing or unsafe' in broken['reasons'], broken
        result['broken'] = broken
        (args.output/'phase').write_text('broken-notification-visible\n')
        # Allow a screenshot of the real GNOME critical/resident notification.
        time.sleep(20)
    finally:
        if backup.exists():
            backup.rename(policy)
    assert hashlib.sha256(policy.read_bytes()).hexdigest() == digest
    code, restored = check()
    assert code == 0 and restored['healthy'], restored
    result['restored'] = restored
    result['policy_sha256'] = digest
    result['policy_contents_unchanged'] = True
    (args.output/'proof.json').write_text(json.dumps(result, indent=2)+'\n')
    (args.output/'phase').write_text('restored-and-healthy\n')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()

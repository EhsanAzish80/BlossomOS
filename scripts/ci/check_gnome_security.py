#!/usr/bin/env python3
"""Native presentation/session security facts, independent of retired units."""
from pathlib import Path
import runpy
ROOT=Path(__file__).resolve().parents[2]

def require(ok,message):
    if not ok:raise SystemExit(message)

def main():
    native=ROOT/'system/gnome'
    guard=(native/'blossom-gnome-approval-guard.service').read_text()
    for value in ('Type=exec','Restart=on-failure','RestartSec=1',
                  'NoNewPrivileges=yes','ProtectSystem=strict','ProtectHome=yes',
                  'PrivateTmp=yes','CapabilityBoundingSet=','RestrictAddressFamilies=AF_UNIX',
                  'ExecStart=/usr/lib/blossom-os/gnome-approval-session-guard'):
        require(value in guard,'native session/recovery boundary missing: '+value)
    binding=(native/'gnome-broker.conf').read_text()
    for value in ('BindsTo=blossom-gnome-approval-guard.service',
                  'ExecCondition=/usr/bin/test -f /run/blossom-gnome-approval/unlocked',
                  'ExecStart=/usr/lib/blossom-os/blossom-gnome-broker'):
        require(value in binding,'native broker lifetime boundary missing: '+value)
    package=(ROOT/'distribution/packages/blossom-gnome-integration/PKGBUILD').read_text()
    shell=(ROOT/'distribution/packages/blossom-shell/PKGBUILD').read_text()
    require("'gnome-shell'" in package and "'polkit'" in shell,
            'native session authentication agent dependencies missing')
    require('gnome-approval-session-guard' in package and 'gnome-broker.conf' in package,
            'native session guard must ship')
    entry=(native/'org.blossomos.AskBlossom.desktop').read_text()
    require('Exec=/usr/lib/blossom-os/blossom-gnome-client\n' in entry,
            'frontend must launch only its fixed installed executable')
    host=(native/'gnomemain.cpp').read_text()
    require('QApplication app(argc, argv)' in host,'standard accessible Qt runtime missing')
    require('file:///usr/share/blossom-os/gnome/GnomeHost.qml' in host,
            'frontend must load only root-owned installed QML')
    for text in (entry,host,guard):
        for forbidden in ('sudo','pkexec','/bin/sh','bash -c'):
            require(forbidden not in text,'native presentation gained elevation/shell authority')
    cue=(native/'approval@blossomos.local/extension.js').read_text()
    require('ReadApprovalPending1' in cue and 'reactive: false' in cue and 'can_focus: false' in cue,
            'native cue must be broker-driven and noninteractive')
    # Execute the real guard/policy regressions, including lock/session loss.
    import sys,unittest
    sys.path.insert(0,str(ROOT))
    tests=unittest.defaultTestLoader.loadTestsFromName('tests.test_gnome_lock_policy')
    require(unittest.TextTestRunner(verbosity=0).run(tests).wasSuccessful(),
            'native guard or PAM policy regression')
if __name__=='__main__':main()

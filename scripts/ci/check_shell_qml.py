#!/usr/bin/env python3
"""GNOME display-only input and full-disclosure approval presentation."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def require(ok,message):
    if not ok:raise SystemExit(message)
def main():
    native=ROOT/'system/gnome'
    card=(native/'GnomeApprovalCard.qml').read_text()
    host=(native/'GnomeHost.qml').read_text()
    qml=card+'\n'+host
    for forbidden in ('Process','FileView','Socket','QDBus','approval_token','audit_id','sudo','pkexec','systemctl','/bin/sh'):
        require(forbidden not in qml,'forbidden QML authority: '+forbidden)
    require('elide:' not in card,'approval security fields must never elide exact values')
    for name in ('Original request','Full destination','Destination folder','Complete proposed content','Proposal source'):
        require('Accessible.name: "'+name+'"' in card,'exact-effect disclosure missing: '+name)
    for text in ('broker.preview.user_request','broker.preview.content','preview.content_bytes','Text.WrapAnywhere','TextEdit.WrapAnywhere','readOnly: true','TextEdit.PlainText'):
        require(text in card,'full-disclosure control missing: '+text)
    require(card.count('text: "Approve"')==1,'approval control drift')
    require('text: "🔒 Blossom approval"' in card,'fixed approval identity missing')
    require('Theme.' not in card,'approval must remain independent of application theme')
    require('BlossomBroker.approveOnce()' in host,'closed approve action missing')
    require('card.broker.deny()' in card and 'BlossomBroker.deny()' in host,'cancel/Escape must deny')
    require('focusCancel()' in host and 'cancelButton.forceActiveFocus()' in card,'safe decision focus missing')
    require('sequence: "Escape"' in host and 'onClosing:' in host,'Escape and window close handling missing')
    require('import "Appearance" as AppStyle' in host,'private application appearance missing')
    cue=(native/'approval@blossomos.local/extension.js').read_text()
    for text in ('ReadApprovalPending1','addTopChrome','reactive: false','can_focus: false'):
        require(text in cue,'GNOME trusted cue missing: '+text)
if __name__=='__main__':main()

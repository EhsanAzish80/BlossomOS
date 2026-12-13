import configparser
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class GnomeShortcutStatusTests(unittest.TestCase):
    def test_shortcut_defaults_and_registration(self):
        config = configparser.ConfigParser()
        config.read(ROOT / 'system/gnome/90-blossom-gnome.gschema.override')
        self.assertEqual(config['org.blossomos.launcher']['blossom-command-bar'], "['<Super>space']")
        self.assertEqual(config['org.gnome.desktop.wm.keybindings']['switch-input-source'], "['XF86Keyboard']")
        self.assertIn('<Shift><Super>space', config['org.gnome.desktop.wm.keybindings']['switch-input-source-backward'])
        schema = ET.parse(ROOT / 'system/gnome/org.blossomos.launcher.gschema.xml')
        self.assertEqual(schema.find('.//key').attrib, {'name': 'blossom-command-bar', 'type': 'as'})
        launcher = (ROOT / 'system/gnome/launcher@blossomos.local/extension.js').read_text()
        self.assertIn("Main.wm.addKeybinding('blossom-command-bar'", launcher)
        self.assertIn('Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW', launcher)
        self.assertIn("Main.wm.removeKeybinding('blossom-command-bar')", launcher)
        self.assertNotIn('addToStatusArea', launcher)
        package = (ROOT / 'distribution/packages/blossom-gnome-integration/PKGBUILD').read_text()
        self.assertIn('$pkgdir/usr/share/glib-2.0/schemas/org.blossomos.launcher.gschema.xml', package)

    def test_pending_only_state_mapping(self):
        source = (ROOT / 'system/gnome/approval@blossomos.local/status.js').read_text()
        cases = '[[false,false],[true,false],[false,true],[true,true]].map(x=>m.indicatorState(...x))'
        node = shutil.which('node')
        if node:
            code = 'const m = await import("data:text/javascript," + encodeURIComponent(' + json.dumps(source) + ')); console.log(JSON.stringify(' + cases + '));'
            result = subprocess.run([node, '--input-type=module', '-e', code], check=True, capture_output=True, text=True)
        else:
            gjs = shutil.which('gjs')
            self.assertIsNotNone(gjs, 'Node or GNOME GJS is required to exercise the state mapper')
            with tempfile.TemporaryDirectory() as directory:
                script = Path(directory) / 'status-test.mjs'
                module = (ROOT / 'system/gnome/approval@blossomos.local/status.js').as_uri()
                script.write_text('import * as m from ' + json.dumps(module) + '; print(JSON.stringify(' + cases + '));')
                result = subprocess.run([gjs, '-m', str(script)], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout), ['idle', 'pending', 'locked', 'locked'])

    def test_indicator_reuses_the_window_owner_and_never_approves_or_undoes(self):
        code = (ROOT / 'system/gnome/approval@blossomos.local/extension.js').read_text()
        self.assertIn("Main.panel.addToStatusArea('blossom-status'", code)
        self.assertIn("this._statusLabel.text = state === 'pending' ? '1 approval waiting' : ''", code)
        self.assertIn("this._button.visible = state !== 'locked'", code)
        self.assertIn("indicatorState(live, Main.sessionMode.isLocked || Main.sessionMode.isGreeter)", code)
        self.assertIn('Main.activateWindow(windows[0])', code)
        self.assertIn("'org.blossomos.AskBlossom.Window'", code)
        self.assertIn("'org.blossomos.AskBlossom', 'Activate'", code)
        for forbidden in ('SubmitDecision1', 'UndoLatestCreate1', 'StartAgentTurn1', 'ReadActivity1', 'preview.content'):
            self.assertNotIn(forbidden, code)
        host = (ROOT / 'system/gnome/GnomeHost.qml').read_text()
        self.assertIn('onClicked: BlossomBroker.undoLatestCreate()', host)


if __name__ == '__main__':
    unittest.main()

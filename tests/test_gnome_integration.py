import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class GnomeIntegrationContractTests(unittest.TestCase):
    def test_cue_uses_only_the_authenticated_pending_deadline(self):
        code = (ROOT / 'system/gnome/approval@blossomos.local/extension.js').read_text()
        self.assertIn("'ReadApprovalPending1'", code)
        self.assertIn("new GLib.Variant('(q)', [1])", code)
        self.assertIn("new GLib.VariantType('(t)')", code)
        self.assertIn('owner !== this._owner', code)
        self.assertIn('this._until >= Date.now()', code)
        self.assertNotIn('preview_sha256', code)
        self.assertIn('addTopChrome', code)
        self.assertIn('!Main.sessionMode.isLocked', code)
        self.assertIn('reactive: false', code)
        self.assertIn('trackFullscreen: false', code)
        meta = json.loads((ROOT / 'system/gnome/approval@blossomos.local/metadata.json').read_text())
        self.assertEqual(meta['session-modes'], ['user'])

    def test_qualification_agent_substitution_is_excluded_from_the_package(self):
        package = (ROOT / 'distribution/packages/blossom-gnome-integration/PKGBUILD').read_text()
        self.assertIn('approval@blossomos.local', package)
        self.assertNotIn('missing-agent@blossomos.test', package)
        builder = (ROOT / 'scripts/distribution/build_gnome_arm64_image.sh').read_text()
        self.assertIn('unshare --mount --propagation private', builder)
        self.assertIn("'*missing-agent*'", builder)
        self.assertIn("'*qualification*'", builder)
        self.assertIn('AutomaticLoginEnable=False', builder)
        self.assertIn("usermod --password '!' root", builder)
        self.assertIn("usermod --password '!' blossom", builder)

    def test_cue_palette_has_readable_contrast(self):
        def luminance(rgb):
            channels = [int(rgb[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            channels = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
            return sum(a * b for a, b in zip(channels, (.2126, .7152, .0722)))
        self.assertGreaterEqual((luminance('ffffff') + .05) / (luminance('213b33') + .05), 4.5)

    def test_launcher_has_no_approval_authority(self):
        root = ROOT / 'system/gnome/launcher@blossomos.local'
        code = (root / 'extension.js').read_text()
        self.assertIn("Gio.DesktopAppInfo.new('org.blossomos.AskBlossom.desktop')", code)
        self.assertIn("'org.blossomos.AskBlossom.Window'", code)
        for forbidden in ['org.blossomos.Shell1', 'SubmitDecision1', 'StartAgentTurn1', 'AskBlossom1']:
            self.assertNotIn(forbidden, code)
        self.assertNotIn('spawn', code)
        self.assertIn('Main.sessionMode.isLocked', code)
        self.assertIn('Main.sessionMode.isGreeter', code)
        self.assertIn("Main.wm.removeKeybinding('blossom-command-bar')", code)
        self.assertEqual(json.loads((root / 'metadata.json').read_text())['session-modes'], ['user'])
        desktop = (ROOT / 'system/gnome/org.blossomos.AskBlossom.desktop').read_text()
        self.assertIn('Icon=org.blossomos.AskBlossom', desktop)

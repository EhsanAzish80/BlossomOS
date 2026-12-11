import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class CompactApprovalContract(unittest.TestCase):
    def test_approval_uses_only_the_broker_preview(self):
        card = (ROOT / 'system/gnome/GnomeApprovalCard.qml').read_text()
        self.assertIn('broker.preview.destination', card)
        self.assertIn('broker.preview.content', card)
        self.assertNotIn('Text.Elide', card)
        self.assertNotIn('maximumLineCount', card)
        self.assertIn('TextEdit.PlainText', card)
        self.assertIn('TextEdit.WrapAnywhere', card)
        self.assertIn('card.broker.deny()', card)
        self.assertNotIn('requestAgentTurn', card)

    def test_password_handover_hides_bar_before_existing_approval_call(self):
        host = (ROOT / 'system/gnome/GnomeHost.qml').read_text()
        action = host.split('onApproveRequested: {', 1)[1].split('}', 1)[0]
        self.assertLess(action.index('host.hide()'), action.index('BlossomBroker.approveOnce()'))
        self.assertIn('readOnly: host.pending', host)
        self.assertNotIn('ApprovalPanel {', host)
        self.assertIn('GnomeApprovalCard {', host)

    def test_card_is_packaged_and_text_contrast_is_readable(self):
        self.assertIn('GnomeApprovalCard.qml', (ROOT / 'distribution/packages/blossom-gnome-integration/PKGBUILD').read_text())
        def lum(value):
            parts = [int(value[n:n+2],16)/255 for n in (0,2,4)]
            return sum(weight * (v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4) for weight,v in zip((.2126,.7152,.0722),parts))
        for text in ('dbe5f5','f4f7fb','b9c7d8'):
            self.assertGreaterEqual((lum(text)+.05)/(lum('171d27')+.05),4.5)

if __name__ == '__main__': unittest.main()

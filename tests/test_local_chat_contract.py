import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class LocalChatContract(unittest.TestCase):
 def test_plain_text_ui_and_ephemeral_context(self):
  q=(ROOT/'system/gnome/GnomeHost.qml').read_text()
  self.assertIn('BlossomBroker.askBlossom(prompt.text)',q)
  self.assertIn('textFormat: TextEdit.PlainText',q)
  self.assertIn('BlossomBroker.clearChat()',q)
  self.assertIn(': "Ask"',q)
 def test_runtime_is_bound_to_desktop_not_action_opt_in(self):
  p=(ROOT/'distribution/packages/blossom-model-runtime/PKGBUILD').read_text()
  self.assertIn('blossom-shell-broker@.service.d/chat-runtime.conf',p)
  d=(ROOT/'system/model-runtime/packaging/chat-runtime.conf').read_text()
  self.assertIn('blossom-model-llama-cpp.service blossom-model-gateway.service',d)
  self.assertNotIn('BLOSSOM_MODEL_ROUTING',d)
 def test_production_chat_uses_text_only_client(self):
  s=(ROOT/'system/shell-service/src/session_bus.rs').read_text()
  self.assertIn('.with_chat_provider(infer_installed_chat)',s)
  self.assertIn('.infer_text(&id, messages, 120_000)',s)
  self.assertIn('DirectWorkspaceCreateParse::Invalid',s)

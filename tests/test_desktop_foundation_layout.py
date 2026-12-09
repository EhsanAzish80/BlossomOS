import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SHELL = (ROOT / "system/shell/qml/shell.qml").read_text(encoding="utf-8")


class DesktopFoundationLayoutTests(unittest.TestCase):
    def test_qml_object_blocks_are_not_semicolon_terminated(self):
        self.assertNotIn("};", SHELL)

    def test_reserved_surfaces_fit_supported_logical_sizes(self):
        top = int(re.search(r"implicitHeight: (\d+)\n\s+exclusiveZone: 52", SHELL).group(1))
        dock = SHELL.split("id: dock\n", 1)[1].split('WlrLayershell.namespace: "blossom-dock"', 1)[0]
        dimensions = re.search(
            r"implicitWidth:\s*Math\.min\(\s*(\d+),\s*(\d+)\s*\+\s*"
            r"Math\.min\(\s*(\d+),\s*openWindows\.count\s*\)\s*\*\s*(\d+)\s*\)", dock)
        self.assertIsNotNone(dimensions, "dock width must grow with a bounded number of windows")
        cap, base, slots, step = map(int, dimensions.groups())
        self.assertGreaterEqual(slots, 1)
        self.assertGreater(step, 0)
        self.assertGreater(cap, base)
        dock_width = min(cap, base + slots * step)
        dock_height = int(re.search(r"implicitHeight: (\d+)\n\s+exclusiveZone: 92", SHELL).group(1))
        for width, height in ((1280, 720), (1920, 1080), (1440, 900)):
            with self.subTest(width=width, height=height):
                self.assertLessEqual(dock_width + 48, width)
                self.assertLess(top + dock_height + 180, height)

    def test_primary_output_does_not_duplicate_desktop_surfaces(self):
        self.assertIn("readonly property var desktopScreens", SHELL)
        self.assertIn("? [Quickshell.screens[0]] : []", SHELL)
        groups = SHELL.split("\n    Variants {")[1:]
        primary_layers = set()
        for group in groups:
            self.assertRegex(group, r"^\s*model:\s*root\.desktopScreens\s+PanelWindow\s*\{")
            first_layer = group.split("WlrLayershell.namespace:", 1)
            self.assertRegex(first_layer[0], r"screen:\s*modelData\b")
            primary_layers.add(first_layer[1].split('"')[1])
        self.assertEqual(len(groups), len(primary_layers))
        self.assertTrue({"blossom-background", "blossom-top-bar", "blossom-dock", "blossom-welcome",
                         "blossom-system-confirmation", "blossom-approval-trust-cue"} <= primary_layers)
        self.assertRegex(SHELL, r"ApplicationsPanel\s*\{\s*screen:\s*topBar\.screen")
        self.assertRegex(SHELL, r"id:\s*dockMenu\s+screen:\s*dock\.screen")

    def test_desktop_and_live_installer_are_distinct(self):
        self.assertIn('WlrLayershell.namespace: "blossom-background"', SHELL)
        self.assertIn("exclusionMode: ExclusionMode.Ignore", SHELL)
        self.assertIn('WlrLayershell.namespace: "blossom-top-bar"', SHELL)
        self.assertIn('WlrLayershell.namespace: "blossom-dock"', SHELL)
        self.assertIn("visible: BlossomBroker.liveEnvironment", SHELL)
        self.assertIn('text: "Continue to desktop"', SHELL)
        self.assertIn('placeholderText: "What should Blossom do?"', SHELL)
        self.assertIn('background: Rectangle {\n                                    color: "transparent"', SHELL)
        self.assertIn("BlossomBroker.requestAgentTurn(agentPrompt.text)", SHELL)
        self.assertIn('text: BlossomBroker.state === "requesting" ? "Request sent', SHELL)
        self.assertIn("ApprovalPanel {}", SHELL)
        self.assertIn('BlossomBroker.failureReason + " Nothing was applied."', SHELL)
        self.assertIn('"Request failed closed · " + BlossomBroker.failureReason', SHELL)

    def test_window_recovery_is_discoverable(self):
        self.assertIn("Super+Tab switches windows", SHELL)
        self.assertIn("Super+Q closes the active window", SHELL)
        self.assertIn("BlossomBroker.desktopMessage", SHELL)
        self.assertIn('sequence: "Escape"', SHELL)

    def test_destructive_session_confirmations_are_centered(self):
        self.assertIn('WlrLayershell.namespace: "blossom-system-confirmation"', SHELL)
        self.assertIn("anchors.centerIn: parent", SHELL)
        self.assertIn('text: "Save your work before continuing."', SHELL)

    def test_top_bar_exposes_normal_system_controls(self):
        for label in ("Network ", "Sound", "Bluetooth", "Quick settings", "Wi-Fi & Ethernet", "Do not disturb", "Log Out"):
            self.assertIn(label, SHELL)
        for action in ("openNetworkSettings", "openAudioSettings", "openBluetoothSettings", "toggleAudioMute", "setOutputVolume", "toggleDoNotDisturb", "logOut"):
            self.assertIn(f"BlossomBroker.{action}", SHELL)

    def test_onboarding_is_service_owned_and_dismissible(self):
        self.assertIn("BlossomBroker.onboardingRequired", SHELL)
        self.assertIn("BlossomBroker.dismissOnboarding()", SHELL)
        self.assertNotIn("root.welcomeVisible = false", SHELL)
        self.assertIn("!root.installerOpened", SHELL)
        self.assertIn('BlossomBroker.desktopMessage === "Opened installer."', SHELL)
        self.assertIn('BlossomBroker.desktopMessage.startsWith("Could not")', SHELL)


if __name__ == "__main__":
    unittest.main()

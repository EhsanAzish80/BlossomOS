#!/usr/bin/env python3
"""Validate that the Phase 6 QML remains a narrow presentation surface."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT / "system" / "shell"
QML = SHELL / "qml"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def relative_luminance(hex_color: str) -> float:
    channels = [int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
              for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first: str, second: str) -> float:
    high, low = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def legacy_desktop_main() -> None:
    expected = {"shell.qml", "quickshell.qml", "CommandBar.qml", "ApplicationsPanel.qml", "Settings.qml", "SecurityHost.qml", "wallpaper.svg", "ApprovalPanel.qml", "ActivityPanel.qml", "SecurityField.qml", "BlossomButton.qml", "BlossomIconButton.qml", "BlossomDockItem.qml", "BlossomWindowDockItem.qml", "BlossomMenuItem.qml", "icon-apps.svg", "icon-files.svg", "icon-browser.svg", "icon-terminal.svg", "icon-agent.svg", "README.md", "Petal"}
    require({path.name for path in QML.iterdir()} == expected, "unexpected QML surface")
    qml = "\n".join((QML / name).read_text() for name in expected if name.endswith(".qml"))
    petal = QML / "Petal"
    petal_files = {str(path.relative_to(petal)) for path in petal.rglob("*") if path.is_file()}
    require({"qmldir", "Theme.qml"} <= petal_files, "Petal design tokens are missing")
    require(all(name in {"qmldir", "Theme.qml"} or
                (name.startswith("icons/") and name.endswith(".svg"))
                for name in petal_files), "unexpected Petal design-token surface")
    theme = (petal / "Theme.qml").read_text()
    require("pragma Singleton" in theme and "import Blossom.Shell" not in theme and
            "function " not in theme, "Petal must stay presentation-only tokens")
    qml += "\n" + theme
    colors = dict(re.findall(r"readonly property color (\w+): \"(#[0-9a-fA-F]{6})\"", theme))
    for foreground, background in (
        ("text", "base"),
        ("textSecondary", "base"),
        ("text", "surface"),
        ("textSecondary", "surface"),
        ("text", "raised"),
        ("textSecondary", "raised"),
        ("verified", "surface"),
        ("decision", "surface"),
        ("blossom", "surface"),
    ):
        require(contrast_ratio(colors[foreground], colors[background]) >= 4.5,
                f"Petal contrast below 4.5:1: {foreground} on {background}")
    require("placeholderTextColor: Theme.textSecondary" in qml,
            "command input placeholder must use a contrast-qualified token")
    for field in [
        "Operation",
        "Purpose",
        "Executable",
        "Arguments",
        "Capability",
        "Resource scope",
        "Filesystem",
        "Network",
        "Privilege",
        "Expected side effects",
        "Approval",
        "Expires at (ms)",
        "Request ID",
        "Preview SHA-256",
    ]:
        require(f'label: "{field}"' in qml, f"missing security field: {field}")
    for action in [
        "BlossomBroker.requestSystemUname()",
        "BlossomBroker.requestAgentTurn(agentPrompt.text)",
        "broker.approveOnce()",
        "broker.deny()",
        "broker.cancelPending()",
        "BlossomBroker.refreshActivity()",
        "BlossomBroker.openFiles()",
        "BlossomBroker.openBrowser()",
        "BlossomBroker.openNetworkSettings()",
        "BlossomBroker.openAudioSettings()",
    ]:
        require(action in qml, f"missing closed UI action: {action}")
    for forbidden in [
        "Process",
        "FileView",
        "Socket",
        "Hyprland.dispatch",
        "QDBus",
        "approval_token",
        "audit_id",
        "sudo",
        "pkexec",
        "systemctl",
        "/bin/sh",
    ]:
        require(forbidden not in qml, f"forbidden QML authority: {forbidden}")
    require(qml.count('text: "Approve once"') == 1, "approve control drift")
    require("Keys.onEscapePressed" in qml, "Escape must cancel pending approval")
    require('sequence: "Escape"' in qml, "approval must provide a window Escape shortcut")
    require("autoRepeat: false" in qml, "Escape cancellation must not auto-repeat")
    require("denyButton.forceActiveFocus(Qt.ActiveWindowFocusReason)" in qml,
            "approval must acquire the safe decision control as its focus target")
    require("requestActivate()" in qml, "approval window must request activation when shown")
    require("Qt.ApplicationModal" in qml, "approval must request application-modal keyboard focus")
    require("onClosing:" in qml,
            "standard Qt window close must cancel pending approval")
    security_qml = "\n".join((QML / name).read_text() for name in ("SecurityHost.qml", "ApprovalPanel.qml", "SecurityField.qml"))
    require("elide:" not in security_qml,
            "approval preview security fields must never elide exact values")
    for required in [
        'Accessible.name: "Original request"',
        'Accessible.name: "Full destination"',
        'Accessible.name: "Destination folder"',
        'Accessible.name: "Content byte length"',
        'Accessible.name: "Complete proposed content"',
        'Accessible.name: "Proposal source"',
        "Text.WrapAnywhere",
        "TextEdit.WrapAnywhere",
        "broker.preview.user_request",
        "broker.preview.content",
    ]:
        require(required in security_qml,
                f"exact-effect approval disclosure missing: {required}")
    require("PanelWindow" not in security_qml,
            "security controls must not use the inaccessible proxy-window hierarchy")
    approval_qml = (QML / "ApprovalPanel.qml").read_text()
    require('text: "🔒  Blossom approval · drawn by the system broker"' in approval_qml,
            "approval must identify the fixed system-broker surface")
    require('import "Petal"' not in approval_qml and "Theme." not in approval_qml,
            "approval presentation must remain independent from the Petal theme")
    shell = (QML / "shell.qml").read_text()
    for required in (
        'WlrLayershell.namespace: "blossom-approval-trust-cue"',
        '["waiting", "submitting"].includes(BlossomBroker.state)',
        'text: "🔒  Blossom approval pending · verify the system-broker header"',
        "WlrLayer.Overlay",
        "focusable: false",
    ):
        require(required in shell,
                f"broker-backed approval trust cue missing: {required}")
    window_item = (QML / "BlossomWindowDockItem.qml").read_text()
    require("implicitHeight: Math.min(powerActions.implicitHeight" in shell
            and "topBar.screen.height - topBar.height" in shell
            and "contentHeight: powerActions.implicitHeight" in shell,
            "the power menu must fit its actions or scroll on small displays")
    require("enabled: !!toplevel" in window_item and "if (!toplevel)" in window_item
            and "control.toplevel." not in window_item,
            "a closing window must disable its dock item and tolerate a missing toplevel")
    for required in (
        "model: ToplevelManager.toplevels",
        "toplevel.activate()",
        "toplevel.minimized = true",
        "root.dockWindowTarget.close()",
        "onMenuRequested:",
        "root.dockWindowMenuX = openWindows.x + x + width / 2",
        "root.dockWindowTarget = modelData",
    ):
        require(required in qml,
                f"dock window-management contract missing: {required}")
    require("acceptedButtons: Qt.RightButton" in window_item,
            "dock window controls must be reachable from a right-click menu")
    for required in (
        "Qt.Key_Menu",
        "Qt.Key_F10",
        "Qt.ShiftModifier",
    ):
        require(required in window_item,
                f"context-menu keyboard opening is missing: {required}")
    menu_item = (QML / "BlossomMenuItem.qml").read_text()
    require("implicitHeight: 38" in menu_item and "horizontalAlignment: Text.AlignLeft" in menu_item,
            "context menus must use compact native-style rows")
    require('text: "Close Window"' in shell and "height: 94" in shell,
            "dock window menu must remain compact")
    require("Accessible.role: Accessible.MenuItem" in menu_item,
            "context-menu rows must expose their menu role to AT-SPI")
    require("visible: root.dockWindowTarget !== null && root.dockWindowMenuOwner === dock && !root.approvalBusy" in shell
            and "if (root.approvalBusy)" in shell,
            "dock menu must never open or hold keyboard focus during approval")
    require(re.search(r'PanelWindow\s*\{\s*id:\s*dockMenu\b', shell) is not None
            and "Accessible.role: Accessible.PopupMenu" in shell
            and 'Accessible.name: "Window controls"' in shell,
            "dock menu needs an AT-SPI-visible window and a named menu container")
    for required in (
        "Qt.Key_Down",
        "Qt.Key_Up",
        "Qt.Key_Escape",
        "root.dockWindowTarget = null",
        "minimizeWindowItem.forceActiveFocus",
    ):
        require(required in shell,
                f"context-menu keyboard contract missing: {required}")
    busy_close = re.search(
        r"if \(busy\) \{\s*//.*?root\.dockWindowTarget = null",
        shell,
        re.DOTALL,
    )
    require(busy_close is not None,
            "context menus must close before approval can begin")
    forbidden_menu_calls = (
        "requestAgentTurn",
        "beginAgentTurn",
        "StartAgentTurn",
        "queryCommands",
    )
    for forbidden in forbidden_menu_calls:
        require(forbidden not in menu_item and forbidden not in window_item,
                f"context menus must not start agent work: {forbidden}")
    lock_screen = (SHELL / "lock" / "shell.qml").read_text()
    for required in (
        "WlSessionLock {",
        "WlSessionLockSurface {",
        'config: "blossom-lock"',
        "result === PamResult.Success",
        "Incorrect password. Try again in ",
        "retryDelay.running",
        "passwordMaskDelay: 0",
        'text: "Show password"',
        "showPassword.checked ? TextInput.Normal : TextInput.Password",
        "color: Theme.text",
        '["/usr/bin/systemctl", "suspend"]',
        '["/usr/bin/systemctl", "reboot"]',
        '["/usr/bin/systemctl", "poweroff"]',
        "result === PamResult.Failed || result === PamResult.MaxTries",
        "onSecureChanged:",
        'command: ["/usr/lib/blossom-os/blossom-lock-delay", "secure"]',
    ):
        require(required in lock_screen,
                f"protocol-backed lock-screen contract missing: {required}")
    for required in (
        'target: "lockscreen"',
        "BlossomBroker.cancelPending()",
        "root.dockWindowTarget = null",
        "commandBar.hide()",
        "BlossomBroker.lockScreen()",
    ):
        require(required in shell,
                f"lock preparation contract missing: {required}")
    command_bar = (QML / "CommandBar.qml").read_text()
    theme = (QML / "Petal" / "Theme.qml").read_text()
    require("property color on" not in theme,
            "Petal token names must not be parsed as QML signal handlers")
    require(re.search(
        r'if\s*\(root\.activityVisible\)\s*root\.agentHiddenForApproval\s*=\s*true',
        shell,
    ) is not None, "approval must remember an agent panel hidden for review")
    require(re.search(
        r'root\.agentHiddenForApproval\s*=\s*false\s*root\.activityVisible\s*=\s*true',
        shell,
    ) is not None, "finished approval must reopen the previously visible agent panel")
    require(re.search(
        r'\[\s*"waiting"\s*,\s*"submitting"\s*,\s*"cancelling"\s*\]'
        r'\.includes\(BlossomBroker\.state\)',
        shell,
    ) is not None, "approval must dismiss shell popups before presenting its standard Qt window")
    require("BlossomBroker.failureReason" in shell,
            "agent failure surface must report the bounded broker reason")
    require("import Quickshell.Io" in shell and 'target: "commandbar"' in shell and
            "function toggle(): void { commandBar.toggle() }" in shell,
            "command bar must export its compositor-neutral IPC shortcut")
    require("Process" not in shell and "FileView" not in shell and "Socket" not in shell,
            "Quickshell.Io may expose only the closed command-bar IPC handler")
    for required in (
        'text: "Open an app, find a file, or ask Blossom"',
        "input.clear()",
        'BlossomBroker.queryCommandBar("")',
        "BlossomBroker.queryCommandBar(input.text)",
        "BlossomBroker.queryCommandSuggestions()",
        "BlossomBroker.activateCommandRow(id)",
        'source: "Petal/icons/search.svg"',
        "WlrKeyboardFocus.Exclusive",
        "width: Math.min(720, parent.width - 48)",
        "closeForActivation()",
        "modelData.badges || []",
    ):
        require(required in command_bar, f"command-bar presentation contract missing: {required}")
    require('text: "Ask Blossom or open something"' not in command_bar,
            "command bar must not restore the obsolete heading")
    preview = command_bar.split("id: previewPanel", 1)[1].split("id: column", 1)[0]
    require("text: bar.previewText" in preview and "textFormat: Text.PlainText" in preview
            and not any(token in preview for token in ("TextEdit", "TextInput", "openUrl", "clipboard", "linkActivated")),
            "workspace file content must be an inert, read-only preview")
    require("clearPreview()" in command_bar.split("function hide()", 1)[1].split("function toggle()", 1)[0],
            "closing the command bar must discard its preview")
    require("selectAll()" not in command_bar,
            "command bar must not retain and select prompt history")
    require("#" not in command_bar and "Qt.rgba" not in command_bar,
            "command bar colors must come only from Petal tokens")
    require(shell.count("onClicked: commandBar.show()") == 2,
            "both Blossom flower controls must open the command bar")
    require("};" not in shell,
            "shell QML must not terminate grouped properties, child objects, or handlers with semicolons")
    for required in (
        "WlrLayer.Background",
        'WlrLayershell.namespace: "blossom-background"',
        'WlrLayershell.namespace: "blossom-top-bar"',
        'WlrLayershell.namespace: "blossom-dock"',
        'source: "wallpaper.svg"',
        'text: "Continue to desktop"',
        'text: "Activity"',
        "visible: BlossomBroker.liveEnvironment",
    ):
        require(required in shell, f"desktop foundation surface missing: {required}")
    require('ShellRoot {}' in (QML / "quickshell.qml").read_text(),
            "the pinned Quickshell runtime must remain independently loadable")
    require("Accessible.defaultButton: true" in qml,
            "denial must be the accessible default action")
    require(security_qml.count("Accessible.onPressAction") == 2,
            "both approval actions must support assistive activation")
    for snippet in [
        'Accessible.name: "Approval required"',
        'Accessible.description: "Deny this request without starting execution."',
        'Accessible.description: "Approve only this exact request for one execution."',
        'Accessible.description: "Request the fixed kernel identity diagnostic."',
        'Accessible.description: "Send this request to the local model through the Blossom gateway."',
        'Accessible.description: "Open the Blossom command bar."',
        'Accessible.name: "Blossom command"',
    ]:
        require(snippet in qml, f"missing accessibility contract: {snippet}")
    for target in ["approveButton", "denyButton"]:
        require(f"KeyNavigation.tab: {target}" in qml,
                f"missing deterministic keyboard navigation to {target}")
    require("Accessible.AlertMessage" in qml,
            "authoritative outcome state must be exposed as an accessibility alert")
    catalogue = (QML / "ApplicationsPanel.qml").read_text()
    for required in ("ApplicationsPanel {", "visible: root.launcherVisible && !root.approvalBusy"):
        require(required in shell, f"application panel wiring missing: {required}")
    for required in ("BlossomBroker.searchApplications(", "BlossomBroker.closeApplications()",
                     "BlossomBroker.activateApplication(", "model: BlossomBroker.applicationRows",
                     "icon.name: tile.modelData.icon", "Accessible.name: tile.modelData.name",
                     "Text.PlainText", "user_installed", "Keys.onDownPressed", "Keys.onEscapePressed"):
        require(required in catalogue, f"catalogue display contract missing: {required}")
    require("source: tile.modelData" not in catalogue and "requestAgentTurn" not in catalogue,
            "the app catalogue accepts only theme names and launches broker-issued rows")
    require(qml.count("Accessible.ignored: false") >= 6,
            "interactive and security content must remain in the accessibility tree")
    accessibility_test = (ROOT / "system" / "shell" / "tests" / "check_accessibility.py").read_text()
    for required in [
        'wait_for("Request kernel identity")',
        'wait_for("Approval required")',
        'wait_for("Deny")',
        'wait_for("Approve once")',
        "STATE_FOCUSED",
        "REQUIRED_PREVIEW_FIELDS",
        'require_alert("Status: denied")',
        'require_alert("Status: verified")',
        'wait_hidden("Approval required")',
        "STATE_ENABLED",
    ]:
        require(required in accessibility_test,
                f"missing installed accessibility assertion: {required}")
    probe_qml = (ROOT / "system" / "shell" / "tests" / "accessibility_probe.qml").read_text()
    probe_test = (ROOT / "system" / "shell" / "tests" / "check_accessibility_probe.py").read_text()
    require('text: "Standard Qt accessibility probe"' in probe_qml,
            "standard Qt accessibility control is missing")
    require("standard Qt accessibility probe passed" in probe_test,
            "standard Qt AT-SPI probe assertion is missing")
    workflow = (ROOT / ".github" / "workflows" / "phase6-installed-evidence.yml").read_text()
    require('pyatspi.Registry.getDesktop(0)' in workflow,
            "installed evidence must start AT-SPI before launching Quickshell")
    require('status org.a11y.Bus' in workflow,
            "installed evidence must verify the accessibility bus is available")
    require('check_accessibility_probe.py' in workflow,
            "installed evidence must isolate standard Qt from the shell runtime")
    require('/usr/lib/blossom-os/blossom-shell-ui' in workflow,
            "installed evidence must launch the dedicated accessible UI host")
    security_host = (QML / "SecurityHost.qml").read_text()
    for state in ["requesting", "waiting", "submitting", "cancelling"]:
        require(f'"{state}"' in shell,
                f"request control must be disabled while {state}")
    require("Qt.callLater(securityHost.restoreRequestFocus)" in security_host,
            "command focus must wait for the approval surface to unmap")


def main() -> None:
    expected={"SecurityHost.qml","ApprovalPanel.qml","SecurityField.qml","README.md"}
    require({path.name for path in QML.iterdir()}==expected, "retired desktop views must not return")
    qml="\n".join((QML/name).read_text() for name in expected if name.endswith(".qml"))
    for field in [
        "Operation",
        "Purpose",
        "Executable",
        "Arguments",
        "Capability",
        "Resource scope",
        "Filesystem",
        "Network",
        "Privilege",
        "Expected side effects",
        "Approval",
        "Expires at (ms)",
        "Request ID",
        "Preview SHA-256",
    ]:
        require(f'label: "{field}"' in qml, f"missing security field: {field}")
    for action in ["broker.approveOnce()", "broker.deny()", "broker.cancelPending()"]:
        require(action in qml, f"missing closed approval action: {action}")
    for forbidden in [
        "Process",
        "FileView",
        "Socket",
        "Hyprland.dispatch",
        "QDBus",
        "approval_token",
        "audit_id",
        "sudo",
        "pkexec",
        "systemctl",
        "/bin/sh",
    ]:
        require(forbidden not in qml, f"forbidden QML authority: {forbidden}")
    require(qml.count('text: "Approve once"') == 1, "approve control drift")
    require("Keys.onEscapePressed" in qml, "Escape must cancel pending approval")
    require('sequence: "Escape"' in qml, "approval must provide a window Escape shortcut")
    require("autoRepeat: false" in qml, "Escape cancellation must not auto-repeat")
    require("denyButton.forceActiveFocus(Qt.ActiveWindowFocusReason)" in qml,
            "approval must acquire the safe decision control as its focus target")
    require("requestActivate()" in qml, "approval window must request activation when shown")
    require("Qt.ApplicationModal" in qml, "approval must request application-modal keyboard focus")
    require("onClosing:" in qml,
            "standard Qt window close must cancel pending approval")
    security_qml = "\n".join((QML / name).read_text() for name in ("SecurityHost.qml", "ApprovalPanel.qml", "SecurityField.qml"))
    require("elide:" not in security_qml,
            "approval preview security fields must never elide exact values")
    for required in [
        'Accessible.name: "Original request"',
        'Accessible.name: "Full destination"',
        'Accessible.name: "Destination folder"',
        'Accessible.name: "Content byte length"',
        'Accessible.name: "Complete proposed content"',
        'Accessible.name: "Proposal source"',
        "Text.WrapAnywhere",
        "TextEdit.WrapAnywhere",
        "broker.preview.user_request",
        "broker.preview.content",
    ]:
        require(required in security_qml,
                f"exact-effect approval disclosure missing: {required}")
    require("PanelWindow" not in security_qml,
            "security controls must not use the inaccessible proxy-window hierarchy")
    approval_qml = (QML / "ApprovalPanel.qml").read_text()
    require('text: "🔒  Blossom approval · drawn by the system broker"' in approval_qml,
            "approval must identify the fixed system-broker surface")
    require('import "Petal"' not in approval_qml and "Theme." not in approval_qml,
            "approval presentation must remain independent from the Petal theme")

    native=(ROOT/"system/gnome/GnomeHost.qml").read_text()
    require('import "Appearance" as AppStyle' in native and "Petal" not in native,
            "Ask Blossom must use app-local appearance")
    cue=(ROOT/"system/gnome/approval@blossomos.local/extension.js").read_text()
    for required in ("ReadApprovalPending1","addTopChrome","reactive: false","can_focus: false"):
        require(required in cue, "GNOME trusted cue missing: "+required)
    import sys
    sys.path.insert(0,str(ROOT))
    from tests.test_gnome_only_desktop import NativeDesktop
    test=NativeDesktop()
    test.test_only_private_application_palette_is_installed()
    test.test_approval_remains_independent_and_untruncated()


if __name__ == "__main__":
    main()

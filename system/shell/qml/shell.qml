import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Blossom.Shell
import "Petal"

ShellRoot {
    id: root
    property bool launcherVisible: false
    onLauncherVisibleChanged: if (launcherVisible && commandBar.open) commandBar.hide()
    property bool welcomeVisible: BlossomBroker.onboardingRequired
    property bool activityVisible: false
    property bool agentHiddenForApproval: false
    property bool quickVisible: false
    property bool powerVisible: false
    property bool installerRequested: false
    property bool installerOpened: false
    property string installerFeedback: ""
    property string powerAction: ""
    readonly property bool approvalBusy: ["waiting", "submitting", "cancelling"].includes(BlossomBroker.state)
    property var dockWindowMenuOwner: null
    property var dockWindowTarget: null
    onDockWindowTargetChanged: if (dockWindowTarget === null) dockWindowMenuOwner = null
    property real dockWindowMenuX: 0
    property date clockNow: new Date()
    readonly property string clockText: {
        const prefs = BlossomBroker.clockPreferences
        const day = prefs.date === "iso" ? Qt.formatDate(clockNow, "yyyy-MM-dd")
            : prefs.date === "local" ? clockNow.toLocaleDateString(Qt.locale(), Locale.ShortFormat)
            : Qt.formatDate(clockNow, "ddd")
        return day + " " + Qt.formatTime(clockNow, prefs.time === "12h" ? "h:mm AP" : "HH:mm")
    }
    // QEMU Cocoa can briefly publish the same virtio scanout twice while
    // entering macOS fullscreen. Keep one coherent desktop surface set on
    // the primary output instead of stacking duplicate exclusive-zone bars.
    readonly property var desktopScreens: Quickshell.screens.length > 0
        ? [Quickshell.screens[0]] : []

    Timer { interval: 30000; running: true; repeat: true; onTriggered: root.clockNow = new Date() }
    Shortcut {
        sequence: "Escape"
        context: Qt.ApplicationShortcut
        onActivated: {
            root.launcherVisible = false
            root.activityVisible = false
            root.quickVisible = false
            root.powerVisible = false
            root.dockWindowTarget = null
            root.powerAction = ""
            commandBar.hide()
        }
    }
    IpcHandler {
        target: "commandbar"
        property bool opened: commandBar.open
        function toggle(): void { commandBar.toggle() }
        function show(): void { commandBar.show() }
        function hide(): void { commandBar.hide() }
    }
    IpcHandler {
        target: "lockscreen"
        function lock(): void { root.requestSessionLock() }
    }
    Component.onCompleted: {
        BlossomBroker.refreshActivity()
        BlossomBroker.refreshBattery()
        BlossomBroker.refreshNetwork()
        BlossomBroker.refreshQuickStatus()
    }
    Connections {
        target: BlossomBroker
        function onStateChanged() {
            const busy = ["waiting", "submitting", "cancelling"].includes(BlossomBroker.state)
            const finished = ["unavailable", "unsupported", "model_failed", "verified", "verification_failed", "cancelled", "expired"]
                .includes(BlossomBroker.state)
            if (busy) {
                // Ordinary menus never remain above, or compete for focus
                // with, the broker-controlled approval ceremony.
                root.dockWindowTarget = null
                if (root.activityVisible)
                    root.agentHiddenForApproval = true
                root.activityVisible = false
                root.launcherVisible = false
                root.quickVisible = false
                root.powerVisible = false
            } else if (root.agentHiddenForApproval && finished) {
                root.agentHiddenForApproval = false
                root.activityVisible = true
            }
        }
        function onDesktopMessageChanged() {
            if (!root.installerRequested)
                return
            root.installerFeedback = BlossomBroker.desktopMessage
            if (BlossomBroker.desktopMessage === "Opened installer.")
                root.installerOpened = true
            else if (BlossomBroker.desktopMessage.startsWith("Could not"))
                root.installerRequested = false
        }
    }

    function requestSessionLock(): void {
        if (["waiting", "submitting", "cancelling"].includes(BlossomBroker.state))
            BlossomBroker.cancelPending()
        root.launcherVisible = false
        root.activityVisible = false
        root.quickVisible = false
        root.powerVisible = false
        root.dockWindowTarget = null
        root.powerAction = ""
        commandBar.hide()
        BlossomBroker.lockScreen()
    }

    // The approval must live in the client connection that started the
    // request.  The separate accessibility host has its own D-Bus peer and
    // therefore cannot adopt or decide this pending request.
    ApprovalPanel {}
    CommandBar { id: commandBar; onOpenChanged: if (open) root.launcherVisible = false }

    // This cue is rendered by the broker-backed shell, not by the polkit
    // agent.  It is deliberately non-interactive: it only tells the person
    // that a real Blossom request is pending before they trust a password
    // dialog that another same-user process could imitate.
    Variants {
        model: root.desktopScreens
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; left: true; right: true }
            implicitHeight: 34
            aboveWindows: true
            focusable: false
            exclusiveZone: 0
            exclusionMode: ExclusionMode.Ignore
            visible: ["waiting", "submitting"].includes(BlossomBroker.state)
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.namespace: "blossom-approval-trust-cue"
            color: Theme.decisionTint

            Label {
                anchors.centerIn: parent
                text: "🔒  Blossom approval pending · verify the system-broker header"
                color: Theme.decision
                font.family: Theme.sans
                font.pixelSize: Theme.label
                font.bold: true
                Accessible.role: Accessible.AlertMessage
                Accessible.name: text
            }
        }
    }

    Variants {
        model: root.desktopScreens
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            aboveWindows: false
            focusable: false
            exclusiveZone: 0
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Background
            WlrLayershell.namespace: "blossom-background"
            color: Theme.base
            Image { anchors.fill: parent; source: "wallpaper.svg"; fillMode: Image.PreserveAspectCrop; asynchronous: true }
        }
    }

    Variants {
        model: root.desktopScreens
        PanelWindow {
            id: topBar
            required property var modelData
            screen: modelData
            anchors { top: true; left: true; right: true }
            implicitHeight: 52
            exclusiveZone: 52
            focusable: true
            WlrLayershell.namespace: "blossom-top-bar"
            color: Theme.barFill

            RowLayout {
                anchors { left: parent.left; leftMargin: Theme.s3; verticalCenter: parent.verticalCenter }
                spacing: Theme.s2
                BlossomIconButton {
                    iconSource: "Petal/icons/blossom.svg"
                    description: "Blossom command bar"
                    Accessible.description: "Open the Blossom command bar."
                    onClicked: commandBar.show()
                }
                Label {
                    visible: topBar.width >= 550
                    text: BlossomBroker.liveEnvironment ? "Live session" : "Workspace"
                    font.family: Theme.sans
                    color: Theme.textSecondary
                }
            }
            Label {
                anchors.centerIn: parent
                visible: topBar.width >= 440
                text: root.clockText
                font.family: Theme.sans
                font.bold: true
                color: Theme.text
            }
            RowLayout {
                anchors { right: parent.right; rightMargin: Theme.s3; verticalCenter: parent.verticalCenter }
                spacing: Theme.s2
                Button {
                    id: statusControl
                    implicitHeight: Theme.controlHeight
                    horizontalPadding: Theme.s3
                    readonly property string network: BlossomBroker.quickStatus.network || "unavailable"
                    readonly property string battery: BlossomBroker.battery.status === "present"
                        ? "Battery " + BlossomBroker.battery.percentage + "%"
                        : BlossomBroker.battery.status === "absent" ? "Connected to AC power" : "Power status unavailable"
                    Accessible.name: "Quick settings"
                    Accessible.description: "Network " + network + ", " + (BlossomBroker.quickStatus.muted ? "sound muted" : "sound")
                        + ", Bluetooth " + (BlossomBroker.quickStatus.bluetooth || "unavailable") + ", " + battery
                    ToolTip.visible: hovered
                    ToolTip.text: Accessible.description
                    onClicked: { root.quickVisible = !root.quickVisible; root.powerVisible = false }
                    contentItem: RowLayout {
                        spacing: Theme.s2
                        Repeater {
                            model: [
                                statusControl.network === "wifi" ? "wifi" : statusControl.network === "ethernet" ? "ethernet" : "offline",
                                BlossomBroker.quickStatus.muted ? "mute" : "volume", "bluetooth",
                                BlossomBroker.battery.status === "absent" ? "ac-power" : "battery"
                            ]
                            Image {
                                required property string modelData
                                Layout.preferredWidth: 18
                                Layout.preferredHeight: 18
                                source: "Petal/icons/" + modelData + ".svg"
                                Accessible.ignored: true
                            }
                        }
                        Label {
                            visible: BlossomBroker.battery.status === "present"
                            text: BlossomBroker.battery.percentage + "%"
                            color: Theme.text
                        }
                    }
                    background: Rectangle {
                        radius: Theme.radiusControl
                        color: statusControl.hovered || root.quickVisible ? Theme.hover : Theme.surface
                        border.color: statusControl.activeFocus ? Theme.blossom : Theme.line
                    }
                }
                BlossomIconButton {
                    iconSource: "Petal/icons/power.svg"
                    description: "System menu"
                    selected: root.powerVisible
                    onClicked: { root.powerVisible = !root.powerVisible; root.quickVisible = false; root.powerAction = "" }
                }
            }

            PopupWindow {
                anchor.window: topBar
                anchor.rect.x: Math.max(12, topBar.width - width - 110)
                anchor.rect.y: topBar.height + 8
                width: 430
                height: quickContent.implicitHeight + 40
                visible: root.quickVisible
                grabFocus: true
                color: "transparent"
                Rectangle {
                    anchors.fill: parent; radius: Theme.radiusPanel; color: Theme.panelFill; border { color: Theme.lineStrong; width: 1 }
                    ColumnLayout {
                        id: quickContent
                        anchors { fill: parent; margins: 20 } spacing: 12
                        RowLayout { Layout.fillWidth: true; Label { Layout.fillWidth: true; text: "Quick settings"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.title; font.bold: true } BlossomIconButton { symbol: "×"; description: "Close quick settings"; onClicked: root.quickVisible = false } }
                        Rectangle {
                            Layout.fillWidth: true; implicitHeight: 72; radius: Theme.radiusTile; color: Theme.raised
                            RowLayout { anchors { fill: parent; margins: 10 } Label { Layout.fillWidth: true; text: "Network\n" + BlossomBroker.quickStatus.network + " · " + BlossomBroker.network.connectivity; color: BlossomBroker.network.connectivity === "offline" ? Theme.danger : Theme.text; font.family: Theme.sans } BlossomButton { text: "Wi-Fi & Ethernet"; onClicked: BlossomBroker.openNetworkSettings() } }
                        }
                        Rectangle {
                            Layout.fillWidth: true; implicitHeight: 72; radius: Theme.radiusTile; color: Theme.raised
                            ColumnLayout {
                                anchors { fill: parent; margins: Theme.s2 }
                                spacing: 0
                                RowLayout {
                                    Label {
                                        Layout.fillWidth: true
                                        text: BlossomBroker.quickStatus.volume_percent >= 0
                                            ? "Sound " + BlossomBroker.quickStatus.volume_percent + "%" : "Sound unavailable"
                                        color: Theme.text
                                    }
                                    BlossomButton { text: BlossomBroker.quickStatus.muted ? "Unmute" : "Mute"; onClicked: BlossomBroker.toggleAudioMute() }
                                    BlossomButton { text: "Details"; onClicked: BlossomBroker.openAudioSettings() }
                                }
                                Slider {
                                    id: outputLevel
                                    Layout.fillWidth: true
                                    Accessible.name: "Output volume"
                                    from: 0
                                    to: 100
                                    stepSize: 1
                                    live: true
                                    enabled: BlossomBroker.quickStatus.volume_percent >= 0
                                    value: Math.min(100, Math.max(0, BlossomBroker.quickStatus.volume_percent))
                                    onMoved: {
                                        commitVolume.percent = Math.round(value)
                                        commitVolume.restart()
                                    }
                                    Timer {
                                        id: commitVolume
                                        property int percent: 0
                                        interval: 150
                                        onTriggered: if (outputLevel.enabled) BlossomBroker.setOutputVolume(percent)
                                    }
                                }
                            }
                        }
                        Rectangle {
                            Layout.fillWidth: true; implicitHeight: 64; radius: Theme.radiusTile; color: Theme.raised
                            RowLayout { anchors { fill: parent; margins: 10 } Label { Layout.fillWidth: true; text: "Bluetooth " + BlossomBroker.quickStatus.bluetooth; color: Theme.text; font.family: Theme.sans } BlossomButton { text: "Devices"; onClicked: BlossomBroker.openBluetoothSettings() } }
                        }
                        Rectangle {
                            Layout.fillWidth: true; implicitHeight: 64; radius: Theme.radiusTile; color: Theme.raised
                            RowLayout { anchors { fill: parent; margins: 10 } Label {
                                Layout.fillWidth: true
                                text: BlossomBroker.quickStatus.notifications === "quiet" ? "Notifications silenced"
                                    : BlossomBroker.quickStatus.notifications === "on" ? "Notifications on" : "Notifications unavailable"
                                color: Theme.text
                            }
                            BlossomButton {
                                text: BlossomBroker.quickStatus.notifications === "quiet" ? "Resume notifications" : "Do not disturb"
                                enabled: ["on", "quiet"].includes(BlossomBroker.quickStatus.notifications)
                                onClicked: BlossomBroker.toggleDoNotDisturb()
                            } }
                        }
                        BlossomButton { text: "All settings"; onClicked: { root.quickVisible = false; BlossomBroker.openSettings() } }
                        Label { Layout.fillWidth: true; text: BlossomBroker.battery.status === "present" ? "Battery " + BlossomBroker.battery.percentage + "% · " + BlossomBroker.battery.state : BlossomBroker.battery.status === "absent" ? "Connected to AC power" : "Battery information unavailable"; color: Theme.textSecondary; font.family: Theme.sans; wrapMode: Text.WordWrap }
                    }
                }
            }

            ApplicationsPanel {
                screen: topBar.screen
                visible: root.launcherVisible && !root.approvalBusy
                installerRequested: root.installerRequested
                installerFeedback: root.installerFeedback
                onDismissed: root.launcherVisible = false
                onInstallRequested: {
                    root.installerFeedback = "Opening the Blossom OS installer…"
                    root.installerRequested = true
                    BlossomBroker.openInstaller()
                }
            }

            PopupWindow {
                anchor.window: topBar
                anchor.rect.x: Math.max(12, topBar.width - width - 12)
                anchor.rect.y: topBar.height + 8
                implicitWidth: Math.min(340, topBar.screen.width - 24)
                implicitHeight: Math.min(powerActions.implicitHeight + 40,
                                 Math.max(1, topBar.screen.height - topBar.height - 24))
                visible: root.powerVisible
                grabFocus: true
                color: "transparent"
                Rectangle {
                    anchors.fill: parent; radius: Theme.radiusPanel; color: Theme.panelFill; border { color: Theme.lineStrong; width: 1 }
                    ScrollView {
                        id: powerScroll
                        anchors { fill: parent; margins: 12 }
                        clip: true
                        padding: 8
                        contentWidth: availableWidth
                        contentHeight: powerActions.implicitHeight
                        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                        ColumnLayout {
                            id: powerActions
                            width: powerScroll.availableWidth
                            spacing: 12
                            Label { Layout.fillWidth: true; text: "System"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.title; font.bold: true }
                            Label { Layout.fillWidth: true; text: "Super+Tab switches windows · Super+Q closes the active window"; color: Theme.textSecondary; font.family: Theme.sans; wrapMode: Text.WordWrap }
                            BlossomButton { Layout.fillWidth: true; text: "Lock"; onClicked: root.requestSessionLock() }
                            BlossomButton { Layout.fillWidth: true; text: "Log Out"; onClicked: { root.powerAction = "logout"; root.powerVisible = false } }
                            BlossomButton { Layout.fillWidth: true; text: "Restart"; onClicked: { root.powerAction = "restart"; root.powerVisible = false } }
                            BlossomButton { Layout.fillWidth: true; destructive: true; text: "Shut Down"; onClicked: { root.powerAction = "shutdown"; root.powerVisible = false } }
                        }
                    }
                }
            }
        }
    }

    Variants {
        model: root.desktopScreens
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            aboveWindows: true
            focusable: true
            exclusiveZone: 0
            visible: root.powerAction !== "" && modelData === Quickshell.screens[0]
            color: Theme.scrim
            WlrLayershell.namespace: "blossom-system-confirmation"
            Rectangle {
                anchors.centerIn: parent
                width: Math.min(460, parent.width - 48)
                height: 250
                radius: Theme.radiusPanel
                color: Theme.panelFill
                border { color: Theme.lineStrong; width: 1 }
                ColumnLayout {
                    anchors { fill: parent; margins: 30 } spacing: 16
                    Label { Layout.fillWidth: true; text: root.powerAction === "restart" ? "Restart Blossom OS?" : root.powerAction === "logout" ? "Log out of Blossom OS?" : "Shut down Blossom OS?"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.headline; font.bold: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap }
                    Label { Layout.fillWidth: true; text: "Save your work before continuing."; color: Theme.textSecondary; font.family: Theme.sans; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap }
                    Item { Layout.fillHeight: true }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 12
                        BlossomButton { Layout.fillWidth: true; text: "Cancel"; onClicked: root.powerAction = "" }
                        BlossomButton { Layout.fillWidth: true; destructive: true; text: root.powerAction === "logout" ? "Log Out" : root.powerAction === "restart" ? "Restart" : "Shut Down"; onClicked: { if (root.powerAction === "logout") BlossomBroker.logOut(); else if (root.powerAction === "restart") BlossomBroker.restartSystem(); else BlossomBroker.powerOff() } }
                    }
                }
            }
        }
    }

    Variants {
        model: root.desktopScreens
        PanelWindow {
            id: dock
            Component.onDestruction: {
                if (root.dockWindowMenuOwner === dock)
                    root.dockWindowTarget = null
            }
            required property var modelData
            screen: modelData
            anchors { bottom: true }
            margins { bottom: 14 }
            implicitWidth: Math.min(760, 410 + Math.min(6, openWindows.count) * 56)
            implicitHeight: 72
            exclusiveZone: 92
            focusable: true
            WlrLayershell.namespace: "blossom-dock"
            color: "transparent"
            Rectangle {
                anchors.fill: parent; radius: Theme.radiusDock; color: Theme.barFill; border { color: Theme.lineStrong; width: 1 }
                RowLayout {
                    id: dockContent
                    anchors { fill: parent; margins: 10 } spacing: 8
                    Item { Layout.fillWidth: true }
                    BlossomDockItem { iconSource: "icon-agent.svg"; text: "Blossom"; description: "Blossom command bar"; selected: commandBar.open; accent: true; onClicked: commandBar.show() }
                    BlossomDockItem { iconSource: "icon-apps.svg"; text: "Applications"; description: "Applications"; selected: root.launcherVisible; onClicked: root.launcherVisible = !root.launcherVisible }
                    BlossomDockItem { iconSource: "icon-files.svg"; text: "Files"; description: "Files"; onClicked: BlossomBroker.openFiles() }
                    BlossomDockItem { iconSource: "icon-browser.svg"; text: "Browser"; description: "Web Browser"; onClicked: BlossomBroker.openBrowser() }
                    BlossomDockItem { iconSource: "icon-terminal.svg"; text: "Terminal"; description: "Terminal"; onClicked: BlossomBroker.openTerminal() }
                    ListView {
                        id: openWindows
                        Layout.preferredWidth: Math.min(300, contentWidth)
                        Layout.minimumWidth: count > 0 ? 52 : 0
                        Layout.preferredHeight: 52
                        orientation: ListView.Horizontal
                        spacing: 4
                        clip: true
                        model: ToplevelManager.toplevels
                        Accessible.name: "Open windows"
                        delegate: BlossomWindowDockItem {
                            required property var modelData
                            toplevel: modelData
                            onMenuRequested: {
                                if (root.approvalBusy)
                                    return
                                root.dockWindowMenuX = openWindows.x + x + width / 2
                                root.dockWindowMenuOwner = dock
                                root.dockWindowTarget = modelData
                            }
                        }
                    }
                    Rectangle { width: 1; height: 34; color: Theme.lineStrong }
                    BlossomDockItem { symbol: "≡"; text: "Activity"; description: "Blossom Agent activity"; selected: root.activityVisible; onClicked: root.activityVisible = !root.activityVisible }
                    Item { Layout.fillWidth: true }
                }
            }
            // A layer-shell window publishes its Qt Quick tree through AT-SPI.
            // Keep this below the approval cue and dismiss on outside clicks.
            PanelWindow {
                id: dockMenu
                screen: dock.screen
                anchors { top: true; bottom: true; left: true; right: true }
                exclusionMode: ExclusionMode.Ignore
                exclusiveZone: 0
                WlrLayershell.layer: WlrLayer.Top
                WlrLayershell.namespace: "blossom-window-menu"
                WlrLayershell.keyboardFocus: visible ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
                visible: root.dockWindowTarget !== null && root.dockWindowMenuOwner === dock && !root.approvalBusy
                color: "transparent"
                onVisibleChanged: {
                    if (visible)
                        minimizeWindowItem.forceActiveFocus(Qt.PopupFocusReason)
                }
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.AllButtons
                    onPressed: root.dockWindowTarget = null
                }
                Rectangle {
                    id: dockWindowMenuSurface
                    width: 226
                    height: 94
                    x: Math.max(8, Math.min(dockMenu.width - width - 8,
                        (dockMenu.width - dock.width) / 2 + root.dockWindowMenuX - width / 2))
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: dock.margins.bottom + dock.height + 10
                    Accessible.role: Accessible.PopupMenu
                    Accessible.name: "Window controls"
                    radius: Theme.radiusControl
                    color: Theme.panelFill
                    border { color: Theme.lineStrong; width: 1 }
                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Down) {
                            closeWindowItem.forceActiveFocus(Qt.TabFocusReason)
                            event.accepted = true
                        } else if (event.key === Qt.Key_Up) {
                            minimizeWindowItem.forceActiveFocus(Qt.BacktabFocusReason)
                            event.accepted = true
                        } else if (event.key === Qt.Key_Escape) {
                            root.dockWindowTarget = null
                            event.accepted = true
                        }
                    }
                    ColumnLayout {
                        anchors { fill: parent; margins: 7 }
                        spacing: 2
                        BlossomMenuItem {
                            id: minimizeWindowItem
                            Layout.fillWidth: true
                            text: root.dockWindowTarget !== null && root.dockWindowTarget.minimized
                                ? "Restore" : "Minimize"
                            onClicked: {
                                if (root.dockWindowTarget === null)
                                    return
                                if (root.dockWindowTarget.minimized) {
                                    root.dockWindowTarget.minimized = false
                                    root.dockWindowTarget.activate()
                                } else {
                                    root.dockWindowTarget.minimized = true
                                }
                                root.dockWindowTarget = null
                            }
                        }
                        BlossomMenuItem {
                            id: closeWindowItem
                            Layout.fillWidth: true
                            destructive: true
                            text: "Close Window"
                            onClicked: {
                                if (root.dockWindowTarget !== null)
                                    root.dockWindowTarget.close()
                                root.dockWindowTarget = null
                            }
                        }
                    }
                }
            }
            PopupWindow {
                anchor.window: dock
                anchor.rect.x: Math.max(0, (dock.width - width) / 2)
                anchor.rect.y: -height - 10
                width: Math.min(600, dock.screen.width - 24)
                height: Math.min(640, dock.screen.height - 140)
                visible: root.activityVisible
                grabFocus: true
                color: "transparent"
                Rectangle {
                    anchors.fill: parent; radius: Theme.radiusPanel; color: Theme.panelFill; border { color: Theme.lineStrong; width: 1 }
                    ColumnLayout {
                        anchors { fill: parent; margins: 20 } spacing: 10
                        RowLayout { Layout.fillWidth: true; Label { Layout.fillWidth: true; text: "Blossom Agent"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.title; font.bold: true } BlossomButton { text: "System check"; enabled: !["requesting", "waiting", "submitting", "cancelling"].includes(BlossomBroker.state); Accessible.description: "Request the fixed kernel identity diagnostic."; onClicked: BlossomBroker.requestSystemUname() } BlossomIconButton { symbol: "×"; description: "Close Blossom Agent"; onClicked: root.activityVisible = false } }
                        Label {
                            Layout.fillWidth: true
                            text: BlossomBroker.state === "requesting" ? "The local model is preparing a proposal…"
                                : BlossomBroker.state === "waiting" ? "Review the exact proposed effect in the approval window."
                                : BlossomBroker.state === "submitting" ? "Authenticating and applying the approved effect…"
                                : BlossomBroker.state === "unavailable" ? BlossomBroker.failureReason + " Nothing was applied."
                                : BlossomBroker.state === "unsupported" ? "Blossom can't do this yet. Today it can create one file in your workspace."
                                : BlossomBroker.state === "model_failed" ? "Blossom couldn't work out that request. Nothing was done."
                                : "Ask the local agent for one bounded action. Proposed effects never run without exact approval."
                            color: BlossomBroker.state === "unavailable" ? Theme.danger : Theme.textSecondary
                            font.family: Theme.sans
                            wrapMode: Text.WordWrap
                            Accessible.role: Accessible.AlertMessage
                        }
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 112
                            radius: Theme.radiusTile
                            color: Theme.raised
                            border { color: agentPrompt.activeFocus ? Theme.blossom : Theme.lineStrong; width: agentPrompt.activeFocus ? Theme.focusRing : 1 }
                            TextArea {
                                id: agentPrompt
                                anchors { fill: parent; margins: 8 }
                                placeholderText: "What should Blossom do?"
                                color: Theme.text
                                font.family: Theme.sans
                                placeholderTextColor: Theme.textSecondary
                                selectionColor: Theme.blossomTint
                                selectedTextColor: Theme.text
                                background: Rectangle {
                                    color: "transparent"
                                }
                                wrapMode: TextEdit.Wrap
                                selectByMouse: true
                                enabled: !["requesting", "waiting", "submitting", "cancelling"].includes(BlossomBroker.state)
                                Accessible.name: "Agent request"
                                Accessible.description: "Describe one bounded action for the local Blossom agent."
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Item { Layout.fillWidth: true }
                            Label { text: agentPrompt.length + " / 4096 characters (UTF-8 byte limit also applies)"; color: agentPrompt.length > 4096 ? Theme.danger : Theme.textSecondary; font.family: Theme.sans }
                            BlossomButton {
                                text: BlossomBroker.state === "requesting" ? "Thinking…" : "Send"
                                primary: true
                                enabled: agentPrompt.text.trim().length > 0 && agentPrompt.length <= 4096
                                    && !["requesting", "waiting", "submitting", "cancelling"].includes(BlossomBroker.state)
                                Accessible.description: "Send this request to the local model through the Blossom gateway."
                                onClicked: BlossomBroker.requestAgentTurn(agentPrompt.text)
                            }
                        }
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: agentStatus.implicitHeight + 18
                            radius: Theme.radiusControl
                            color: BlossomBroker.state === "waiting" ? Theme.decisionTint
                                : BlossomBroker.state === "unavailable" ? Theme.dangerTint : Theme.raised
                            Label {
                                id: agentStatus
                                anchors { fill: parent; margins: 9 }
                                text: BlossomBroker.state === "requesting" ? "Request sent · waiting for the local model…"
                                    : BlossomBroker.state === "waiting" ? "Approval required · review the exact proposal in the approval window."
                                    : BlossomBroker.state === "submitting" ? "Approval received · authenticating and verifying the effect…"
                                    : BlossomBroker.state === "verified" ? "Completed and verified."
                                    : BlossomBroker.state === "denied" ? "Denied · nothing was applied."
                                    : BlossomBroker.state === "cancelled" ? "Cancelled · nothing was applied."
                                    : BlossomBroker.state === "expired" ? "Expired · nothing was applied."
                                    : BlossomBroker.state === "verification_failed" ? "Verification failed · review the activity below."
                                    : BlossomBroker.state === "unsupported" ? "Blossom can't do this yet. Today it can create one file in your workspace."
                                    : BlossomBroker.state === "model_failed" ? "Blossom couldn't work out that request. Nothing was done."
                                    : BlossomBroker.state === "unavailable" ? "Request failed closed · " + BlossomBroker.failureReason
                                    : "Ready"
                                color: BlossomBroker.state === "waiting" || BlossomBroker.state === "verified"
                                    ? Theme.verified : BlossomBroker.state === "unavailable" || BlossomBroker.state === "verification_failed"
                                    ? Theme.danger : Theme.text
                                font.family: Theme.sans
                                wrapMode: Text.WordWrap
                                Accessible.role: Accessible.AlertMessage
                            }
                        }
                        Label { Layout.fillWidth: true; text: "Recent authoritative activity"; color: Theme.blossom; font.family: Theme.sans; font.bold: true }
                        ListView {
                            Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 8; model: BlossomBroker.activity
                            delegate: Rectangle { required property var modelData; width: ListView.view.width; height: entry.implicitHeight + 16; radius: Theme.radiusControl; color: Theme.raised; Label { id: entry; anchors { fill: parent; margins: 8 } color: Theme.text; font.family: Theme.sans; wrapMode: Text.Wrap; text: "#" + modelData.sequence + "  " + modelData.kind + "\n" + modelData.category } }
                        }
                    }
                }
            }
        }
    }

    Variants {
        model: root.desktopScreens
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            aboveWindows: true
            focusable: true
            exclusiveZone: 0
            visible: root.welcomeVisible && !root.installerOpened && modelData === Quickshell.screens[0]
            color: Theme.scrim
            WlrLayershell.namespace: "blossom-welcome"
            Rectangle {
                anchors.centerIn: parent; width: Math.min(720, parent.width - 64); height: Math.min(470, parent.height - 120); radius: Theme.radiusPanel; color: Theme.panelFill; border { color: Theme.lineStrong; width: 1 }
                ColumnLayout {
                    anchors { fill: parent; margins: 42 } spacing: 18
                    Label { text: BlossomBroker.liveEnvironment ? "LIVE SESSION" : "BLOSSOM OS"; color: Theme.blossom; font.family: Theme.sans; font.bold: true }
                    Label { Layout.fillWidth: true; text: BlossomBroker.liveEnvironment ? "Try Blossom OS" : "Your desktop is ready"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.display; font.bold: true; wrapMode: Text.WordWrap }
                    Label { Layout.fillWidth: true; text: BlossomBroker.liveEnvironment ? "Browse, work with files, connect to a network, or install from the verified offline media when you are ready." : "Use Blossom as a normal computer. Open Agent when you want local assistance."; color: Theme.textSecondary; font.family: Theme.sans; font.pixelSize: Theme.bodyLarge; wrapMode: Text.WordWrap }
                    RowLayout { BlossomButton { text: "Continue to desktop"; onClicked: BlossomBroker.dismissOnboarding() } BlossomButton { text: "Network"; onClicked: BlossomBroker.openNetworkSettings() } BlossomButton { primary: true; visible: BlossomBroker.liveEnvironment; enabled: !root.installerRequested; text: root.installerRequested ? "Opening installer…" : "Install Blossom OS"; onClicked: { root.installerFeedback = "Opening the Blossom OS installer…"; root.installerRequested = true; BlossomBroker.openInstaller() } } }
                    Label { Layout.fillWidth: true; visible: root.installerFeedback.length > 0; text: root.installerFeedback; color: root.installerFeedback.startsWith("Could not") ? Theme.danger : Theme.verified; font.family: Theme.sans; wrapMode: Text.WordWrap; Accessible.role: Accessible.AlertMessage }
                    Item { Layout.fillHeight: true }
                    Label { Layout.fillWidth: true; text: BlossomBroker.liveEnvironment ? "Welcome to Blossom OS. Installing is never automatic. External disks are excluded from installation targets, and you can continue offline." : "Applications and files remain available even when the agent is not configured."; color: Theme.textSecondary; font.family: Theme.sans; wrapMode: Text.WordWrap }
                    Label { Layout.fillWidth: true; visible: BlossomBroker.desktopMessage.length > 0; text: BlossomBroker.desktopMessage; color: BlossomBroker.desktopMessage.startsWith("Could not") ? Theme.danger : Theme.verified; font.family: Theme.sans; wrapMode: Text.WordWrap; Accessible.role: Accessible.AlertMessage }
                }
            }
        }
    }
}

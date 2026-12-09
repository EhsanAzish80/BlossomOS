import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import Blossom.Shell
import "Petal"

PanelWindow {
    id: panel

    required property bool installerRequested
    required property string installerFeedback
    signal installRequested()
    signal dismissed()

    color: "transparent"
    anchors { top: true; left: true; bottom: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "blossom-applications"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: visible ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    onVisibleChanged: {
        if (visible) {
            search.clear()
            BlossomBroker.searchApplications("")
            Qt.callLater(function() { if (panel.visible) search.forceActiveFocus() })
        } else {
            BlossomBroker.closeApplications()
        }
    }
    Connections {
        target: BlossomBroker
        function onApplicationLaunched() { if (panel.visible) panel.dismissed() }
    }
    MouseArea { anchors.fill: parent; onClicked: panel.dismissed() }
    Rectangle {
        id: card
        anchors.centerIn: parent
        width: Math.min(720, parent.width - Theme.s6)
        height: Math.min(568, parent.height - Theme.s6)
        radius: Theme.radiusPanel
        color: Theme.surface
        border.color: Theme.lineStrong
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors { fill: parent; margins: Theme.s5 }
            spacing: Theme.s3
            RowLayout {
                Layout.fillWidth: true
                Label {
                    text: "Applications"
                    Layout.fillWidth: true
                    font { family: Theme.sans; pixelSize: Theme.headline; bold: true }
                    color: Theme.text
                }
                BlossomIconButton { symbol: "×"; description: "Close applications"; onClicked: panel.dismissed() }
            }
            TextField {
                id: search
                Layout.fillWidth: true
                implicitHeight: Theme.controlHeight
                leftPadding: Theme.s3
                color: Theme.text
                placeholderTextColor: Theme.textSecondary
                placeholderText: "Search installed apps"
                Accessible.name: "Search installed apps"
                font { family: Theme.sans; pixelSize: Theme.bodyLarge }
                background: Rectangle {
                    radius: Theme.radiusControl
                    color: Theme.base
                    border { color: search.activeFocus ? Theme.blossom : Theme.lineStrong; width: search.activeFocus ? Theme.focusRing : 1 }
                }
                Keys.onEscapePressed: panel.dismissed()
                Keys.onDownPressed: if (grid.count && grid.enabled) {
                    grid.currentIndex = 0
                    grid.forceActiveFocus()
                }
                onTextEdited: BlossomBroker.searchApplications(text)
                onAccepted: if (grid.count && grid.enabled)
                    BlossomBroker.activateApplication(BlossomBroker.applicationRows[0].id)
            }
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                GridView {
                    id: grid
                    anchors.fill: parent
                    clip: true
                    model: BlossomBroker.applicationRows
                    enabled: BlossomBroker.applicationState === "ready"
                    activeFocusOnTab: count > 0
                    keyNavigationEnabled: true
                    keyNavigationWraps: false
                    cellWidth: width / Math.max(1, Math.floor(width / 148))
                    cellHeight: 110
                    currentIndex: 0
                    ScrollBar.vertical: ScrollBar {}
                    Accessible.role: Accessible.List
                    Accessible.name: "Installed applications"
                    Keys.onEscapePressed: panel.dismissed()
                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Up && currentIndex < Math.floor(width / cellWidth)) {
                            search.forceActiveFocus()
                            event.accepted = true
                        } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && currentItem) {
                            currentItem.launch()
                            event.accepted = true
                        }
                    }
                    delegate: Item {
                        id: tile
                        required property int index
                        required property var modelData
                        width: grid.cellWidth
                        height: grid.cellHeight
                        function launch() { if (grid.enabled) BlossomBroker.activateApplication(modelData.id) }
                        Button {
                            id: app
                            anchors { fill: parent; margins: Theme.s1 }
                            focusPolicy: Qt.NoFocus
                            display: AbstractButton.IconOnly
                            icon.name: tile.modelData.icon
                            icon.source: Qt.resolvedUrl("icon-apps.svg")
                            icon.width: 32
                            icon.height: 32
                            icon.color: "transparent"
                            bottomPadding: tile.modelData.origin === "user_installed" ? 52 : 42
                            Accessible.name: tile.modelData.name
                            Accessible.description: tile.modelData.origin === "user_installed"
                                ? "User-installed application" : "System application"
                            onClicked: { grid.currentIndex = tile.index; tile.launch() }
                            background: Rectangle {
                                radius: Theme.radiusTile
                                color: app.down ? Theme.pressed : app.hovered ? Theme.hover : Theme.raised
                                border.color: grid.activeFocus && grid.currentIndex === tile.index ? Theme.blossom : Theme.line
                                border.width: grid.activeFocus && grid.currentIndex === tile.index ? Theme.focusRing : 1
                            }
                            ToolTip {
                                visible: app.hovered && appName.truncated
                                delay: 600
                                contentItem: Text {
                                    text: tile.modelData.name
                                    textFormat: Text.PlainText
                                    color: Theme.text
                                    font.family: Theme.sans
                                }
                                background: Rectangle { color: Theme.surface; radius: Theme.radiusChip; border.color: Theme.lineStrong }
                            }
                            Column {
                                anchors { bottom: parent.bottom; left: parent.left; right: parent.right; margins: Theme.s2 }
                                spacing: 1
                                Label {
                                    id: appName
                                    width: parent.width
                                    text: tile.modelData.name
                                    textFormat: Text.PlainText
                                    color: Theme.text
                                    horizontalAlignment: Text.AlignHCenter
                                    wrapMode: Text.Wrap
                                    elide: Text.ElideRight
                                    maximumLineCount: 2
                                    font { family: Theme.sans; pixelSize: Theme.body }
                                    Accessible.ignored: true
                                }
                                Label {
                                    visible: tile.modelData.origin === "user_installed"
                                    width: parent.width
                                    text: "User-installed"
                                    color: Theme.textSecondary
                                    horizontalAlignment: Text.AlignHCenter
                                    font { family: Theme.sans; pixelSize: Theme.caption }
                                    Accessible.ignored: true
                                }
                            }
                        }
                    }
                }
                Label {
                    anchors.centerIn: parent
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    visible: grid.count === 0
                    text: BlossomBroker.applicationState === "loading" ? "Loading applications…"
                        : BlossomBroker.applicationState === "ready"
                        ? (search.text.length ? "No matching applications." : "No applications available.") : ""
                    color: Theme.textSecondary
                    font { family: Theme.sans; pixelSize: Theme.body }
                    Accessible.role: Accessible.StaticText
                }
            }
            Label {
                Layout.fillWidth: true
                visible: text.length > 0
                text: BlossomBroker.applicationMessage
                textFormat: Text.PlainText
                color: Theme.textSecondary
                wrapMode: Text.WordWrap
                Accessible.role: Accessible.AlertMessage
            }
            RowLayout {
                Layout.fillWidth: true
                visible: BlossomBroker.liveEnvironment
                Label {
                    Layout.fillWidth: true
                    text: panel.installerRequested ? panel.installerFeedback : "Installation can proceed offline."
                    textFormat: Text.PlainText
                    color: Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
                BlossomButton {
                    text: panel.installerRequested ? "Opening installer…" : "Install Blossom OS"
                    enabled: !panel.installerRequested
                    onClicked: panel.installRequested()
                }
            }
        }
    }
}

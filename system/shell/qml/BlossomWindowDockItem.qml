import QtQuick
import QtQuick.Controls
import "Petal"

Button {
    id: control
    required property var toplevel
    signal menuRequested()

    readonly property string windowTitle: toplevel?.title ?? ""
    readonly property string appId: toplevel?.appId ?? ""
    readonly property bool windowActive: toplevel?.activated ?? false
    enabled: !!toplevel

    implicitWidth: 52
    implicitHeight: 52
    padding: 0
    Accessible.name: windowTitle || appId
    Accessible.description: windowActive
        ? "Active window. Click to minimize; right-click for window controls."
        : "Open window. Click to focus; right-click for window controls."
    ToolTip.visible: hovered
    ToolTip.text: Accessible.name
    ToolTip.delay: 350

    onClicked: {
        if (!toplevel)
            return
        if (toplevel.activated && !toplevel.minimized)
            toplevel.minimized = true
        else {
            toplevel.minimized = false
            toplevel.activate()
        }
    }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Menu
                || (event.key === Qt.Key_F10
                    && (event.modifiers & Qt.ShiftModifier))) {
            control.menuRequested()
            event.accepted = true
        }
    }

    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: control.menuRequested()
    }

    contentItem: Item {
        Text {
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -2
            text: {
                const label = control.appId || control.windowTitle
                return label.length > 0 ? label.charAt(0).toUpperCase() : "□"
            }
            color: Theme.text
            font.family: Theme.sans
            font.pixelSize: 20
            font.bold: true
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            width: control.windowActive ? 16 : 4
            height: 4
            radius: 2
            color: Theme.blossom
        }
    }

    background: Rectangle {
        radius: Theme.radiusTile
        color: control.down ? Theme.pressed
            : control.windowActive ? Theme.blossomTint
            : control.hovered ? Theme.hover : "transparent"
        border.color: Theme.blossom
        border.width: control.activeFocus ? Theme.focusRing : 0
        Behavior on color { ColorAnimation { duration: Theme.stateMs } }
    }
}

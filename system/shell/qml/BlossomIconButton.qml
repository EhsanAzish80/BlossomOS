import QtQuick
import QtQuick.Controls
import "Petal"

Button {
    id: control
    property string symbol: ""
    property url iconSource
    property string description: text
    property bool selected: false

    implicitWidth: 40
    implicitHeight: 40
    padding: 0
    Accessible.name: description
    Accessible.description: description

    ToolTip.visible: hovered && description.length > 0
    ToolTip.text: description
    ToolTip.delay: 450

    contentItem: Item {
        Image {
            anchors.centerIn: parent
            width: 21
            height: 21
            visible: control.iconSource.toString().length > 0
            source: control.iconSource
            Accessible.ignored: true
        }
        Text {
            anchors.centerIn: parent
            visible: control.iconSource.toString().length === 0
            text: control.symbol
            color: control.enabled ? Theme.text : Theme.textDisabled
            font.family: Theme.sans
            font.pixelSize: 17
            font.weight: Font.Medium
        }
    }

    background: Rectangle {
        radius: 8
        color: control.down ? Theme.pressed : control.selected ? Theme.blossomTint : control.hovered ? Theme.hover : "transparent"
        border.color: Theme.blossom
        border.width: control.activeFocus ? Theme.focusRing : 0
        Behavior on color { ColorAnimation { duration: Theme.stateMs } }
    }
}

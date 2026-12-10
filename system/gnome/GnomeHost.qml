import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import Blossom.Shell

ApplicationWindow {
    id: host
    visible: !pending
    width: 680
    height: 390
    title: "Ask Blossom"
    readonly property bool pending: ["waiting", "submitting", "cancelling"].includes(BlossomBroker.state)
    onClosing: close => {
        if (pending) BlossomBroker.cancelPending()
    }
    ApprovalPanel {}
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 16
        Label { text: "Create a file in your workspace"; font.pixelSize: 22; font.bold: true }
        Label { text: "Review the full request in the approval window before approving."; wrapMode: Text.WordWrap; Layout.fillWidth: true }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            TextArea {
                id: prompt
                placeholderText: "create notes.txt containing Hello"
                wrapMode: TextEdit.Wrap
                selectByMouse: true
                Accessible.name: "Request"
            }
        }
        Label {
            Layout.fillWidth: true
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: BlossomBroker.failureReason || "Status: " + BlossomBroker.state
            Accessible.name: text
        }
        Button {
            text: "Review request"
            enabled: prompt.text.length > 0 && prompt.text.length <= 4096 && BlossomBroker.state !== "requesting" && !host.pending
            onClicked: BlossomBroker.requestAgentTurn(prompt.text)
        }
    }
}

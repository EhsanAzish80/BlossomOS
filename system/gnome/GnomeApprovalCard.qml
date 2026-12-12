import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Presentation of the broker's prepared preview only. No local proposal or token.
Rectangle {
    id: card
    objectName: "compactApprovalCard"
    required property var broker
    signal approveRequested()
    property bool details: false
    readonly property bool isPlan: broker.preview.operation === "files.plan:apply"
    readonly property string destination: String(broker.preview.destination ?? "")
    readonly property string name: destination.slice(destination.lastIndexOf("/") + 1)
    readonly property string folder: isPlan ? "Every source and destination is listed below" : destination.slice(0, destination.lastIndexOf("/"))
    onIsPlanChanged: if (isPlan) details = true
    implicitHeight: body.implicitHeight + 32
    color: "#171d27"
    border.color: "#526174"
    radius: 16
    function focusCancel() { cancelButton.forceActiveFocus() }
    ColumnLayout {
        id: body
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
        spacing: 10
        Label {
            text: "🔒 Blossom approval"
            color: "#dbe5f5"
            font.pixelSize: 13
            font.bold: true
            Accessible.name: "System approval"
        }
        Label {
            Layout.fillWidth: true
            text: card.isPlan ? "Apply this file plan?" : "Create “" + card.name + "” in Workspace?"
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
            color: "#f4f7fb"
            font.pixelSize: 18
            Accessible.name: "Proposed action"
            Accessible.description: text
        }
        Label {
            Layout.fillWidth: true
            text: card.folder
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
            color: "#b9c7d8"
            font.pixelSize: 12
            Accessible.name: "Destination folder"
            Accessible.description: text
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(card.isPlan ? 300 : 128, Math.max(40, contentText.contentHeight + 20))
            clip: true
            TextArea {
                id: contentText
                text: card.broker.preview.content ?? ""
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.WrapAnywhere
                font.family: "monospace"
                font.pixelSize: 14
                color: "#f4f7fb"
                background: Rectangle { color: "#111720"; radius: 8 }
                Accessible.name: "Complete proposed content"
                Accessible.description: text
                Accessible.ignored: false
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: card.broker.preview.proposal_source === "parsed_directly"
                    ? "Parsed directly · " + String(card.broker.preview.content_bytes ?? 0) + " bytes"
                    : "Proposed by the local model · review carefully"
                wrapMode: Text.WordWrap
                color: "#b9c7d8"
                font.pixelSize: 12
                Accessible.name: "Proposal source"
                Accessible.description: text
            }
            Button {
                text: card.details ? "Hide details" : "Details"
                onClicked: card.details = !card.details
            }
        }
        ScrollView {
            id: detailsScroll
            visible: card.details
            Layout.fillWidth: true
            Layout.preferredHeight: 140
            clip: true
            ColumnLayout {
                width: detailsScroll.availableWidth
                Label { text: "You asked"; color: "#dbe5f5"; font.bold: true }
                Label {
                    Layout.fillWidth: true
                    text: card.broker.preview.user_request ?? ""
                    textFormat: Text.PlainText
                    wrapMode: Text.WrapAnywhere
                    color: "#f4f7fb"
                    Accessible.name: "Original request"
                    Accessible.description: text
                }
                Label {
                    Layout.fillWidth: true
                    text: card.destination
                    textFormat: Text.PlainText
                    wrapMode: Text.WrapAnywhere
                    color: "#f4f7fb"
                    Accessible.name: "Full destination"
                    Accessible.description: text
                }
                Label {
                    Layout.fillWidth: true
                    text: "One new file. Existing files are never replaced."
                    wrapMode: Text.WordWrap
                    color: "#b9c7d8"
                }
            }
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 10
            Button {
                id: cancelButton
                text: "Cancel"
                enabled: card.broker.state === "waiting"
                onClicked: card.broker.deny()
                Accessible.description: "Cancel without changing any files."
            }
            Button {
                text: "Approve"
                enabled: card.broker.state === "waiting"
                onClicked: card.approveRequested()
                Accessible.description: card.isPlan ? "Approve this complete file plan once." : "Approve this exact file once."
            }
        }
    }
}

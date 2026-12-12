import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import Blossom.Shell
import "Appearance" as AppStyle

ApplicationWindow {
    id: host
    visible: true
    width: Math.min(720, Screen.width - 48)
    height: layout.implicitHeight + 4
    minimumWidth: 360
    title: "Ask Blossom"
    flags: Qt.Dialog | Qt.FramelessWindowHint
    color: "transparent"
    readonly property bool pending: ["waiting", "submitting", "cancelling"].includes(BlossomBroker.state)
    readonly property bool working: BlossomBroker.state === "requesting"
    readonly property string message: {
        switch (BlossomBroker.state) {
        case "requesting": return "Thinking…"
        case "undone": return "The most recent file action was undone."
        case "verified": return "Your file is ready in Workspace."
        case "denied": case "cancelled": return "Cancelled. Nothing was changed."
        case "expired": return "The request expired. Nothing was changed."
        case "verification_failed": return "The result could not be verified. Check Workspace before trying again."
        case "unsupported": return "Blossom can’t do this yet. Today it can create one file in Workspace."
        case "model_failed": return "Blossom couldn’t work out that request. Nothing was done."
        case "unavailable": return BlossomBroker.failureReason || "Blossom isn’t available right now. Nothing was done."
        default: return ""
        }
    }
    function submit() {
        if (prompt.text.trim().length > 0 && prompt.text.length <= 4096 && !working && !pending)
            BlossomBroker.askBlossom(prompt.text)
    }
    property bool hiddenForApproval: false
    property bool hadFocus: false
    function showBar() {
        // Never raise the search field over approval or password surfaces.
        if (pending) return
        focusDismiss.stop()
        show()
        raise()
        requestActivate()
        prompt.forceActiveFocus()
    }
    function dismiss() {
        if (pending) return
        focusDismiss.stop()
        prompt.clear()
        BlossomBroker.clearChat()
        hide()
    }
    onClosing: close => {
        close.accepted = false
        dismiss()
    }
    onActiveChanged: {
        if (active) {
            hadFocus = true
            focusDismiss.stop()
        } else if (hadFocus && visible && !pending) {
            focusDismiss.restart()
        }
    }
    Timer {
        id: focusDismiss
        interval: 120
        onTriggered: { if (!host.active && !host.pending) host.dismiss() }
    }
    Connections {
        target: BlossomBroker
        function onStateChanged() {
            if (["verified", "chat_complete", "plan_complete"].includes(BlossomBroker.state)) prompt.clear()
            if (BlossomBroker.state === "waiting") {
                focusDismiss.stop()
                host.show()
                host.raise()
                host.requestActivate()
                approvalCard.focusCancel()
            } else if (host.pending) {
                host.hiddenForApproval = true
                focusDismiss.stop()
                host.hide()
            } else if (host.hiddenForApproval) {
                host.hiddenForApproval = false
                host.showBar()
            }
        }
    }
    Component.onCompleted: showBar()
    Shortcut { sequence: "Escape"; onActivated: { if (BlossomBroker.state === "waiting") BlossomBroker.deny(); else host.dismiss() } }
    ColumnLayout {
        id: layout
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 2 }
        spacing: 14
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 60
            radius: 30
            color: AppStyle.Theme.base
            border.color: prompt.activeFocus ? AppStyle.Theme.blossom : AppStyle.Theme.lineStrong
            border.width: 1
            RowLayout {
                anchors { fill: parent; leftMargin: 20; rightMargin: 10 }
                spacing: 12
                Image { source: "Appearance/search.svg"; sourceSize.width: 22; sourceSize.height: 22; Layout.preferredWidth: 22; Layout.preferredHeight: 22 }
                TextField {
                    id: prompt
                    objectName: "requestInput"
                    Layout.fillWidth: true
                    placeholderText: "Ask Blossom…"
                    font.pixelSize: 18
                    color: AppStyle.Theme.text
                    placeholderTextColor: AppStyle.Theme.textSecondary
                    selectionColor: AppStyle.Theme.blossom
                    selectedTextColor: AppStyle.Theme.blossomForeground
                    background: Item {}
                    selectByMouse: true
                    readOnly: host.pending
                    maximumLength: 4096
                    Accessible.name: "Ask Blossom request"
                    Accessible.description: "Ask a question, or type create notes.txt containing Hello to review a file change."
                    onTextEdited: { if ((BlossomBroker.installPackage.length > 0 || BlossomBroker.installQuery.length > 0)) BlossomBroker.clearChat() }
                    onAccepted: host.submit()
                }
                Button {
                    text: host.working ? "Thinking…" : "Ask"
                    visible: prompt.text.length > 0 && !host.pending
                    enabled: prompt.text.trim().length > 0 && !host.working && !host.pending
                    onClicked: host.submit()
                    Accessible.description: "Send your question. File changes still require approval."
                    contentItem: Label { text: parent.text; color: parent.enabled ? AppStyle.Theme.blossomForeground : AppStyle.Theme.textSecondary; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    background: Rectangle { implicitWidth: 88; implicitHeight: 38; radius: 19; color: parent.enabled ? AppStyle.Theme.blossom : AppStyle.Theme.raised }
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: replyLayout.implicitHeight + 24
            radius: 14
            color: AppStyle.Theme.surface
            visible: BlossomBroker.chatReply.length > 0 && !host.pending
            ColumnLayout {
            id: replyLayout
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
            spacing: 8
            Label { text: BlossomBroker.state === "plan_complete" ? "File plan result" : BlossomBroker.chatReplyVerified ? "Verified local read" : "Local model · text only"; color: AppStyle.Theme.textSecondary; font.pixelSize: 12 }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(320, answer.implicitHeight + 24)
                clip: true
                TextArea {
                    id: answer
                    text: BlossomBroker.chatReply
                    textFormat: TextEdit.PlainText
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    color: AppStyle.Theme.text
                    font.pixelSize: 16
                    padding: 12
                    background: Rectangle { color: AppStyle.Theme.surface; radius: 14 }
                    Accessible.name: "Blossom text reply"
                }
            }
            Button {
                text: "Clear chat"
                onClicked: BlossomBroker.clearChat()
                contentItem: Label { text: parent.text; color: AppStyle.Theme.text; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                background: Rectangle { implicitWidth: 100; implicitHeight: 34; radius: 17; color: AppStyle.Theme.raised; border.color: AppStyle.Theme.lineStrong }
            }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: installLayout.implicitHeight + 24
            visible: (BlossomBroker.installPackage.length > 0 || BlossomBroker.installQuery.length > 0) && !host.pending
            color: AppStyle.Theme.surface
            radius: 14
            ColumnLayout {
                id: installLayout
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 10
                Label {
                    Layout.fillWidth: true
                    text: BlossomBroker.installQuery.length > 0 ? (BlossomBroker.removeRequest ? "Uninstall an app: " : "Find an app: ") + BlossomBroker.installQuery : "Install " + BlossomBroker.installPackage + "?"
                    textFormat: Text.PlainText
                    wrapMode: Text.WrapAnywhere
                    color: AppStyle.Theme.text
                    font.pixelSize: 18
                }
                Label {
                    Layout.fillWidth: true
                    text: BlossomBroker.removeRequest ? "Choose an installed app and review exactly what will be removed. Removal requires confirmation and your administrator password." : "Review the official package and its dependencies in the installer. Installing requires confirmation and your administrator password."
                    textFormat: Text.PlainText
                    wrapMode: Text.WordWrap
                    color: AppStyle.Theme.textSecondary
                }
                Button {
                    text: BlossomBroker.installQuery.length > 0 ? (BlossomBroker.removeRequest ? "Review app removal" : "Find matching apps") : "Review installation"
                    onClicked: BlossomBroker.reviewPackageInstall()
                    contentItem: Label { text: parent.text; color: AppStyle.Theme.blossomForeground; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    background: Rectangle { implicitWidth: 190; implicitHeight: 38; radius: 19; color: AppStyle.Theme.blossom }
                }
            }
        }
        GnomeApprovalCard {
            id: approvalCard
            Layout.fillWidth: true
            visible: BlossomBroker.state === "waiting"
            broker: BlossomBroker
            onApproveRequested: {
                host.hiddenForApproval = true
                host.hide()
                BlossomBroker.approveOnce()
            }
        }
        Button {
            text: "Undo"
            visible: BlossomBroker.canUndo && !host.pending && !host.working
            onClicked: BlossomBroker.undoLatestCreate()
            Accessible.name: "Undo the last created workspace file"
        }
        Label {
            Layout.fillWidth: true
            visible: host.message.length > 0 && !host.pending
            text: host.message
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            color: BlossomBroker.state === "verified" ? AppStyle.Theme.verified : AppStyle.Theme.text
            padding: 12
            background: Rectangle { color: AppStyle.Theme.surface; radius: 14 }
            Accessible.name: text
        }
    }
}

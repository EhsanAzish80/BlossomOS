import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import Blossom.Shell
import "Petal" as Petal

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
        case "requesting": return "Preparing your request…"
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
            BlossomBroker.requestAgentTurn(prompt.text)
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
            if (BlossomBroker.state === "verified") prompt.clear()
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
            color: Petal.Theme.base
            border.color: prompt.activeFocus ? Petal.Theme.blossom : Petal.Theme.lineStrong
            border.width: 1
            RowLayout {
                anchors { fill: parent; leftMargin: 20; rightMargin: 10 }
                spacing: 12
                Image { source: "Petal/icons/search.svg"; sourceSize.width: 22; sourceSize.height: 22; Layout.preferredWidth: 22; Layout.preferredHeight: 22 }
                TextField {
                    id: prompt
                    objectName: "requestInput"
                    Layout.fillWidth: true
                    placeholderText: "Ask Blossom…"
                    font.pixelSize: 18
                    color: Petal.Theme.text
                    placeholderTextColor: Petal.Theme.textSecondary
                    selectionColor: Petal.Theme.blossom
                    selectedTextColor: Petal.Theme.blossomForeground
                    background: Item {}
                    selectByMouse: true
                    readOnly: host.pending
                    maximumLength: 4096
                    Accessible.name: "Ask Blossom request"
                    Accessible.description: "Create a file: type create notes.txt containing Hello, then press Enter to review."
                    onAccepted: host.submit()
                }
                Button {
                    text: host.working ? "Preparing…" : "Review"
                    visible: prompt.text.length > 0 && !host.pending
                    enabled: prompt.text.trim().length > 0 && !host.working && !host.pending
                    onClicked: host.submit()
                    Accessible.description: "Review the proposed file before granting permission."
                    contentItem: Label { text: parent.text; color: parent.enabled ? Petal.Theme.blossomForeground : Petal.Theme.textSecondary; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    background: Rectangle { implicitWidth: 88; implicitHeight: 38; radius: 19; color: parent.enabled ? Petal.Theme.blossom : Petal.Theme.raised }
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
        Label {
            Layout.fillWidth: true
            visible: host.message.length > 0 && !host.pending
            text: host.message
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            color: BlossomBroker.state === "verified" ? Petal.Theme.verified : Petal.Theme.text
            padding: 12
            background: Rectangle { color: Petal.Theme.surface; radius: 14 }
            Accessible.name: text
        }
    }
}

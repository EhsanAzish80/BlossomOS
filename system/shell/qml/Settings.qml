import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Blossom.Shell
import "Petal"

ApplicationWindow {
    id: window
    title: "Settings"
    visible: true
    width: 780
    height: 510
    minimumWidth: 550
    minimumHeight: 380
    color: Theme.base
    font.family: Theme.sans
    font.pixelSize: Theme.body
    property string page: "Network"
    property var facts: ({})
    property string licenseTitle: ""
    property string licenseBody: ""
    readonly property var pages: [
        { name: "Network", keywords: "wi-fi wifi ethernet connections internet" },
        { name: "Sound", keywords: "volume microphone headphones speakers audio" },
        { name: "Bluetooth", keywords: "pairing wireless devices" },
        { name: "Notifications", keywords: "silence alerts do not disturb" },
        { name: "Displays", keywords: "display monitor screen resolution position refresh scale outputs" },
        { name: "Date & Time", keywords: "date time clock format 12-hour 24-hour weekday" },
        { name: "Default Applications", keywords: "browser firefox files thunar editor mousepad links http https plain text folders" },
        { name: "Storage", keywords: "disk space free root state" },
        { name: "About", keywords: "version hardware architecture kernel system boot slot" }
    ]
    readonly property var matches: {
        const term = search.text.trim().toLocaleLowerCase()
        return pages.filter(item => (item.name + " " + item.keywords).toLocaleLowerCase().includes(term))
    }
    function refresh() {
        facts = settingsInfo.snapshot()
        if (page === "Default Applications") defaultApplications.refresh()
        BlossomBroker.refreshQuickStatus()
    }
    Component.onCompleted: refresh()
    onActiveChanged: if (active) refresh()
    onMatchesChanged: {
        if (matches.length && !matches.some(item => item.name === page))
            page = matches[0].name
    }
    Shortcut { sequence: StandardKey.Find; onActivated: { search.forceActiveFocus(); search.selectAll() } }
    Shortcut { sequence: StandardKey.Close; onActivated: window.close() }

    function openLicense(font) {
        licenseTitle = font ? "IBM Plex font licence" : "Blossom software licence"
        licenseBody = settingsInfo.licenseText(font) || "Licence file unavailable"
        licenseDialog.open()
    }
    Dialog {
        id: licenseDialog
        anchors.centerIn: Overlay.overlay
        width: Math.min(620, window.width - 40)
        height: Math.min(455, window.height - 40)
        title: window.licenseTitle
        modal: true
        focus: true
        standardButtons: Dialog.Close
        contentItem: ScrollView {
            clip: true
            TextArea {
                text: window.licenseBody
                textFormat: TextEdit.PlainText
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                Accessible.name: window.licenseTitle
                font.family: Theme.sans
            }
        }
    }

    component Fact: Label {
        Layout.fillWidth: true
        color: Theme.textSecondary
        font.family: Theme.sans
        font.pixelSize: Theme.bodyLarge
        textFormat: Text.PlainText
        wrapMode: Text.WrapAnywhere
        Accessible.name: text
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 191
            color: Theme.surface
            ColumnLayout {
                anchors { fill: parent; margins: Theme.s4 }
                spacing: Theme.s2
                TextField {
                    id: search
                    Layout.fillWidth: true
                    placeholderText: "Find a setting"
                    Accessible.name: "Find a setting"
                    color: Theme.text
                    placeholderTextColor: Theme.textSecondary
                    maximumLength: 128
                    selectByMouse: true
                    focus: true
                    background: Rectangle {
                        radius: Theme.radiusControl
                        color: Theme.base
                        border.color: search.activeFocus ? Theme.blossom : Theme.lineStrong
                    }
                    Keys.onReturnPressed: if (window.matches.length) {
                        window.page = window.matches[0].name
                        pagesRepeater.itemAt(0).forceActiveFocus()
                    }
                    Keys.onEscapePressed: clear()
                }
                Repeater {
                    id: pagesRepeater
                    model: window.matches
                    BlossomButton {
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData.name
                        primary: window.page === modelData.name
                        Accessible.description: primary ? "Selected settings page" : "Open settings page"
                        onClicked: window.page = modelData.name
                    }
                }
                Item { Layout.fillHeight: true }
            }
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ColumnLayout {
                width: parent.width
                spacing: Theme.s4
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.margins: Theme.s6
                    spacing: Theme.s4
                    Label {
                        Layout.fillWidth: true
                        text: window.matches.length ? window.page : "No matching settings"
                        color: Theme.text
                        font.family: Theme.sans
                        font.pixelSize: Theme.headline
                        font.bold: true
                        Accessible.role: Accessible.Heading
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "Network"
                        Layout.fillWidth: true
                        Fact { text: "Connection: " + (BlossomBroker.quickStatus.network || "unavailable") }
                        BlossomButton { text: "Wi-Fi and Ethernet connections"; onClicked: BlossomBroker.openNetworkSettings() }
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "Sound"
                        Layout.fillWidth: true
                        Fact {
                            text: BlossomBroker.quickStatus.volume_percent >= 0
                                ? "Output volume: " + BlossomBroker.quickStatus.volume_percent + "%" + (BlossomBroker.quickStatus.muted ? " (muted)" : "")
                                : "Output volume unavailable"
                        }
                        RowLayout {
                            BlossomButton { text: "Lower volume"; onClicked: BlossomBroker.lowerVolume() }
                            BlossomButton { text: BlossomBroker.quickStatus.muted ? "Unmute" : "Mute"; onClicked: BlossomBroker.toggleAudioMute() }
                        }
                        BlossomButton { text: "Sound inputs and outputs"; onClicked: BlossomBroker.openAudioSettings() }
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "Bluetooth"
                        Layout.fillWidth: true
                        Fact { text: "Adapter: " + (BlossomBroker.quickStatus.bluetooth || "unavailable") }
                        BlossomButton { text: "Manage Bluetooth devices"; onClicked: BlossomBroker.openBluetoothSettings() }
                    }
                    ColumnLayout {
                        id: displayPage
                        Layout.fillWidth: true
                        visible: window.matches.length > 0 && window.page === "Displays"
                        onVisibleChanged: if (visible) settingsInfo.refreshDisplays()
                        spacing: Theme.s3
                        Timer {
                            interval: 3000
                            repeat: true
                            running: displayPage.visible && window.active
                            onTriggered: settingsInfo.refreshDisplays()
                        }
                        Fact {
                            visible: settingsInfo.displays.status !== "ready" || !settingsInfo.displays.outputs.length
                            text: settingsInfo.displays.status === "loading" ? "Reading displays…"
                                : settingsInfo.displays.status === "unavailable" ? "Display information unavailable."
                                : "No connected displays."
                        }
                        Repeater {
                            model: settingsInfo.displays.outputs || []
                            ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: Theme.s1
                                Label {
                                    text: modelData.name
                                    textFormat: Text.PlainText
                                    font { family: Theme.sans; pixelSize: Theme.bodyLarge; bold: true }
                                    color: Theme.text
                                    Accessible.role: Accessible.Heading
                                }
                                Fact { visible: !!modelData.description; text: modelData.description || "" }
                                Fact {
                                    text: !modelData.enabled ? "Disabled"
                                        : modelData.width ? modelData.width + " × " + modelData.height
                                            + (modelData.hz ? " · " + Number(modelData.hz.toFixed(2)) + " Hz" : "")
                                        : "Current resolution unavailable"
                                }
                                Fact {
                                    visible: modelData.enabled
                                    text: modelData.enabled ? "Scale: " + Math.round(modelData.scale * 100)
                                        + "% · Position: " + modelData.x + ", " + modelData.y : ""
                                }
                            }
                        }
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "Default Applications"
                        Layout.fillWidth: true
                        spacing: Theme.s3
                        Repeater {
                            model: defaultApplications.entries
                            ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: Theme.s1
                                Fact { text: modelData.label; font.bold: true }
                                Fact { textFormat: Text.PlainText; text: "Current: " + modelData.current }
                                BlossomButton {
                                    text: modelData.button
                                    enabled: modelData.available && !modelData.selected
                                    onClicked: defaultApplications.useBlossomDefault(modelData.role)
                                }
                                Fact { visible: !modelData.available; text: "Packaged application unavailable." }
                            }
                        }
                        BlossomButton { text: "Refresh defaults"; onClicked: defaultApplications.refresh() }
                        Fact {
                            visible: text.length > 0
                            text: defaultApplications.message
                            Accessible.role: Accessible.AlertMessage
                        }
                        onVisibleChanged: if (visible) defaultApplications.refresh()
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "Date & Time"
                        Layout.fillWidth: true
                        spacing: Theme.s3
                        readonly property var prefs: BlossomBroker.clockPreferences
                        id: clockPage
                        Fact { text: "Time format" }
                        RowLayout {
                            Repeater {
                                model: [{key: "12h", label: "12-hour"}, {key: "24h", label: "24-hour"}]
                                BlossomButton {
                                    required property var modelData
                                    text: modelData.label
                                    primary: modelData.key === clockPage.prefs.time
                                    Accessible.checkable: true
                                    Accessible.checked: primary
                                    enabled: !!clockPage.prefs.time && !!clockPage.prefs.date
                                    onClicked: BlossomBroker.setClockPreferences(modelData.key, clockPage.prefs.date || "weekday")
                                }
                            }
                        }
                        Fact { text: "Date in the top bar" }
                        Flow {
                            Layout.fillWidth: true
                            spacing: Theme.s2
                            Repeater {
                                model: [{key: "weekday", label: "Weekday"}, {key: "iso", label: "YYYY-MM-DD"},
                                        {key: "local", label: "Local short date"}]
                                BlossomButton {
                                    required property var modelData
                                    text: modelData.label
                                    primary: modelData.key === clockPage.prefs.date
                                    Accessible.checkable: true
                                    Accessible.checked: primary
                                    enabled: !!clockPage.prefs.time && !!clockPage.prefs.date
                                    onClicked: BlossomBroker.setClockPreferences(clockPage.prefs.time || "24h", modelData.key)
                                }
                            }
                        }
                        Fact { visible: text.length > 0; text: BlossomBroker.clockStatus; Accessible.role: Accessible.AlertMessage }
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "Notifications"
                        Layout.fillWidth: true
                        Fact {
                            text: BlossomBroker.quickStatus.notifications === "quiet" ? "Notifications are silenced"
                                : BlossomBroker.quickStatus.notifications === "on" ? "Notifications are on" : "Notification service unavailable"
                        }
                        BlossomButton {
                            text: BlossomBroker.quickStatus.notifications === "quiet" ? "Resume notifications" : "Do not disturb"
                            enabled: ["on", "quiet"].includes(BlossomBroker.quickStatus.notifications)
                            onClicked: BlossomBroker.toggleDoNotDisturb()
                        }
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "Storage"
                        Layout.fillWidth: true
                        Fact { text: "System volume: " + (window.facts.rootStorage || "Unavailable") }
                        Fact { text: "Persistent state: " + (window.facts.stateStorage || "Unavailable") }
                        Fact {
                            visible: window.facts.stateLowSpace === true
                            text: "Less than 1 GiB remains on the persistent state volume."
                            color: Theme.decision
                            Accessible.role: Accessible.AlertMessage
                        }
                        BlossomButton { text: "Refresh storage"; onClicked: window.facts = settingsInfo.snapshot() }
                    }
                    ColumnLayout {
                        visible: window.matches.length > 0 && window.page === "About"
                        Layout.fillWidth: true
                        Fact { text: "System: Blossom OS" }
                        Fact { text: "Desktop package: " + (window.facts.version || "Unavailable") }
                        Fact { text: "Architecture: " + (window.facts.architecture || "Unavailable") }
                        Fact { text: "Logical CPUs: " + (window.facts.threads || "Unavailable") }
                        Fact { text: "Kernel: " + (window.facts.kernel || "Unavailable") }
                        Fact { text: "Boot slot: " + (window.facts.slot || "Unavailable") }
                        Fact { text: "Image commit: " + (window.facts.image || "Unavailable") }
                        BlossomButton {
                            text: "Blossom software licence"
                            onClicked: window.openLicense(false)
                        }
                        BlossomButton {
                            text: "IBM Plex font licence"
                            onClicked: window.openLicense(true)
                        }
                    }
                    Fact {
                        visible: window.matches.length > 0 && ["Network", "Sound", "Bluetooth"].includes(window.page)
                            && BlossomBroker.desktopMessage.length > 0
                        text: BlossomBroker.desktopMessage
                    }
                }
            }
        }
    }
}

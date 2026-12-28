import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

// AI Data Assistant - Liste des rapports enregistrés (affichage seulement).
Rectangle {
    id: root

    property var reports: []       // [{ id, title, created, updated }]
    property string currentId: ""
    property string pendingId: ""

    signal newRequested()
    signal openRequested(string reportId)
    signal deleteRequested(string reportId)

    radius: 14
    color: "#131B34"
    border.width: 1
    border.color: "#222C4C"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10

        AppButton {
            Layout.fillWidth: true
            variant: "primary"
            iconText: "+"
            label: qsTr("Nouveau rapport")
            onClicked: root.newRequested()
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 4
            model: root.reports
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            delegate: Rectangle {
                id: row

                required property var modelData

                width: ListView.view.width
                height: 64
                radius: 10
                color: modelData.id === root.currentId ? Qt.alpha("#7280FF", 0.16)
                     : hover.hovered ? "#18213D" : "transparent"
                border.width: activeFocus ? 1 : 0
                border.color: "#7280FF"

                activeFocusOnTab: true
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.title
                Keys.onReturnPressed: root.openRequested(modelData.id)

                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                Item {
                    anchors.fill: parent
                    anchors.rightMargin: 34
                    TapHandler { onTapped: root.openRequested(row.modelData.id) }
                }

                Column {
                    anchors.left: parent.left
                    anchors.right: remove.left
                    anchors.leftMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2

                    Label {
                        width: parent.width
                        text: row.modelData.title
                        textFormat: Text.PlainText
                        color: "#EAEEFB"
                        font.pixelSize: 13
                        elide: Text.ElideRight
                    }
                    Label {
                        width: parent.width
                        text: qsTr("Créé le %1").arg(row.modelData.created)
                        color: "#6F7B9E"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                    Label {
                        width: parent.width
                        text: qsTr("Modifié le %1").arg(row.modelData.updated)
                        color: "#6F7B9E"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                }

                ToolButton {
                    id: remove
                    anchors.right: parent.right
                    anchors.rightMargin: 4
                    anchors.verticalCenter: parent.verticalCenter
                    width: 28
                    text: "\u2715"
                    palette.buttonText: "#F2677A"
                    background: null
                    Accessible.name: qsTr("Supprimer le rapport")
                    onClicked: {
                        root.pendingId = row.modelData.id
                        confirm.open()
                    }
                }
            }
        }
    }

    Popup {
        id: confirm
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 400
        padding: 22
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        background: Rectangle {
            radius: 16
            color: "#131B34"
            border.width: 1
            border.color: "#222C4C"
        }
        contentItem: ColumnLayout {
            spacing: 14
            Label {
                Layout.fillWidth: true
                text: qsTr("Supprimer définitivement ce rapport ?")
                color: "#EAEEFB"
                font.pixelSize: 15
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Item { Layout.fillWidth: true }
                AppButton { label: qsTr("Annuler"); onClicked: confirm.close() }
                AppButton {
                    variant: "danger"
                    label: qsTr("Supprimer")
                    onClicked: {
                        root.deleteRequested(root.pendingId)
                        confirm.close()
                    }
                }
            }
        }
    }
}

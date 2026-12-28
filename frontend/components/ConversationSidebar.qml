import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Historique des conversations
 * (frontend/components/ConversationSidebar.qml)
 *
 * `conversations` : [{ id, title, date, connectionName }]. Affichage seulement.
 */
Rectangle {
    id: root

    property var conversations: []
    property string currentId: ""
    property string pendingId: ""

    signal newRequested()
    signal selected(string conversationId)
    signal deleteRequested(string conversationId)
    signal renameRequested(string conversationId, string title)

    color: "#0F1730"

    Rectangle {
        anchors.right: parent.right
        width: 1
        height: parent.height
        color: "#222C4C"
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10

        AppButton {
            Layout.fillWidth: true
            variant: "primary"
            iconText: "+"
            label: qsTr("Nouvelle conversation")
            onClicked: root.newRequested()
        }

        Label {
            visible: root.conversations.length === 0
            Layout.fillWidth: true
            text: qsTr("Vos conversations apparaîtront ici.")
            color: "#6F7B9E"
            font.pixelSize: 12
            wrapMode: Text.WordWrap
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 4
            model: root.conversations
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            delegate: Rectangle {
                id: row

                required property var modelData
                readonly property bool current: modelData.id === root.currentId

                width: ListView.view.width
                height: 62
                radius: 10
                color: current ? Qt.alpha("#7280FF", 0.16)
                     : hover.hovered ? "#18213D" : "transparent"
                border.width: activeFocus ? 1 : 0
                border.color: "#7280FF"

                activeFocusOnTab: true
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.title
                Keys.onReturnPressed: root.selected(modelData.id)
                Keys.onSpacePressed: root.selected(modelData.id)

                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }

                // Zone d'ouverture, distincte des boutons d'action.
                Item {
                    anchors.fill: parent
                    anchors.rightMargin: 34
                    TapHandler { onTapped: root.selected(row.modelData.id) }
                }

                Column {
                    anchors.left: parent.left
                    anchors.right: actions.left
                    anchors.leftMargin: 10
                    anchors.rightMargin: 4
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
                        text: row.modelData.date
                        color: "#6F7B9E"
                        font.pixelSize: 11
                    }
                    Label {
                        width: parent.width
                        text: row.modelData.connectionName
                        textFormat: Text.PlainText
                        color: "#A3AECF"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                }

                Column {
                    id: actions

                    anchors.right: parent.right
                    anchors.rightMargin: 4
                    anchors.verticalCenter: parent.verticalCenter
                    width: 28

                    ToolButton {
                        width: 28
                        height: 26
                        text: "\u270E"
                        palette.buttonText: "#A3AECF"
                        background: null
                        Accessible.name: qsTr("Renommer la conversation")
                        onClicked: {
                            root.pendingId = row.modelData.id
                            titleField.text = row.modelData.title
                            renamePopup.open()
                        }
                    }
                    ToolButton {
                        width: 28
                        height: 26
                        text: "\u2715"
                        palette.buttonText: "#F2677A"
                        background: null
                        Accessible.name: qsTr("Supprimer la conversation")
                        onClicked: {
                            root.pendingId = row.modelData.id
                            deletePopup.open()
                        }
                    }
                }
            }
        }
    }

    component Dialogue: Popup {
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
    }

    Dialogue {
        id: deletePopup

        contentItem: ColumnLayout {
            spacing: 14

            Label {
                Layout.fillWidth: true
                text: qsTr("Supprimer définitivement cette conversation ?")
                color: "#EAEEFB"
                font.pixelSize: 15
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Item { Layout.fillWidth: true }
                AppButton { label: qsTr("Annuler"); onClicked: deletePopup.close() }
                AppButton {
                    variant: "danger"
                    label: qsTr("Supprimer")
                    onClicked: {
                        root.deleteRequested(root.pendingId)
                        deletePopup.close()
                    }
                }
            }
        }
    }

    Dialogue {
        id: renamePopup

        onOpened: titleField.forceActiveFocus()

        contentItem: ColumnLayout {
            spacing: 14

            TextField {
                id: titleField
                Layout.fillWidth: true
                maximumLength: 60
                color: "#EAEEFB"
                Accessible.name: qsTr("Titre de la conversation")
                background: Rectangle { radius: 10; color: "#0E1529"; border.color: "#222C4C" }
                onAccepted: renameButton.clicked()
            }
            RowLayout {
                Item { Layout.fillWidth: true }
                AppButton { label: qsTr("Annuler"); onClicked: renamePopup.close() }
                AppButton {
                    id: renameButton
                    variant: "primary"
                    label: qsTr("Renommer")
                    onClicked: {
                        if (titleField.text.trim() !== "")
                            root.renameRequested(root.pendingId, titleField.text)
                        renamePopup.close()
                    }
                }
            }
        }
    }
}

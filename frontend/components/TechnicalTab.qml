import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Onglet « Informations techniques »
 * (frontend/components/dictionary/TechnicalTab.qml)
 *
 * `metadata` : [{ key, value }] fournies par le backend (collation, moteur,
 * taille estimée, commentaire du SGBD...). Les valeurs sont sélectionnables.
 */
Item {
    id: root

    property string schema: ""
    property string kind: "table"
    property int columnCount: 0
    property int relationCount: 0
    property var metadata: []

    readonly property QtObject theme: QtObject {
        readonly property color field:         "#0E1529"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    readonly property var generalEntries: [
        { key: qsTr("Schéma"),              value: schema !== "" ? schema : "\u2014" },
        { key: qsTr("Type d'objet"),        value: kind === "view" ? qsTr("Vue") : qsTr("Table") },
        { key: qsTr("Nombre de colonnes"),  value: String(columnCount) },
        { key: qsTr("Nombre de relations"), value: String(relationCount) }
    ]

    readonly property var extraEntries: {
        const out = []
        const list = metadata || []
        for (let i = 0; i < list.length; ++i)
            out.push({ key: String(list[i].key), value: String(list[i].value) })
        return out
    }

    // Carte « clé : valeur ».
    component KeyValueCard: Rectangle {
        id: card

        property var entries: []

        implicitHeight: entriesColumn.implicitHeight + 8
        radius: 10
        color: "#0E1529"
        border.width: 1
        border.color: "#222C4C"

        ColumnLayout {
            id: entriesColumn

            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.topMargin: 4
            spacing: 0

            Repeater {
                model: card.entries

                delegate: Item {
                    id: entry

                    required property var modelData
                    required property int index

                    Layout.fillWidth: true
                    implicitHeight: Math.max(40, valueText.implicitHeight + 20)

                    Rectangle {
                        visible: entry.index > 0
                        width: parent.width - 32
                        x: 16
                        height: 1
                        color: "#222C4C"
                    }

                    Label {
                        x: 16
                        width: 190
                        anchors.verticalCenter: parent.verticalCenter
                        text: entry.modelData.key
                        color: "#6F7B9E"
                        font.pixelSize: 13
                        elide: Text.ElideRight
                    }

                    TextEdit {
                        id: valueText

                        x: 222
                        width: parent.width - 222 - 16
                        anchors.verticalCenter: parent.verticalCenter
                        text: entry.modelData.value
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        color: "#EAEEFB"
                        selectionColor: "#7280FF"
                        selectedTextColor: "white"
                        font.pixelSize: 13
                    }
                }
            }
        }
    }

    ScrollView {
        id: scroll

        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        contentHeight: column.implicitHeight

        ColumnLayout {
            id: column

            width: scroll.availableWidth
            spacing: 12

            Label {
                text: qsTr("Général")
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
            KeyValueCard {
                Layout.fillWidth: true
                entries: root.generalEntries
            }

            Label {
                Layout.topMargin: 8
                text: qsTr("Métadonnées techniques")
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
            KeyValueCard {
                Layout.fillWidth: true
                visible: root.extraEntries.length > 0
                entries: root.extraEntries
            }
            Label {
                Layout.fillWidth: true
                visible: root.extraEntries.length === 0
                text: qsTr("Aucune métadonnée technique supplémentaire n'est disponible pour cet objet.")
                color: root.theme.textMuted
                font.family: root.theme.fontFamily
                font.pixelSize: 13
                wrapMode: Text.WordWrap
            }

            Item { Layout.preferredHeight: 8 }
        }
    }
}

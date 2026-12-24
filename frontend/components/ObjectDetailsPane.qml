import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Panneau de détails d'un objet
 * (frontend/components/ObjectDetailsPane.qml)
 *
 * En-tête + quatre onglets : Colonnes, Relations, Documentation, Informations techniques.
 *
 * `objectData` : {
 *     schema, name, kind, description, syncedAt,
 *     columns:   [{ name, dataType, nullable, defaultValue, primaryKey, description }],
 *     relations: [{ column, refTable, refColumn, constraint }],
 *     technical: [{ key, value }]
 * }
 */
Rectangle {
    id: root

    property var objectData: ({})
    property bool saving: false
    property string saveError: ""

    // Onglet affiché (conservé quand on ouvre un autre objet).
    property int currentTab: 0

    signal tableDescriptionSaved(string schema, string name, string text)
    signal columnDescriptionSaved(string schema, string table, string column, string text)

    // Ne pas nommer cette propriété `data` : c'est la liste des enfants d'un Item.
    readonly property var info: objectData || ({})
    readonly property var columnList: info.columns ? info.columns : []
    readonly property var relationList: info.relations ? info.relations : []
    readonly property string objectKey: String(info.schema || "") + "." + String(info.name || "")
                                        + "|" + String(info.kind || "table")

    readonly property var tabs: [
        { label: qsTr("Colonnes"),                count: columnList.length },
        { label: qsTr("Relations"),               count: relationList.length },
        { label: qsTr("Documentation") },
        { label: qsTr("Informations techniques") }
    ]

    readonly property QtObject theme: QtObject {
        readonly property color card:          "#131B34"
        readonly property color hover:         "#18213D"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    radius: 14
    color: theme.card
    border.width: 1
    border.color: theme.border

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 22
        spacing: 14

        ObjectHeader {
            Layout.fillWidth: true
            schema: String(root.info.schema || "")
            name: String(root.info.name || "")
            kind: String(root.info.kind || "table")
            description: String(root.info.description || "")
            syncedAt: String(root.info.syncedAt || "")
        }

        // ---------------- Onglets ----------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                spacing: 4

                Repeater {
                    model: root.tabs

                    delegate: Item {
                        id: tab

                        required property var modelData
                        required property int index

                        readonly property bool selected: root.currentTab === index

                        implicitWidth: tabRow.implicitWidth + 24
                        implicitHeight: 40

                        activeFocusOnTab: true
                        Accessible.role: Accessible.PageTab
                        Accessible.name: modelData.label
                        Keys.onReturnPressed: root.currentTab = index
                        Keys.onSpacePressed: root.currentTab = index

                        Rectangle {
                            anchors.fill: parent
                            anchors.bottomMargin: 2
                            radius: 8
                            color: tabHover.hovered && !tab.selected ? root.theme.hover : "transparent"
                            border.width: tab.activeFocus ? 1 : 0
                            border.color: root.theme.accent
                        }

                        Row {
                            id: tabRow

                            anchors.centerIn: parent
                            spacing: 8

                            Label {
                                anchors.verticalCenter: parent.verticalCenter
                                text: tab.modelData.label
                                color: tab.selected ? root.theme.textPrimary : root.theme.textSecondary
                                font.family: root.theme.fontFamily
                                font.pixelSize: 13
                                font.weight: tab.selected ? Font.DemiBold : Font.Normal
                            }
                            Tag {
                                visible: tab.modelData.count !== undefined
                                anchors.verticalCenter: parent.verticalCenter
                                small: true
                                text: String(tab.modelData.count)
                                tint: tab.selected ? root.theme.accent : root.theme.textMuted
                            }
                        }

                        Rectangle {
                            visible: tab.selected
                            anchors.bottom: parent.bottom
                            width: parent.width
                            height: 2
                            radius: 1
                            color: root.theme.accent
                        }

                        HoverHandler { id: tabHover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: root.currentTab = tab.index }
                    }
                }

                Item { Layout.fillWidth: true }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: root.theme.border
            }
        }

        // ---------------- Contenu des onglets ----------------
        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: root.currentTab

            ColumnsTab {
                columnList: root.columnList
            }

            RelationsTab {
                relationList: root.relationList
            }

            DocumentationTab {
                objectKey: root.objectKey
                tableDescription: String(root.info.description || "")
                columnList: root.columnList
                saving: root.saving
                saveError: root.saveError

                onTableDescriptionSaved: (text) =>
                    root.tableDescriptionSaved(String(root.info.schema || ""),
                                               String(root.info.name || ""), text)
                onColumnDescriptionSaved: (column, text) =>
                    root.columnDescriptionSaved(String(root.info.schema || ""),
                                                String(root.info.name || ""), column, text)
            }

            TechnicalTab {
                schema: String(root.info.schema || "")
                kind: String(root.info.kind || "table")
                columnCount: root.columnList.length
                relationCount: root.relationList.length
                metadata: root.info.technical ? root.info.technical : []
            }
        }
    }
}

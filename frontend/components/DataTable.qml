import QtQuick
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Tableau générique (frontend/components/DataTable.qml)
 *
 * `columns` décrit les colonnes. Chaque entrée :
 *   key       : nom du champ dans chaque ligne ;
 *   title     : titre de la colonne ;
 *   width     : largeur fixe en pixels, OU
 *   stretch   : poids pour se partager la place restante ;
 *   kind      : "text" (défaut), "mono" (police à chasse fixe),
 *               "check" (✓ si vrai, — sinon), "key" (étiquette « PK » si vrai) ;
 *   tagText   : texte de l'étiquette pour kind "key" (défaut « PK ») ;
 *   hideBelow : masque la colonne quand le tableau est plus étroit (pixels).
 *
 * `rows` : liste d'objets. Aucune donnée n'est codée dans ce composant.
 */
Rectangle {
    id: root

    property var columns: []
    property var rows: []
    property string emptyText: qsTr("Aucune donnée à afficher.")
    property int rowHeight: 40

    readonly property int sidePadding: 16
    readonly property int cellGap: 12

    readonly property QtObject theme: QtObject {
        readonly property color field:         "#0E1529"
        readonly property color header:        "#131B34"
        readonly property color hover:         "#18213D"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color success:       "#2DD4A7"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
        readonly property string monoFamily:   Qt.platform.os === "windows" ? "Consolas"
                                             : Qt.platform.os === "osx"     ? "Menlo"
                                             : "monospace"
    }

    // Colonnes affichées à la largeur actuelle.
    readonly property var visibleColumns: {
        const out = []
        for (let i = 0; i < columns.length; ++i) {
            const c = columns[i]
            if (c.hideBelow === undefined || root.width >= c.hideBelow)
                out.push(c)
        }
        return out
    }

    readonly property real innerWidth: width - 2 * sidePadding - 2

    // Largeur d'une colonne : fixe, ou part du reste selon son poids.
    function columnWidth(col) {
        const cols = visibleColumns
        let fixed = 0
        let weights = 0
        for (let i = 0; i < cols.length; ++i) {
            if (cols[i].stretch !== undefined)
                weights += cols[i].stretch
            else
                fixed += (cols[i].width !== undefined ? cols[i].width : 100)
        }
        if (col.stretch !== undefined) {
            const gaps = cellGap * Math.max(0, cols.length - 1)
            const free = Math.max(0, innerWidth - fixed - gaps)
            return Math.max(56, free * col.stretch / Math.max(weights, 0.001))
        }
        return col.width !== undefined ? col.width : 100
    }

    radius: 10
    color: theme.field
    border.width: 1
    border.color: theme.border

    // ---------------- En-tête ----------------
    Rectangle {
        id: header

        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 1
        height: 38
        radius: 9
        color: root.theme.header

        // Cache l'arrondi du bas
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 9
            color: parent.color
        }
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: root.theme.border
        }

        Row {
            x: root.sidePadding
            height: parent.height
            spacing: root.cellGap

            Repeater {
                model: root.visibleColumns

                delegate: Label {
                    required property var modelData

                    width: root.columnWidth(modelData)
                    height: header.height
                    verticalAlignment: Text.AlignVCenter
                    text: modelData.title
                    color: root.theme.textMuted
                    font.family: root.theme.fontFamily
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 0.5
                    elide: Text.ElideRight
                }
            }
        }
    }

    // ---------------- Lignes ----------------
    ListView {
        id: list

        anchors.top: header.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 1
        anchors.rightMargin: 1
        anchors.bottomMargin: 6
        clip: true
        model: root.rows
        boundsBehavior: Flickable.StopAtBounds

        ScrollBar.vertical: ScrollBar {
            id: vbar
            policy: ScrollBar.AsNeeded
            contentItem: Rectangle {
                implicitWidth: 6
                radius: 3
                color: Qt.alpha(root.theme.textSecondary, vbar.pressed ? 0.6 : 0.35)
            }
        }

        delegate: Rectangle {
            id: rowItem

            required property var modelData
            required property int index
            readonly property var rowData: modelData

            width: ListView.view.width
            height: root.rowHeight
            color: rowHover.hovered ? root.theme.hover
                 : (index % 2 === 1 ? Qt.alpha(root.theme.accent, 0.04) : "transparent")

            HoverHandler { id: rowHover }

            Row {
                x: root.sidePadding
                height: parent.height
                spacing: root.cellGap

                Repeater {
                    model: root.visibleColumns

                    delegate: Item {
                        id: cell

                        required property var modelData

                        readonly property var value: rowItem.rowData ? rowItem.rowData[modelData.key] : undefined
                        readonly property string kind: modelData.kind !== undefined ? modelData.kind : "text"
                        readonly property bool isEmpty: value === undefined || value === null || String(value) === ""

                        width: root.columnWidth(modelData)
                        height: rowItem.height

                        // Texte ou texte à chasse fixe
                        Label {
                            id: textCell

                            visible: cell.kind === "text" || cell.kind === "mono"
                            anchors.fill: parent
                            verticalAlignment: Text.AlignVCenter
                            text: cell.isEmpty ? "\u2014" : String(cell.value)
                            color: cell.isEmpty ? root.theme.textMuted
                                 : cell.kind === "mono" ? root.theme.textPrimary
                                 : root.theme.textSecondary
                            font.family: cell.kind === "mono" ? root.theme.monoFamily
                                                               : root.theme.fontFamily
                            font.pixelSize: cell.kind === "mono" ? 12 : 13
                            elide: Text.ElideRight
                        }

                        // ✓ / —
                        Text {
                            visible: cell.kind === "check"
                            anchors.verticalCenter: parent.verticalCenter
                            text: cell.value === true ? "\u2713" : "\u2014"
                            color: cell.value === true ? root.theme.success : root.theme.textMuted
                            font.pixelSize: 14
                            font.bold: cell.value === true
                        }

                        // Étiquette « PK »
                        Tag {
                            visible: cell.kind === "key" && cell.value === true
                            anchors.verticalCenter: parent.verticalCenter
                            small: true
                            tint: root.theme.accent
                            text: cell.modelData.tagText !== undefined ? cell.modelData.tagText : "PK"
                        }

                        HoverHandler { id: cellHover }
                        ToolTip.visible: cellHover.hovered && textCell.visible
                                         && textCell.truncated && !cell.isEmpty
                        ToolTip.text: String(cell.value)
                        ToolTip.delay: 500
                    }
                }
            }
        }
    }

    Label {
        visible: root.rows.length === 0
        anchors.top: header.bottom
        anchors.topMargin: 28
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.emptyText
        color: root.theme.textMuted
        font.family: root.theme.fontFamily
        font.pixelSize: 13
    }
}

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import ".."

/*
 * AI Data Assistant - Onglet « Documentation »
 * (frontend/components/dictionary/DocumentationTab.qml)
 *
 * Édition de la description métier de la table et de chacune de ses colonnes.
 *
 * Fonctionnement :
 *   - les valeurs enregistrées arrivent par `tableDescription` et `columnList` ;
 *   - ce que l'utilisateur tape est gardé dans des « brouillons » locaux ;
 *   - « Enregistrer » émet un signal par description modifiée ; le parent
 *     met ensuite à jour les valeurs enregistrées, ce qui supprime l'état « modifié » ;
 *   - les brouillons sont effacés quand `objectKey` change (autre objet ouvert).
 */
Item {
    id: root

    // ------------------------------------------------------------------
    // API publique
    // ------------------------------------------------------------------
    // Identifie l'objet affiché (ex. « public.clients|table »).
    property string objectKey: ""
    property string tableDescription: ""
    // [{ name, dataType, description }]
    property var columnList: []
    property bool saving: false
    property string saveError: ""

    signal tableDescriptionSaved(string text)
    signal columnDescriptionSaved(string column, string text)

    // ------------------------------------------------------------------
    // Brouillons
    // ------------------------------------------------------------------
    property var tableDraft: undefined      // undefined = non modifié
    property var columnDrafts: ({})         // { nomColonne: texte }

    readonly property string tableText: tableDraft !== undefined ? tableDraft : tableDescription
    readonly property bool tableDirty: tableDraft !== undefined && tableDraft !== tableDescription
    readonly property var dirtyColumns: computeDirtyColumns()
    readonly property int dirtyCount: dirtyColumns.length + (tableDirty ? 1 : 0)

    readonly property QtObject theme: QtObject {
        readonly property color card:          "#131B34"
        readonly property color field:         "#0E1529"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color warning:       "#F5B544"
        readonly property color danger:        "#F2677A"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
        readonly property string monoFamily:   Qt.platform.os === "windows" ? "Consolas"
                                             : Qt.platform.os === "osx"     ? "Menlo"
                                             : "monospace"
    }

    function storedOf(column) {
        return column.description ? String(column.description) : ""
    }

    function computeDirtyColumns() {
        const out = []
        const list = columnList || []
        for (let i = 0; i < list.length; ++i) {
            const name = list[i].name
            const draft = columnDrafts[name]
            if (draft !== undefined && draft !== storedOf(list[i]))
                out.push(name)
        }
        return out
    }

    function columnText(name, stored) {
        const draft = columnDrafts[name]
        return draft !== undefined ? draft : stored
    }

    function setColumnDraft(name, text, stored) {
        const next = Object.assign({}, columnDrafts)
        if (text === stored)
            delete next[name]
        else
            next[name] = text
        columnDrafts = next
    }

    function setTableDraft(text) {
        tableDraft = (text === tableDescription) ? undefined : text
    }

    function resetDrafts() {
        tableDraft = undefined
        columnDrafts = ({})
    }

    function save() {
        if (saving || dirtyCount === 0)
            return
        if (tableDirty)
            tableDescriptionSaved(tableDraft)
        for (let i = 0; i < dirtyColumns.length; ++i)
            columnDescriptionSaved(dirtyColumns[i], columnDrafts[dirtyColumns[i]])
    }

    onObjectKeyChanged: resetDrafts()

    // ------------------------------------------------------------------
    // Contenu
    // ------------------------------------------------------------------
    ColumnLayout {
        anchors.fill: parent
        spacing: 12

        ScrollView {
            id: scroll

            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            contentHeight: form.implicitHeight

            ColumnLayout {
                id: form

                width: scroll.availableWidth
                spacing: 10

                Label {
                    text: qsTr("Description de la table")
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 110
                    radius: 10
                    color: root.theme.field
                    border.width: 1
                    border.color: tableArea.activeFocus ? root.theme.accent
                                : root.tableDirty ? Qt.alpha(root.theme.warning, 0.6)
                                : root.theme.border

                    ScrollView {
                        anchors.fill: parent
                        anchors.margins: 2
                        clip: true

                        TextArea {
                            id: tableArea

                            text: root.tableText
                            placeholderText: qsTr("Décrivez le rôle métier de cette table...")
                            placeholderTextColor: root.theme.textMuted
                            wrapMode: TextArea.Wrap
                            color: root.theme.textPrimary
                            selectionColor: root.theme.accent
                            selectedTextColor: "white"
                            font.family: root.theme.fontFamily
                            font.pixelSize: 14
                            leftPadding: 10
                            rightPadding: 10
                            topPadding: 8
                            bottomPadding: 8
                            background: null

                            // Évite toute boucle : on ne réagit qu'à une vraie saisie.
                            onTextChanged: if (text !== root.tableText) root.setTableDraft(text)
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 10

                    Label {
                        text: qsTr("Description des colonnes")
                        color: root.theme.textPrimary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                    }
                    Tag {
                        small: true
                        text: String((root.columnList || []).length)
                        tint: root.theme.textMuted
                    }
                    Item { Layout.fillWidth: true }
                }

                Label {
                    Layout.fillWidth: true
                    visible: (root.columnList || []).length === 0
                    text: qsTr("Cet objet ne contient aucune colonne à documenter.")
                    color: root.theme.textMuted
                    font.family: root.theme.fontFamily
                    font.pixelSize: 13
                }

                Repeater {
                    model: root.columnList

                    delegate: Rectangle {
                        id: colRow

                        required property var modelData

                        readonly property string stored: root.storedOf(modelData)
                        readonly property bool dirty: root.columnDrafts[modelData.name] !== undefined
                                                      && root.columnDrafts[modelData.name] !== stored

                        Layout.fillWidth: true
                        implicitHeight: 58
                        radius: 10
                        color: root.theme.card
                        border.width: 1
                        border.color: dirty ? Qt.alpha(root.theme.warning, 0.6) : root.theme.border

                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 10
                            spacing: 12

                            ColumnLayout {
                                Layout.preferredWidth: 170
                                Layout.maximumWidth: 170
                                spacing: 1

                                Label {
                                    Layout.fillWidth: true
                                    text: colRow.modelData.name
                                    color: root.theme.textPrimary
                                    font.family: root.theme.monoFamily
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                    elide: Text.ElideRight
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: colRow.modelData.dataType ? String(colRow.modelData.dataType) : ""
                                    color: root.theme.textMuted
                                    font.family: root.theme.monoFamily
                                    font.pixelSize: 11
                                    elide: Text.ElideRight
                                }
                            }

                            TextField {
                                id: field

                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignVCenter
                                implicitHeight: 36
                                leftPadding: 10
                                rightPadding: 10
                                text: root.columnText(colRow.modelData.name, colRow.stored)
                                placeholderText: qsTr("Description métier de la colonne...")
                                placeholderTextColor: root.theme.textMuted
                                color: root.theme.textPrimary
                                selectionColor: root.theme.accent
                                selectedTextColor: "white"
                                font.family: root.theme.fontFamily
                                font.pixelSize: 13
                                onTextChanged: {
                                    if (text !== root.columnText(colRow.modelData.name, colRow.stored))
                                        root.setColumnDraft(colRow.modelData.name, text, colRow.stored)
                                }

                                background: Rectangle {
                                    radius: 8
                                    color: root.theme.field
                                    border.width: 1
                                    border.color: field.activeFocus ? root.theme.accent : root.theme.border
                                }
                            }
                        }
                    }
                }

                Item { Layout.preferredHeight: 4 }
            }
        }

        // Pied : état et actions
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: root.theme.border
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Label {
                Layout.fillWidth: true
                text: root.saveError !== "" ? root.saveError
                    : root.dirtyCount > 0
                      ? qsTr("%n modification(s) non enregistrée(s)", "", root.dirtyCount)
                      : qsTr("Aucune modification")
                color: root.saveError !== "" ? root.theme.danger
                     : root.dirtyCount > 0 ? root.theme.warning
                     : root.theme.textMuted
                font.family: root.theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }
            AppButton {
                label: qsTr("Annuler")
                enabled: root.dirtyCount > 0 && !root.saving
                onClicked: root.resetDrafts()
            }
            AppButton {
                variant: "primary"
                label: qsTr("Enregistrer")
                busy: root.saving
                enabled: root.dirtyCount > 0
                onClicked: root.save()
            }
        }
    }
}

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import ".."
import "." as Local

/*
 * AI Data Assistant - Recherche et filtres
 * (frontend/components/dictionary/DictionaryFilters.qml)
 *
 * Le composant garde l'état des filtres ; la page le lit et filtre ses données :
 *   searchText, schemaKey ("" = tous), kindFilter ("all" | "table" | "view"),
 *   onlyWithRelations. `active` est vrai dès qu'un filtre est posé.
 *
 * `schemas` : liste de noms de schémas, fournie par le parent.
 */
ColumnLayout {
    id: root

    property var schemas: []

    property string searchText: ""
    property string schemaKey: ""
    property string kindFilter: "all"
    property bool onlyWithRelations: false

    readonly property bool active: searchText.trim() !== "" || schemaKey !== ""
                                   || kindFilter !== "all" || onlyWithRelations

    readonly property var schemaOptions:
        [{ key: "", label: qsTr("Tous les schémas") }].concat(
            (schemas || []).map(function (s) { return { key: s, label: s !== "" ? s : qsTr("(par défaut)") } }))

    readonly property QtObject theme: QtObject {
        readonly property color field:         "#0E1529"
        readonly property color hover:         "#18213D"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color accent:        "#7280FF"
        readonly property color accentSoft:    Qt.alpha("#7280FF", 0.16)
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    // Remet tous les filtres à leur valeur initiale.
    function reset() {
        searchField.text = ""
        schemaKey = ""
        kindFilter = "all"
        onlyWithRelations = false
    }

    // Un schéma disparu (changement de connexion) ne doit pas rester sélectionné.
    onSchemasChanged: {
        if (schemaKey !== "" && (schemas || []).indexOf(schemaKey) < 0)
            schemaKey = ""
    }

    spacing: 10

    // Sélecteur segmenté (Tout / Tables / Vues).
    component KindSwitch: Rectangle {
        id: seg

        property var options: []
        property string currentKey: ""

        signal picked(string key)

        implicitHeight: 38
        radius: 10
        color: "#0E1529"
        border.width: 1
        border.color: "#222C4C"

        Row {
            anchors.fill: parent
            anchors.margins: 3
            spacing: 3

            Repeater {
                model: seg.options

                delegate: Rectangle {
                    id: segment

                    required property var modelData
                    readonly property bool selected: seg.currentKey === modelData.key

                    width: (seg.width - 6 - 3 * (seg.options.length - 1)) / seg.options.length
                    height: seg.height - 6
                    radius: 8
                    color: selected ? Qt.alpha("#7280FF", 0.16)
                         : segHover.hovered ? "#18213D" : "transparent"
                    border.width: 1
                    border.color: selected ? Qt.alpha("#7280FF", 0.5) : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }

                    activeFocusOnTab: true
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: modelData.label
                    Accessible.checked: selected
                    Keys.onReturnPressed: seg.picked(modelData.key)
                    Keys.onSpacePressed: seg.picked(modelData.key)

                    Label {
                        anchors.centerIn: parent
                        text: segment.modelData.label
                        color: segment.selected ? "#EAEEFB" : "#A3AECF"
                        font.pixelSize: 13
                        font.weight: segment.selected ? Font.DemiBold : Font.Normal
                    }

                    HoverHandler { id: segHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: seg.picked(segment.modelData.key) }
                }
            }
        }
    }

    // Case à cocher.
    component CheckRow: Item {
        id: check

        property string label: ""
        property bool checked: false

        signal toggled()

        implicitHeight: 28
        implicitWidth: checkRow.implicitWidth

        activeFocusOnTab: true
        Accessible.role: Accessible.CheckBox
        Accessible.name: label
        Accessible.checked: checked
        Keys.onReturnPressed: check.toggled()
        Keys.onSpacePressed: check.toggled()

        Row {
            id: checkRow

            anchors.verticalCenter: parent.verticalCenter
            spacing: 10

            Rectangle {
                width: 18
                height: 18
                radius: 5
                anchors.verticalCenter: parent.verticalCenter
                color: check.checked ? "#7280FF" : "#0E1529"
                border.width: 1
                border.color: check.activeFocus ? "#7280FF"
                            : check.checked ? "#7280FF"
                            : checkHover.hovered ? Qt.alpha("#7280FF", 0.6) : "#222C4C"

                Text {
                    visible: check.checked
                    anchors.centerIn: parent
                    text: "\u2713"
                    color: "white"
                    font.pixelSize: 12
                    font.bold: true
                }
            }
            Label {
                anchors.verticalCenter: parent.verticalCenter
                text: check.label
                color: "#A3AECF"
                font.pixelSize: 13
            }
        }

        HoverHandler { id: checkHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: check.toggled() }
    }

    Local.SearchField {
        id: searchField

        Layout.fillWidth: true
        placeholder: qsTr("Rechercher une table ou une colonne...")
        onTextChanged: root.searchText = text
    }

    ChoiceField {
        Layout.fillWidth: true
        fieldHeight: 38
        options: root.schemaOptions
        currentKey: root.schemaKey
        onPicked: (key) => root.schemaKey = key
    }

    KindSwitch {
        Layout.fillWidth: true
        options: [
            { key: "all",   label: qsTr("Tout") },
            { key: "table", label: qsTr("Tables") },
            { key: "view",  label: qsTr("Vues") }
        ]
        currentKey: root.kindFilter
        onPicked: (key) => root.kindFilter = key
    }

    CheckRow {
        Layout.fillWidth: true
        label: qsTr("Uniquement les objets avec relations")
        checked: root.onlyWithRelations
        onToggled: root.onlyWithRelations = !root.onlyWithRelations
    }
}

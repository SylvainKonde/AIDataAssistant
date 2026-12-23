import QtQuick
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Champ de recherche (frontend/components/SearchField.qml)
 * Loupe dessinée en vectoriel, bouton d'effacement, Échap pour vider.
 */
Rectangle {
    id: root

    property alias text: input.text
    property string placeholder: ""
    readonly property bool hasFocus: input.activeFocus

    // Émis quand l'utilisateur vide le champ (bouton ou Échap).
    signal cleared()

    function clear() {
        input.clear()
        root.cleared()
    }
    function focusField() {
        input.forceActiveFocus()
    }

    readonly property QtObject theme: QtObject {
        readonly property color field:         "#0E1529"
        readonly property color border:        "#222C4C"
        readonly property color hover:         "#18213D"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    implicitHeight: 40
    radius: 10
    color: theme.field
    border.width: 1
    border.color: input.activeFocus ? theme.accent
                : fieldHover.hovered ? Qt.alpha(theme.accent, 0.45)
                : theme.border
    Behavior on border.color { ColorAnimation { duration: 120 } }

    HoverHandler { id: fieldHover }

    // Loupe : un cercle et un manche
    Item {
        id: glass

        x: 13
        anchors.verticalCenter: parent.verticalCenter
        width: 16
        height: 16

        Rectangle {
            width: 11
            height: 11
            radius: 5.5
            color: "transparent"
            border.width: 1.6
            border.color: input.activeFocus ? root.theme.accent : root.theme.textMuted
        }
        Rectangle {
            x: 9
            y: 8.6
            width: 6
            height: 1.6
            radius: 0.8
            rotation: 45
            transformOrigin: Item.Left
            color: input.activeFocus ? root.theme.accent : root.theme.textMuted
        }
    }

    TextField {
        id: input

        anchors.fill: parent
        leftPadding: 38
        rightPadding: 36
        color: root.theme.textPrimary
        placeholderText: root.placeholder
        placeholderTextColor: root.theme.textMuted
        selectionColor: root.theme.accent
        selectedTextColor: "white"
        font.family: root.theme.fontFamily
        font.pixelSize: 14
        verticalAlignment: TextInput.AlignVCenter
        background: null

        Keys.onEscapePressed: (event) => {
            if (input.text.length > 0) {
                root.clear()
                event.accepted = true
            } else {
                event.accepted = false
            }
        }
    }

    // Bouton d'effacement
    Item {
        id: clearButton

        visible: input.text.length > 0
        anchors.right: parent.right
        anchors.rightMargin: 6
        anchors.verticalCenter: parent.verticalCenter
        width: 26
        height: 26

        Rectangle {
            anchors.fill: parent
            radius: 8
            color: clearHover.hovered ? root.theme.hover : "transparent"
        }
        Text {
            anchors.centerIn: parent
            text: "\u2715"
            font.pixelSize: 12
            color: root.theme.textSecondary
        }

        Accessible.role: Accessible.Button
        Accessible.name: qsTr("Effacer la recherche")
        HoverHandler { id: clearHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.clear() }
    }
}

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Barre d'outils de l'éditeur de rapports.
 * Aucun bouton ne prend le focus : la sélection du texte est conservée.
 */
Flow {
    id: root

    property var current: ({})      // état du texte au curseur
    property bool canUndo: false
    property bool canRedo: false

    signal action(string name, var value)   // mise en forme (Python)
    signal command(string name)             // commandes de l'éditeur

    readonly property var sizes: [8, 9, 10, 11, 12, 14, 15, 16, 18, 20, 24, 28, 36]

    spacing: 4

    component Tool: ToolButton {
        id: tool
        property bool active: false
        property string hint: ""
        focusPolicy: Qt.NoFocus
        implicitHeight: 30
        implicitWidth: Math.max(30, label.implicitWidth + 16)
        opacity: enabled ? 1 : 0.4
        Accessible.name: hint
        ToolTip.visible: hovered && hint !== ""
        ToolTip.text: hint
        ToolTip.delay: 500
        contentItem: Text {
            id: label
            text: tool.text
            font: tool.font
            color: "#EAEEFB"
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 7
            color: tool.active ? "#5B63F0" : tool.hovered ? "#222C4C" : "#18213D"
        }
    }

    component Choice: ComboBox {
        implicitHeight: 30
        focusPolicy: Qt.NoFocus
        palette.button: "#18213D"
        palette.buttonText: "#EAEEFB"
        palette.window: "#131B34"
        palette.text: "#EAEEFB"
        palette.dark: "#A3AECF"
        palette.light: "#222C4C"
        palette.midlight: "#222C4C"
        palette.mid: "#222C4C"
    }

    component Swatch: Tool {
        id: swatch
        property color sample: "transparent"
        implicitWidth: 24
        Rectangle {
            anchors.centerIn: parent
            width: 14
            height: 14
            radius: 3
            color: swatch.sample
            border.width: 1
            border.color: "#A3AECF"
        }
    }

    Tool { text: "\u21B6"; hint: qsTr("Annuler (Ctrl+Z)"); enabled: root.canUndo; onClicked: root.command("undo") }
    Tool { text: "\u21B7"; hint: qsTr("Rétablir"); enabled: root.canRedo; onClicked: root.command("redo") }
    Tool { text: qsTr("Couper"); hint: qsTr("Couper (Ctrl+X)"); onClicked: root.command("cut") }
    Tool { text: qsTr("Copier"); hint: qsTr("Copier (Ctrl+C)"); onClicked: root.command("copy") }
    Tool { text: qsTr("Coller"); hint: qsTr("Coller (Ctrl+V), sans images"); onClicked: root.action("paste", "") }

    Tool { text: qsTr("Titre"); active: root.current.heading === 1; onClicked: root.action("heading", 1) }
    Tool { text: qsTr("Sous-titre"); active: root.current.heading === 2; onClicked: root.action("heading", 2) }
    Tool { text: qsTr("Paragraphe"); active: root.current.heading === 0; onClicked: root.action("heading", 0) }

    Choice {
        width: 170
        model: Qt.fontFamilies()
        currentIndex: model.indexOf(root.current.family)
        displayText: root.current.family || ""
        Accessible.name: qsTr("Police")
        onActivated: (index) => root.action("family", model[index])
    }
    Choice {
        width: 70
        model: root.sizes
        currentIndex: root.sizes.indexOf(root.current.size)
        displayText: root.current.size || ""
        Accessible.name: qsTr("Taille")
        onActivated: (index) => root.action("size", root.sizes[index])
    }

    Tool { text: "G"; font.bold: true; hint: qsTr("Gras (Ctrl+B)"); active: root.current.bold === true; onClicked: root.action("bold", "") }
    Tool { text: "I"; font.italic: true; hint: qsTr("Italique (Ctrl+I)"); active: root.current.italic === true; onClicked: root.action("italic", "") }
    Tool { text: "S"; font.underline: true; hint: qsTr("Souligné (Ctrl+U)"); active: root.current.underline === true; onClicked: root.action("underline", "") }

    Label { height: 30; verticalAlignment: Text.AlignVCenter; text: qsTr("Texte"); color: "#A3AECF"; leftPadding: 6 }
    Repeater {
        model: ["#111111", "#C62828", "#1565C0", "#2E7D32", "#6A1B9A"]
        delegate: Swatch {
            required property string modelData
            sample: modelData
            hint: qsTr("Couleur du texte %1").arg(modelData)
            onClicked: root.action("color", modelData)
        }
    }
    Label { height: 30; verticalAlignment: Text.AlignVCenter; text: qsTr("Surligner"); color: "#A3AECF"; leftPadding: 6 }
    Repeater {
        model: ["#FFF176", "#A5D6A7", "#90CAF9"]
        delegate: Swatch {
            required property string modelData
            sample: modelData
            hint: qsTr("Surligner %1").arg(modelData)
            onClicked: root.action("highlight", modelData)
        }
    }
    Tool { text: "\u2298"; hint: qsTr("Retirer le surlignage"); onClicked: root.action("highlight", "") }

    Tool { text: qsTr("Gauche"); active: root.current.align === "left"; onClicked: root.action("align", "left") }
    Tool { text: qsTr("Centré"); active: root.current.align === "center"; onClicked: root.action("align", "center") }
    Tool { text: qsTr("Droite"); active: root.current.align === "right"; onClicked: root.action("align", "right") }
    Tool { text: qsTr("Justifié"); active: root.current.align === "justify"; onClicked: root.action("align", "justify") }
    Tool { text: qsTr("• Puces"); active: root.current.list === "bullet"; onClicked: root.action("list", "bullet") }
    Tool { text: qsTr("1. Numéros"); active: root.current.list === "number"; onClicked: root.action("list", "number") }

    Tool {
        text: qsTr("Tableau…")
        enabled: root.current.inTable !== true
        onClicked: tablePopup.open()

        Popup {
            id: tablePopup
            y: parent.height + 4
            padding: 12
            background: Rectangle { radius: 10; color: "#131B34"; border.color: "#222C4C" }
            contentItem: GridLayout {
                columns: 2
                Label { text: qsTr("Lignes"); color: "#EAEEFB" }
                SpinBox { id: rowsBox; from: 1; to: 50; value: 3 }
                Label { text: qsTr("Colonnes"); color: "#EAEEFB" }
                SpinBox { id: columnsBox; from: 1; to: 10; value: 3 }
                AppButton {
                    Layout.columnSpan: 2
                    variant: "primary"
                    compact: true
                    label: qsTr("Insérer")
                    onClicked: {
                        tablePopup.close()
                        root.action("table", rowsBox.value + "x" + columnsBox.value)
                    }
                }
            }
        }
    }
    Tool { text: qsTr("Image…"); hint: qsTr("Insérer une image"); onClicked: root.command("image") }
    Repeater {
        model: root.current.inImage === true ? [25, 50, 75, 100] : []
        delegate: Tool {
            required property int modelData
            text: modelData + " %"
            hint: qsTr("Largeur de l'image")
            onClicked: root.action("imageSize", modelData)
        }
    }
    Tool { visible: root.current.inTable === true; text: qsTr("+ Ligne"); onClicked: root.action("addRow", "") }
    Tool { visible: root.current.inTable === true; text: qsTr("+ Colonne"); onClicked: root.action("addColumn", "") }
    Tool { visible: root.current.inTable === true; text: qsTr("− Ligne"); onClicked: root.action("removeRow", "") }
    Tool { visible: root.current.inTable === true; text: qsTr("− Colonne"); onClicked: root.action("removeColumn", "") }
}

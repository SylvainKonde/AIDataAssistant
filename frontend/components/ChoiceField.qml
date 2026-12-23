import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Liste déroulante (frontend/components/ChoiceField.qml)
 * Extraction de l'inline `ChoiceField` de DataSourcesPage.qml.
 *
 * `options` : [{ key, label }]. Le parent garde la maîtrise de `currentKey` :
 * le composant émet `picked(key)` et ne modifie pas `currentKey` lui-même.
 */
ColumnLayout {
    id: root

    property string label: ""
    property var options: []
    property string currentKey: ""
    // Texte affiché quand aucune option ne correspond à `currentKey`.
    property string placeholder: ""
    property int fieldHeight: 40

    signal picked(string key)

    readonly property QtObject theme: QtObject {
        readonly property color card:          "#131B34"
        readonly property color field:         "#0E1529"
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

    spacing: 6
    opacity: enabled ? 1.0 : 0.5

    function syncIndex() {
        let idx = -1
        for (let i = 0; i < options.length; ++i) {
            if (options[i].key === currentKey) {
                idx = i
                break
            }
        }
        combo.currentIndex = idx
    }
    onCurrentKeyChanged: syncIndex()
    onOptionsChanged: Qt.callLater(root.syncIndex)
    Component.onCompleted: syncIndex()

    Label {
        visible: root.label.length > 0
        text: root.label
        color: root.theme.textSecondary
        font.family: root.theme.fontFamily
        font.pixelSize: 13
        font.weight: Font.Medium
    }

    ComboBox {
        id: combo

        Layout.fillWidth: true
        implicitHeight: root.fieldHeight
        model: root.options
        textRole: "label"
        font.family: root.theme.fontFamily
        font.pixelSize: 14
        onActivated: (index) => root.picked(root.options[index].key)

        background: Rectangle {
            radius: 10
            color: root.theme.field
            border.width: 1
            border.color: (combo.activeFocus || combo.popup.visible) ? root.theme.accent
                        : combo.hovered ? Qt.alpha(root.theme.accent, 0.45)
                        : root.theme.border
        }

        contentItem: Text {
            leftPadding: 12
            rightPadding: 34
            text: combo.currentIndex >= 0 ? combo.displayText : root.placeholder
            color: combo.currentIndex >= 0 ? root.theme.textPrimary : root.theme.textMuted
            font: combo.font
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        indicator: Text {
            x: combo.width - width - 12
            y: (combo.height - height) / 2
            text: "\u25BE"
            color: root.theme.textSecondary
            font.pixelSize: 14
        }

        delegate: ItemDelegate {
            id: option

            required property var modelData
            required property int index

            width: combo.width - 12
            height: 38
            highlighted: combo.highlightedIndex === index

            contentItem: Text {
                leftPadding: 6
                text: option.modelData.label
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 14
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }
            background: Rectangle {
                radius: 8
                color: option.highlighted ? root.theme.hover : "transparent"
            }
        }

        popup: Popup {
            y: combo.height + 4
            width: combo.width
            implicitHeight: Math.min(contentItem.implicitHeight + 12, 280)
            padding: 6

            contentItem: ListView {
                clip: true
                implicitHeight: contentHeight
                model: combo.popup.visible ? combo.delegateModel : null
                currentIndex: combo.highlightedIndex
                ScrollIndicator.vertical: ScrollIndicator {}
            }
            background: Rectangle {
                radius: 10
                color: root.theme.card
                border.width: 1
                border.color: root.theme.border
            }
        }
    }
}

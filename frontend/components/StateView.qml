import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Écran d'état (frontend/components/StateView.qml)
 *
 * Affiche une icône (ou un indicateur d'activité), un titre, un message,
 * un détail technique facultatif et une action facultative.
 * Sert aux états : aucune connexion, aucune exploration, chargement,
 * erreur, aucun résultat, aucune sélection.
 *
 * Le composant remplit l'espace que le parent lui donne (anchors.fill, Layout...).
 */
Item {
    id: root

    property string iconText: ""
    property string title: ""
    property string message: ""
    // Détail technique (ex. message d'erreur nettoyé) : affiché dans un encadré.
    property string detail: ""
    // "neutral", "warning" ou "error".
    property string tone: "neutral"
    // Remplace l'icône par un indicateur d'activité.
    property bool busy: false
    // Version réduite, pour les petits panneaux.
    property bool compact: false

    property string actionLabel: ""
    property string actionIcon: ""
    property string actionVariant: "primary"

    signal actionClicked()

    readonly property QtObject theme: QtObject {
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color warning:       "#F5B544"
        readonly property color danger:        "#F2677A"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    readonly property color toneColor: tone === "error"   ? theme.danger
                                     : tone === "warning" ? theme.warning
                                     : theme.accent

    implicitHeight: content.implicitHeight + 32

    ColumnLayout {
        id: content

        anchors.centerIn: parent
        width: Math.min(root.width - 32, root.compact ? 300 : 460)
        spacing: root.compact ? 8 : 12

        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: root.compact ? 48 : 72
            Layout.preferredHeight: Layout.preferredWidth
            radius: root.compact ? 14 : 20
            color: Qt.alpha(root.toneColor, 0.14)

            Text {
                visible: !root.busy
                anchors.centerIn: parent
                text: root.iconText
                color: root.toneColor
                font.pixelSize: root.compact ? 22 : 32
            }

            // Indicateur d'activité : anneau avec un point qui tourne
            Item {
                id: spinner

                visible: root.busy
                anchors.centerIn: parent
                width: root.compact ? 22 : 30
                height: width

                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: "transparent"
                    border.width: 3
                    border.color: Qt.alpha(root.toneColor, 0.25)
                }
                Rectangle {
                    width: 6
                    height: 6
                    radius: 3
                    color: root.toneColor
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: -1.5
                }
                RotationAnimator on rotation {
                    from: 0
                    to: 360
                    duration: 1000
                    loops: Animation.Infinite
                    running: root.busy && root.visible
                }
            }
        }

        Label {
            Layout.fillWidth: true
            visible: root.title.length > 0
            horizontalAlignment: Text.AlignHCenter
            text: root.title
            color: root.theme.textPrimary
            font.family: root.theme.fontFamily
            font.pixelSize: root.compact ? 15 : 20
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
        }

        Label {
            Layout.fillWidth: true
            visible: root.message.length > 0
            horizontalAlignment: Text.AlignHCenter
            text: root.message
            color: root.theme.textSecondary
            font.family: root.theme.fontFamily
            font.pixelSize: root.compact ? 12 : 14
            wrapMode: Text.WordWrap
        }

        Rectangle {
            Layout.fillWidth: true
            visible: root.detail.length > 0
            implicitHeight: detailLabel.implicitHeight + 24
            radius: 10
            color: Qt.alpha(root.toneColor, 0.10)
            border.width: 1
            border.color: Qt.alpha(root.toneColor, 0.35)

            Label {
                id: detailLabel

                anchors.fill: parent
                anchors.margins: 12
                text: root.detail
                color: root.theme.textSecondary
                font.family: root.theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }
        }

        AppButton {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 6
            visible: root.actionLabel.length > 0
            compact: root.compact
            variant: root.actionVariant
            iconText: root.actionIcon
            label: root.actionLabel
            onClicked: root.actionClicked()
        }
    }
}

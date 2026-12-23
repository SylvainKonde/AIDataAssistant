import QtQuick
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Bouton réutilisable
 * (frontend/components/AppButton.qml)
 *
 * Extraction du composant inline `AppButton` de DataSourcesPage.qml,
 * avec les mêmes propriétés, plus quelques ajouts (voir « Ajouts »).
 *
 * Variantes (`variant`) :
 *   - "primary"   : action principale, fond accent ;
 *   - "secondary" : action courante, fond carte avec bordure (défaut) ;
 *   - "danger"    : action destructrice, teinte rouge ;
 *   - "ghost"     : sans fond ni bordure, pour les actions discrètes.
 *
 * Ajouts :
 *   - `busy` : affiche un indicateur d'activité et bloque les clics ;
 *   - `toolTipText` : infobulle facultative ;
 *   - `fullWidth` n'existe pas : la largeur se règle depuis le parent
 *     (Layout.fillWidth, width...).
 *
 * Le composant ne contient aucune logique métier : il émet `clicked()`.
 */
Rectangle {
    id: root

    // ------------------------------------------------------------------
    // API publique : propriétés
    // ------------------------------------------------------------------

    // Texte du bouton (peut être vide pour un bouton à icône seule).
    property string label: ""

    // Icône : caractère ou symbole Unicode (facultatif).
    property string iconText: ""

    // "primary", "secondary", "danger" ou "ghost".
    property string variant: "secondary"

    // Version réduite (hauteur 34 px au lieu de 42 px).
    property bool compact: false

    // Opération en cours : le bouton affiche un indicateur et n'émet plus `clicked()`.
    property bool busy: false

    // Infobulle (aucune si vide).
    property string toolTipText: ""

    // Lecture seule : vrai quand la souris survole un bouton actif.
    readonly property bool hovered: hoverHandler.hovered && root.enabled && !root.busy

    // Lecture seule : le bouton peut-il réagir aux clics ?
    readonly property bool interactive: root.enabled && !root.busy

    // ------------------------------------------------------------------
    // API publique : signal
    // ------------------------------------------------------------------
    signal clicked()

    // ------------------------------------------------------------------
    // Thème (aligné sur main.qml, Sidebar.qml, TopBar.qml, StatCard.qml...)
    // ------------------------------------------------------------------
    readonly property QtObject theme: QtObject {
        readonly property color card:          "#131B34"
        readonly property color cardHover:     "#192345"
        readonly property color hover:         "#18213D"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color accent:        "#7280FF"
        readonly property color accentStrong:  "#5B63F0"
        readonly property color danger:        "#F2677A"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    // Couleur du texte et de l'icône selon la variante.
    readonly property color foreground: variant === "primary" ? "white"
                                      : variant === "danger"  ? theme.danger
                                      : theme.textPrimary

    // ------------------------------------------------------------------
    // Apparence
    // ------------------------------------------------------------------
    implicitHeight: compact ? 34 : 42
    implicitWidth: contentRow.implicitWidth + (compact ? 24 : 36)
    radius: compact ? 9 : 11
    opacity: root.enabled ? 1.0 : 0.45

    color: variant === "primary" ? (hovered ? theme.accentStrong : theme.accent)
         : variant === "danger"  ? Qt.alpha(theme.danger, hovered ? 0.22 : 0.10)
         : variant === "ghost"   ? (hovered ? theme.hover : "transparent")
         : (hovered ? theme.cardHover : theme.card)

    border.width: 1
    border.color: activeFocus ? theme.accent
                : variant === "danger"    ? Qt.alpha(theme.danger, 0.40)
                : variant === "secondary" ? (hovered ? Qt.alpha(theme.accent, 0.45) : theme.border)
                : "transparent"

    Behavior on color { ColorAnimation { duration: 120 } }
    Behavior on border.color { ColorAnimation { duration: 120 } }

    // ------------------------------------------------------------------
    // Accessibilité et clavier
    // ------------------------------------------------------------------
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: label.length > 0
                     ? label
                     : (toolTipText.length > 0
                        ? toolTipText
                        : iconText)
    Accessible.onPressAction: root.activate()
    Keys.onReturnPressed: root.activate()
    Keys.onEnterPressed: root.activate()
    Keys.onSpacePressed: root.activate()

    // Émet `clicked()` seulement si le bouton est actif et libre.
    function activate() {
        if (root.interactive)
            root.clicked()
    }

    ToolTip.visible: hoverHandler.hovered && toolTipText.length > 0
    ToolTip.text: toolTipText
    ToolTip.delay: 500

    // ------------------------------------------------------------------
    // Contenu
    // ------------------------------------------------------------------
    Row {
        id: contentRow

        anchors.centerIn: parent
        spacing: 8

        // Indicateur d'activité (remplace l'icône pendant `busy`).
        BusyIndicator {
            visible: root.busy
            running: root.busy
            width: root.compact ? 16 : 18
            height: width
            padding: 0
            anchors.verticalCenter: parent.verticalCenter

            contentItem: Item {
                Rectangle {
                    id: spinner

                    anchors.centerIn: parent
                    width: Math.min(parent.width, parent.height)
                    height: width
                    radius: width / 2
                    color: "transparent"
                    border.width: 2
                    border.color: Qt.alpha(root.foreground, 0.30)

                    // Arc visible : petit point qui tourne autour du cercle
                    Rectangle {
                        width: 4
                        height: 4
                        radius: 2
                        color: root.foreground
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: -1
                    }

                    RotationAnimator on rotation {
                        from: 0
                        to: 360
                        duration: 900
                        loops: Animation.Infinite
                        running: root.busy
                    }
                }
            }
        }

        Text {
            visible: root.iconText.length > 0 && !root.busy
            anchors.verticalCenter: parent.verticalCenter
            text: root.iconText
            color: root.foreground
            font.pixelSize: root.compact ? 14 : 16
        }

        Label {
            visible: root.label.length > 0
            anchors.verticalCenter: parent.verticalCenter
            text: root.label
            color: root.foreground
            font.family: root.theme.fontFamily
            font.pixelSize: root.compact ? 13 : 14
            font.weight: Font.DemiBold
        }
    }

    // ------------------------------------------------------------------
    // Souris
    // ------------------------------------------------------------------
    HoverHandler {
        id: hoverHandler
        cursorShape: root.interactive ? Qt.PointingHandCursor : Qt.ArrowCursor
    }
    TapHandler {
        enabled: root.interactive
        onTapped: root.activate()
    }
}

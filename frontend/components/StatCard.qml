import QtQuick
import QtQuick.Controls

/*
 * AI Data Assistant - Carte statistique réutilisable
 * (frontend/components/StatCard.qml)
 *
 * Contenu :
 *   - icône dans un conteneur coloré ;
 *   - titre (texte secondaire) ;
 *   - valeur principale ;
 *   - description complémentaire ;
 *   - indicateur d'évolution facultatif (hausse ou baisse).
 *
 * Contrat avec la page qui l'utilise :
 *   - toutes les données arrivent par propriétés, rien n'est codé en dur ;
 *   - la largeur est imposée par le parent (Layout, Grid, width...) ;
 *   - la hauteur s'adapte au contenu, sauf si le parent la fixe.
 */
Rectangle {
    id: root

    // ------------------------------------------------------------------
    // API publique : contenu
    // ------------------------------------------------------------------

    // Titre de la statistique (ex. « Requêtes exécutées »).
    property string title: ""

    // Valeur principale (ex. "248" ou "12,4 k").
    property string value: ""

    // Texte complémentaire sous la valeur.
    property string description: ""

    // Icône : caractère ou symbole Unicode.
    property string iconText: ""

    // Couleur d'accent : teinte de l'icône, du conteneur et de la bordure au survol.
    property color accentColor: "#7280FF"

    // ------------------------------------------------------------------
    // API publique : évolution (facultative)
    // ------------------------------------------------------------------

    // Texte de l'évolution (ex. "+12 %", "-3").
    property string trend: ""

    // Vrai si l'évolution est favorable (vert), faux sinon (rouge).
    property bool trendPositive: true

    // Affiche l'évolution. Par défaut, elle apparaît dès que `trend` n'est pas vide.
    property bool showTrend: trend.length > 0

    // ------------------------------------------------------------------
    // API publique : options
    // ------------------------------------------------------------------

    // Affiche une pastille « DÉMO » (valeurs provisoires).
    property bool demo: false
    property string demoText: qsTr("DÉMO")

    // Rend la carte cliquable : curseur main, focus clavier et signal `clicked()`.
    property bool clickable: false

    // Texte de l'infobulle (aucune si vide).
    property string toolTipText: ""

    // Lecture seule : vrai quand la souris survole la carte.
    readonly property bool hovered: hoverHandler.hovered

    // ------------------------------------------------------------------
    // API publique : signal
    // ------------------------------------------------------------------
    signal clicked()

    // ------------------------------------------------------------------
    // Thème (aligné sur main.qml, Sidebar.qml, TopBar.qml et Dashboard.qml)
    // ------------------------------------------------------------------
    readonly property QtObject theme: QtObject {
        readonly property color card:          "#131B34"
        readonly property color cardHover:     "#192345"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color success:       "#2DD4A7"
        readonly property color danger:        "#F2677A"
        readonly property color warning:       "#F5B544"
        readonly property int radius: 14
        readonly property string fontFamily: Qt.platform.os === "windows" ? "Segoe UI"
                                           : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                           : "Inter"
    }

    readonly property color trendColor: trendPositive ? theme.success : theme.danger

    // ------------------------------------------------------------------
    // Apparence
    // ------------------------------------------------------------------
    implicitWidth: 240
    implicitHeight: contentColumn.implicitHeight + 40

    radius: theme.radius
    color: hovered ? theme.cardHover : theme.card
    border.width: 1
    border.color: (hovered || activeFocus) ? Qt.alpha(accentColor, 0.55) : theme.border

    Behavior on color { ColorAnimation { duration: 120 } }
    Behavior on border.color { ColorAnimation { duration: 120 } }

    // Accessibilité et navigation clavier
    activeFocusOnTab: clickable
    Accessible.role: clickable ? Accessible.Button : Accessible.StaticText
    Accessible.name: title
    Accessible.description: value + (description.length > 0 ? ", " + description : "")
    Accessible.onPressAction: if (root.clickable) root.clicked()
    Keys.onReturnPressed: if (root.clickable) root.clicked()
    Keys.onEnterPressed: if (root.clickable) root.clicked()
    Keys.onSpacePressed: if (root.clickable) root.clicked()

    ToolTip.visible: hoverHandler.hovered && toolTipText.length > 0
    ToolTip.text: toolTipText
    ToolTip.delay: 500

    HoverHandler {
        id: hoverHandler
        cursorShape: root.clickable ? Qt.PointingHandCursor : Qt.ArrowCursor
    }
    TapHandler {
        enabled: root.clickable
        onTapped: root.clicked()
    }

    // ==================================================================
    // CONTENU
    // ==================================================================
    Column {
        id: contentColumn

        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 20
        spacing: 4

        // Ligne du haut : icône à gauche, évolution ou pastille « DÉMO » à droite
        Item {
            width: parent.width
            height: 40

            Rectangle {
                id: iconBox

                width: 40
                height: 40
                radius: 11
                color: Qt.alpha(root.accentColor, 0.16)

                Text {
                    anchors.centerIn: parent
                    text: root.iconText
                    color: root.accentColor
                    font.pixelSize: 20
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }

            Row {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8

                // Pastille « DÉMO »
                Rectangle {
                    visible: root.demo
                    anchors.verticalCenter: parent.verticalCenter
                    width: demoLabel.implicitWidth + 14
                    height: 20
                    radius: 6
                    color: Qt.alpha(root.theme.warning, 0.14)

                    Label {
                        id: demoLabel
                        anchors.centerIn: parent
                        text: root.demoText
                        color: root.theme.warning
                        font.family: root.theme.fontFamily
                        font.pixelSize: 10
                        font.weight: Font.Bold
                    }
                }

                // Indicateur d'évolution
                Rectangle {
                    visible: root.showTrend
                    anchors.verticalCenter: parent.verticalCenter
                    width: trendRow.implicitWidth + 16
                    height: 24
                    radius: 12
                    color: Qt.alpha(root.trendColor, 0.14)

                    Row {
                        id: trendRow
                        anchors.centerIn: parent
                        spacing: 4

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: root.trendPositive ? "\u25B2" : "\u25BC"
                            color: root.trendColor
                            font.pixelSize: 9
                        }
                        Label {
                            anchors.verticalCenter: parent.verticalCenter
                            text: root.trend
                            color: root.trendColor
                            font.family: root.theme.fontFamily
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }
        }

        // Espacement entre la ligne d'icône et la valeur
        Item { width: 1; height: 6 }

        // Valeur principale
        Label {
            width: parent.width
            text: root.value
            color: root.theme.textPrimary
            font.family: root.theme.fontFamily
            font.pixelSize: 30
            font.weight: Font.Bold
            elide: Text.ElideRight
        }

        // Titre
        Label {
            width: parent.width
            visible: root.title.length > 0
            text: root.title
            color: root.theme.textSecondary
            font.family: root.theme.fontFamily
            font.pixelSize: 13
            elide: Text.ElideRight
        }

        // Description
        Label {
            width: parent.width
            visible: root.description.length > 0
            text: root.description
            color: root.theme.textMuted
            font.family: root.theme.fontFamily
            font.pixelSize: 12
            elide: Text.ElideRight
        }
    }
}

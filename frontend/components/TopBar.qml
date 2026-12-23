import QtQuick
import QtQuick.Controls

/*
 * AI Data Assistant - Barre supérieure
 * (frontend/components/TopBar.qml)
 *
 * De gauche à droite :
 *   1. Titre de la page + chemin de navigation
 *   2. Indicateur d'état de la connexion
 *   3. Bouton de notifications (avec pastille)
 *   4. Profil utilisateur (avatar, nom, menu déroulant)
 *
 * Contrat avec le parent :
 *   - le parent fournit les données par propriétés (titre, utilisateur, connexion) ;
 *   - le composant émet des signaux pour chaque action de l'utilisateur ;
 *   - le composant ne contient aucune logique métier ni accès aux données.
 */
Rectangle {
    id: root

    // ------------------------------------------------------------------
    // API publique : propriétés
    // ------------------------------------------------------------------

    // Titre de la page affichée (ex. « Tableau de bord »).
    property string pageTitle: ""

    // Section ou chemin de navigation, affiché sous le titre
    // (ex. « Vue d'ensemble »). Laisser vide pour n'afficher que rootLabel.
    property string pageSubtitle: ""

    // Racine du fil d'Ariane.
    property string rootLabel: "AI Data Assistant"

    // Utilisateur.
    property string userName: qsTr("Utilisateur")
    property string userRole: ""
    // Initiales de l'avatar : calculées depuis userName, remplaçables par le parent.
    property string userInitials: root.computeInitials(userName)

    // État de la connexion : "connected", "connecting", "disconnected" ou "error".
    property string connectionStatus: "disconnected"
    // Nom de la connexion active (ex. « ventes_prod · PostgreSQL »). Optionnel.
    property string connectionName: ""

    // Nombre de notifications non lues (la pastille est masquée à 0).
    property int notificationCount: 0

    // Affiche le nom et le rôle à côté de l'avatar quand la place le permet.
    readonly property bool showUserDetails: width >= 960

    // ------------------------------------------------------------------
    // API publique : signaux
    // ------------------------------------------------------------------
    signal notificationsClicked()
    signal connectionClicked()
    signal profileRequested()
    signal preferencesRequested()
    signal logoutRequested()

    // ------------------------------------------------------------------
    // Apparence
    // ------------------------------------------------------------------
    implicitHeight: 76
    height: implicitHeight

    // Légèrement différent du fond du contenu (#0B1020) et de la barre latérale (#0F1730).
    color: theme.topBar

    readonly property QtObject theme: QtObject {
        readonly property color topBar:        "#0D1428"
        readonly property color hover:         "#18213D"
        readonly property color card:          "#131B34"
        readonly property color cardHover:     "#192345"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color accentViolet:  "#8B5CF6"
        readonly property color accentSoft:    Qt.alpha("#7280FF", 0.16)
        readonly property color success:       "#2DD4A7"
        readonly property color warning:       "#F5B544"
        readonly property color danger:        "#F2677A"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    readonly property int sidePadding: 32

    // ------------------------------------------------------------------
    // Fonctions utilitaires
    // ------------------------------------------------------------------

    // « Jean Dupont » -> « JD », « Alice » -> « A ».
    function computeInitials(name) {
        const parts = String(name).trim().split(/\s+/).filter(p => p.length > 0)
        if (parts.length === 0)
            return "?"
        if (parts.length === 1)
            return parts[0].charAt(0).toUpperCase()
        return (parts[0].charAt(0) + parts[parts.length - 1].charAt(0)).toUpperCase()
    }

    function statusColor() {
        switch (connectionStatus) {
        case "connected":  return theme.success
        case "connecting": return theme.warning
        case "error":      return theme.danger
        default:           return theme.textMuted
        }
    }

    function statusText() {
        switch (connectionStatus) {
        case "connected":  return qsTr("Connecté")
        case "connecting": return qsTr("Connexion en cours…")
        case "error":      return qsTr("Erreur de connexion")
        default:           return qsTr("Aucune connexion")
        }
    }

    // ==================================================================
    // COMPOSANTS RÉUTILISABLES
    // (les inline components reçoivent leur thème par propriété)
    // ==================================================================

    // Bouton générique de la barre : fond, bordure, survol, focus, clic.
    component BarButton: Rectangle {
        id: btn

        property var theme
        property string accessibleName: ""
        property string toolTipText: ""
        readonly property bool hovered: hoverHandler.hovered

        signal clicked()

        color: hovered ? theme.cardHover : theme.card
        border.width: 1
        border.color: activeFocus ? theme.accent
                    : hovered     ? Qt.alpha(theme.accent, 0.45)
                    : theme.border
        Behavior on color { ColorAnimation { duration: 120 } }
        Behavior on border.color { ColorAnimation { duration: 120 } }

        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: accessibleName
        Accessible.onPressAction: btn.clicked()
        Keys.onReturnPressed: btn.clicked()
        Keys.onEnterPressed: btn.clicked()
        Keys.onSpacePressed: btn.clicked()

        ToolTip.visible: hoverHandler.hovered && toolTipText.length > 0
        ToolTip.text: toolTipText
        ToolTip.delay: 500

        HoverHandler {
            id: hoverHandler
            cursorShape: Qt.PointingHandCursor
        }
        TapHandler {
            onTapped: btn.clicked()
        }
    }

    // Entrée du menu déroulant du profil.
    component MenuEntry: Rectangle {
        id: entry

        property var theme
        property string iconText: ""
        property string label: ""
        property bool danger: false
        readonly property bool hovered: entryHover.hovered

        signal triggered()

        implicitHeight: 38
        radius: 8
        color: hovered ? (danger ? Qt.alpha(theme.danger, 0.14) : theme.hover) : "transparent"
        border.width: 1
        border.color: activeFocus ? theme.accent : "transparent"
        Behavior on color { ColorAnimation { duration: 100 } }

        activeFocusOnTab: true
        Accessible.role: Accessible.MenuItem
        Accessible.name: label
        Accessible.onPressAction: entry.triggered()
        Keys.onReturnPressed: entry.triggered()
        Keys.onEnterPressed: entry.triggered()
        Keys.onSpacePressed: entry.triggered()

        Text {
            id: entryIcon
            anchors.left: parent.left
            anchors.leftMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            width: 20
            horizontalAlignment: Text.AlignHCenter
            text: entry.iconText
            font.pixelSize: 16
            color: entry.danger ? entry.theme.danger : entry.theme.textSecondary
        }

        Label {
            anchors.left: entryIcon.right
            anchors.leftMargin: 10
            anchors.right: parent.right
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            text: entry.label
            color: entry.danger ? entry.theme.danger : entry.theme.textPrimary
            font.family: entry.theme.fontFamily
            font.pixelSize: 13
            elide: Text.ElideRight
        }

        HoverHandler {
            id: entryHover
            cursorShape: Qt.PointingHandCursor
        }
        TapHandler {
            onTapped: entry.triggered()
        }
    }

    // ==================================================================
    // 1. TITRE ET CHEMIN DE NAVIGATION
    // ==================================================================
    Column {
        id: titleColumn

        anchors.left: parent.left
        anchors.leftMargin: root.sidePadding
        anchors.right: rightCluster.left
        anchors.rightMargin: 20
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3

        Label {
            width: parent.width
            text: root.pageTitle
            color: root.theme.textPrimary
            font.family: root.theme.fontFamily
            font.pixelSize: 22
            font.weight: Font.DemiBold
            elide: Text.ElideRight
        }

        Label {
            width: parent.width
            text: root.pageSubtitle.length > 0
                  ? root.rootLabel + "  \u203A  " + root.pageSubtitle
                  : root.rootLabel
            color: root.theme.textMuted
            font.family: root.theme.fontFamily
            font.pixelSize: 12
            elide: Text.ElideRight
        }
    }

    // ==================================================================
    // 2 à 4. ZONE DROITE : connexion, notifications, profil
    // ==================================================================
    Row {
        id: rightCluster

        anchors.right: parent.right
        anchors.rightMargin: root.sidePadding
        anchors.verticalCenter: parent.verticalCenter
        spacing: 12

        // ---------------- Indicateur de connexion ----------------
        BarButton {
            id: connectionPill

            theme: root.theme
            accessibleName: root.statusText()
            toolTipText: qsTr("Gérer la connexion active")

            height: 40
            width: Math.min(280, statusDot.width + textColumn.implicitWidth + 44)
            radius: 20
            anchors.verticalCenter: parent.verticalCenter

            onClicked: root.connectionClicked()

            Rectangle {
                id: statusDot

                width: 9
                height: 9
                radius: 4.5
                anchors.left: parent.left
                anchors.leftMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                color: root.statusColor()

                // Pulsation discrète pendant la connexion
                SequentialAnimation on opacity {
                    running: root.connectionStatus === "connecting"
                    loops: Animation.Infinite
                    NumberAnimation { to: 0.25; duration: 600 }
                    NumberAnimation { to: 1.0;  duration: 600 }
                }
                // Retour à l'opacité pleine quand l'animation s'arrête
                onOpacityChanged: if (root.connectionStatus !== "connecting" && opacity !== 1.0) opacity = 1.0
            }

            Column {
                id: textColumn

                anchors.left: statusDot.right
                anchors.leftMargin: 10
                anchors.right: parent.right
                anchors.rightMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                spacing: 0

                Label {
                    visible: root.connectionName.length > 0
                    width: parent.width
                    text: root.connectionName
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Label {
                    width: parent.width
                    text: root.statusText()
                    color: root.connectionName.length > 0 ? root.statusColor()
                                                          : root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: root.connectionName.length > 0 ? 11 : 13
                    elide: Text.ElideRight
                }
            }
        }

        // ---------------- Notifications ----------------
        BarButton {
            id: notificationButton

            theme: root.theme
            accessibleName: qsTr("Notifications")
            toolTipText: root.notificationCount > 0
                         ? qsTr("%n notification(s) non lue(s)", "", root.notificationCount)
                         : qsTr("Aucune nouvelle notification")

            width: 40
            height: 40
            radius: 12
            anchors.verticalCenter: parent.verticalCenter

            onClicked: root.notificationsClicked()

            // Cloche (caractère Unicode : l'aspect dépend de la police du système)
            Text {
                anchors.centerIn: parent
                text: "\uD83D\uDD14"
                font.pixelSize: 17
                opacity: notificationButton.hovered ? 1.0 : 0.8
                Behavior on opacity { NumberAnimation { duration: 120 } }
            }

            // Pastille de notifications non lues
            Rectangle {
                visible: root.notificationCount > 0
                height: 18
                width: Math.max(18, badgeLabel.implicitWidth + 8)
                radius: 9
                color: root.theme.danger
                border.width: 2
                border.color: root.theme.topBar
                anchors.top: parent.top
                anchors.right: parent.right
                anchors.topMargin: -6
                anchors.rightMargin: -6

                Label {
                    id: badgeLabel
                    anchors.centerIn: parent
                    text: root.notificationCount > 9 ? "9+" : root.notificationCount
                    color: "white"
                    font.family: root.theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.Bold
                }
            }
        }

        // Séparateur vertical
        Rectangle {
            width: 1
            height: 28
            color: root.theme.border
            anchors.verticalCenter: parent.verticalCenter
        }

        // ---------------- Profil utilisateur ----------------
        BarButton {
            id: profileButton

            theme: root.theme
            accessibleName: qsTr("Menu du profil de %1").arg(root.userName)

            height: 44
            width: avatar.width + (root.showUserDetails ? userColumn.implicitWidth + 12 : 0)
                   + chevron.implicitWidth + 28
            radius: 22
            anchors.verticalCenter: parent.verticalCenter

            onClicked: profileMenu.opened ? profileMenu.close() : profileMenu.open()

            Rectangle {
                id: avatar

                width: 32
                height: 32
                radius: 16
                anchors.left: parent.left
                anchors.leftMargin: 6
                anchors.verticalCenter: parent.verticalCenter

                gradient: Gradient {
                    GradientStop { position: 0.0; color: root.theme.accent }
                    GradientStop { position: 1.0; color: root.theme.accentViolet }
                }

                Label {
                    anchors.centerIn: parent
                    text: root.userInitials
                    color: "white"
                    font.family: root.theme.fontFamily
                    font.pixelSize: 12
                    font.weight: Font.Bold
                }
            }

            Column {
                id: userColumn

                visible: root.showUserDetails
                anchors.left: avatar.right
                anchors.leftMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                spacing: 0

                Label {
                    text: root.userName
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
                Label {
                    visible: root.userRole.length > 0
                    text: root.userRole
                    color: root.theme.textMuted
                    font.family: root.theme.fontFamily
                    font.pixelSize: 11
                }
            }

            Text {
                id: chevron

                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "\u25BE"
                font.pixelSize: 14
                color: root.theme.textSecondary
                rotation: profileMenu.opened ? 180 : 0
                Behavior on rotation { NumberAnimation { duration: 150 } }
            }

            // Menu déroulant. Un Popup personnalisé est utilisé plutôt que Menu :
            // les styles natifs (Windows, macOS) refusent la personnalisation de Menu.
            Popup {
                id: profileMenu

                parent: profileButton
                x: profileButton.width - width
                y: profileButton.height + 8
                width: 232
                padding: 6
                focus: true
                // Un appui sur le bouton lui-même ne ferme pas le menu : le bouton le bascule.
                closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent

                enter: Transition {
                    NumberAnimation { property: "opacity"; from: 0.0; to: 1.0; duration: 120 }
                }
                exit: Transition {
                    NumberAnimation { property: "opacity"; from: 1.0; to: 0.0; duration: 90 }
                }

                background: Rectangle {
                    radius: 12
                    color: root.theme.card
                    border.width: 1
                    border.color: root.theme.border
                }

                contentItem: Column {
                    spacing: 2

                    // Identité de l'utilisateur
                    Item {
                        width: parent.width
                        height: 52

                        Column {
                            anchors.left: parent.left
                            anchors.leftMargin: 12
                            anchors.right: parent.right
                            anchors.rightMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 1

                            Label {
                                width: parent.width
                                text: root.userName
                                color: root.theme.textPrimary
                                font.family: root.theme.fontFamily
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                            }
                            Label {
                                visible: root.userRole.length > 0
                                width: parent.width
                                text: root.userRole
                                color: root.theme.textMuted
                                font.family: root.theme.fontFamily
                                font.pixelSize: 12
                                elide: Text.ElideRight
                            }
                        }
                    }

                    Rectangle {
                        width: parent.width
                        height: 1
                        color: root.theme.border
                    }

                    MenuEntry {
                        width: parent.width
                        theme: root.theme
                        iconText: "\u263A"
                        label: qsTr("Profil")
                        onTriggered: { profileMenu.close(); root.profileRequested() }
                    }
                    MenuEntry {
                        width: parent.width
                        theme: root.theme
                        iconText: "\u2699"
                        label: qsTr("Préférences")
                        onTriggered: { profileMenu.close(); root.preferencesRequested() }
                    }

                    Rectangle {
                        width: parent.width
                        height: 1
                        color: root.theme.border
                    }

                    MenuEntry {
                        width: parent.width
                        theme: root.theme
                        iconText: "\u23FB"
                        label: qsTr("Déconnexion")
                        danger: true
                        onTriggered: { profileMenu.close(); root.logoutRequested() }
                    }
                }
            }
        }
    }

    // Filet de séparation en bas
    Rectangle {
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        height: 1
        color: root.theme.border
    }
}

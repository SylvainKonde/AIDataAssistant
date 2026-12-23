import QtQuick
import QtQuick.Controls

/*
 * AI Data Assistant - Barre latérale de navigation
 * (frontend/components/Sidebar.qml)
 *
 * Structure :
 *   Sidebar
 *   ├── En-tête       : logo abstrait, nom de l'application, version
 *   ├── Menu principal : rubriques générées depuis `menuItems`
 *   └── Pied de page  : Paramètres + À propos
 *
 * Contrat avec le parent :
 *   - le parent définit la page active via `currentPage` ;
 *   - le composant émet `pageSelected(page)` quand l'utilisateur clique ;
 *   - le composant ne modifie jamais `currentPage` lui-même, afin de ne
 *     pas casser la liaison (binding) définie par le parent.
 */
Rectangle {
    id: root

    // ------------------------------------------------------------------
    // API publique
    // ------------------------------------------------------------------

    // Clé de la page active (ex. "dashboard"), définie par le parent.
    property string currentPage: "dashboard"

    // Identité affichée dans l'en-tête.
    property string appName: "AI Data Assistant"
    property string appVersion: "0.1.0"

    // Mode compact : icônes seules (utile pour les fenêtres étroites).
    property bool compact: false

    // Largeurs des deux modes.
    property int expandedWidth: 264
    property int compactWidth: 84

    // Rubriques du menu principal. Le parent peut remplacer cette liste.
    // Chaque entrée : { key, icon (caractère Unicode), label }
    property var menuItems: [
        { key: "dashboard",   icon: "\u25A6", label: qsTr("Tableau de bord") },
        { key: "connections", icon: "\u21C4", label: qsTr("Connexions") },
        { key: "explorer",    icon: "\u26C1", label: qsTr("Explorateur de données") },
        { key: "dictionary",  icon: "\u2637", label: qsTr("Dictionnaire métier") },
        { key: "assistant",   icon: "\u2726", label: qsTr("Assistant IA") },
        { key: "analyses",    icon: "\u25D4", label: qsTr("Analyses") },
        { key: "reports",     icon: "\u2263", label: qsTr("Rapports") },
        { key: "history",     icon: "\u21BA", label: qsTr("Historique") }
    ]

    // Rubrique de paramètres (pied de page).
    property var settingsItem: { "key": "settings", "icon": "\u2699", "label": qsTr("Paramètres") }

    // Émis quand l'utilisateur choisit une rubrique différente de la page active.
    signal pageSelected(string page)

    // Émis quand l'utilisateur clique sur « À propos ».
    signal infoRequested()

    // ------------------------------------------------------------------
    // Apparence
    // ------------------------------------------------------------------
    implicitWidth: compact ? compactWidth : expandedWidth
    Behavior on implicitWidth { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

    width: implicitWidth
    color: theme.surface
    clip: true

    // Palette sombre (alignée sur celle de main.qml).
    readonly property QtObject theme: QtObject {
        readonly property color surface:       "#0F1730"
        readonly property color hover:         "#18213D"
        readonly property color border:        "#222C4C"
        readonly property color card:          "#131B34"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color accentViolet:  "#8B5CF6"
        readonly property color accentSoft:    Qt.alpha("#7280FF", 0.16)
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    readonly property int sidePadding: 14

    // Émet le signal uniquement si la rubrique change.
    function select(key) {
        if (key !== currentPage)
            pageSelected(key)
    }

    // ==================================================================
    // COMPOSANT RÉUTILISABLE : élément de menu
    // ==================================================================
    // Les inline components ne partagent pas la portée du fichier :
    // tout ce dont ils ont besoin leur est passé par propriétés.
    component SidebarItem: Rectangle {
        id: item

        property var theme
        property string iconText: ""
        property string label: ""
        property bool selected: false
        property bool compact: false

        signal clicked()

        implicitHeight: 44
        radius: 10
        color: selected ? theme.accentSoft
             : hoverHandler.hovered ? theme.hover
             : "transparent"
        border.width: 1
        border.color: activeFocus ? theme.accent : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }

        // Accessibilité et navigation clavier
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: label
        Accessible.onPressAction: item.clicked()
        Keys.onReturnPressed: item.clicked()
        Keys.onEnterPressed: item.clicked()
        Keys.onSpacePressed: item.clicked()

        ToolTip.visible: hoverHandler.hovered && item.compact
        ToolTip.text: item.label
        ToolTip.delay: 400

        // Indicateur de sélection (barre verticale à gauche)
        Rectangle {
            visible: item.selected
            width: 3
            height: 22
            radius: 2
            color: item.theme.accent
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
        }

        // Icône : boîte de taille fixe pour garantir l'alignement
        Item {
            id: iconBox
            width: 24
            height: 24
            anchors.verticalCenter: parent.verticalCenter
            x: item.compact ? Math.round((item.width - width) / 2) : 14

            Text {
                anchors.centerIn: parent
                text: item.iconText
                color: item.selected ? item.theme.accent
                     : hoverHandler.hovered ? item.theme.textPrimary
                     : item.theme.textSecondary
                font.pixelSize: 18
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                Behavior on color { ColorAnimation { duration: 120 } }
            }
        }

        // Libellé
        Label {
            visible: !item.compact
            anchors.left: iconBox.right
            anchors.leftMargin: 12
            anchors.right: parent.right
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            text: item.label
            color: item.selected ? item.theme.textPrimary : item.theme.textSecondary
            font.family: item.theme.fontFamily
            font.pixelSize: 14
            font.weight: item.selected ? Font.DemiBold : Font.Normal
            elide: Text.ElideRight
        }

        HoverHandler {
            id: hoverHandler
            cursorShape: Qt.PointingHandCursor
        }
        TapHandler {
            onTapped: item.clicked()
        }
    }

    // ==================================================================
    // A. EN-TÊTE
    // ==================================================================
    Item {
        id: header

        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: root.sidePadding
        anchors.rightMargin: root.sidePadding + 1
        anchors.topMargin: 12
        height: 64

        // Logo abstrait : un éclat (IA) sur un fond dégradé (données)
        Rectangle {
            id: logoMark

            width: 40
            height: 40
            radius: 11
            anchors.verticalCenter: parent.verticalCenter
            x: root.compact ? Math.max(0, Math.round((parent.width - width) / 2)) : 4

            gradient: Gradient {
                GradientStop { position: 0.0; color: root.theme.accent }
                GradientStop { position: 1.0; color: root.theme.accentViolet }
            }

            Text {
                anchors.centerIn: parent
                text: "\u2726"
                color: "white"
                font.pixelSize: 22
            }

            // Petit point « donnée » en haut à droite
            Rectangle {
                width: 7
                height: 7
                radius: 3.5
                color: "white"
                opacity: 0.85
                anchors.top: parent.top
                anchors.right: parent.right
                anchors.topMargin: 6
                anchors.rightMargin: 6
            }
        }

        Column {
            visible: !root.compact
            anchors.left: logoMark.right
            anchors.leftMargin: 12
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: 1

            Label {
                width: parent.width
                text: root.appName
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 16
                font.weight: Font.Bold
                elide: Text.ElideRight
            }
            Label {
                width: parent.width
                text: qsTr("Version %1").arg(root.appVersion)
                color: root.theme.textMuted
                font.family: root.theme.fontFamily
                font.pixelSize: 12
                elide: Text.ElideRight
            }
        }
    }

    // ==================================================================
    // B. MENU PRINCIPAL
    // ==================================================================
    Column {
        id: menuColumn

        anchors.top: header.bottom
        anchors.topMargin: 12
        anchors.bottom: footer.top
        anchors.bottomMargin: 8
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: root.sidePadding
        anchors.rightMargin: root.sidePadding + 1
        spacing: 4
        clip: true

        Repeater {
            model: root.menuItems

            delegate: SidebarItem {
                required property var modelData

                width: menuColumn.width
                theme: root.theme
                iconText: modelData.icon
                label: modelData.label
                compact: root.compact
                selected: root.currentPage === modelData.key
                onClicked: root.select(modelData.key)
            }
        }
    }

    // ==================================================================
    // C. PIED DE PAGE
    // ==================================================================
    Column {
        id: footer

        anchors.bottom: parent.bottom
        anchors.bottomMargin: 16
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: root.sidePadding
        anchors.rightMargin: root.sidePadding + 1
        spacing: 4

        // Séparateur
        Item {
            width: footer.width
            height: 13

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: 1
                color: root.theme.border
            }
        }

        // Paramètres (sélectionnable comme une page)
        SidebarItem {
            width: footer.width
            theme: root.theme
            iconText: root.settingsItem.icon
            label: root.settingsItem.label
            compact: root.compact
            selected: root.currentPage === root.settingsItem.key
            onClicked: root.select(root.settingsItem.key)
        }

        // À propos (action ponctuelle, jamais « sélectionnée »)
        SidebarItem {
            width: footer.width
            theme: root.theme
            iconText: "\u24D8"
            label: qsTr("À propos")
            compact: root.compact
            selected: false
            onClicked: root.infoRequested()
        }
    }

    // Filet de séparation à droite
    Rectangle {
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 1
        color: root.theme.border
    }
}

import QtQuick
import QtQuick.Controls

/*
 * AI Data Assistant - Page « Tableau de bord »
 * (frontend/pages/Dashboard.qml)
 *
 * Structure :
 *   A. En-tête de bienvenue    : titre, sous-titre, deux boutons d'action
 *   B. Cartes statistiques     : 4 cartes (icône, titre, valeur, description)
 *   C. Accès rapides           : 4 raccourcis cliquables
 *   D. Activité récente        : liste alimentée par `recentActivities`
 *   E. État de l'application   : moteur IA, connexions actives, version
 *
 * Contrat avec le parent :
 *   - toutes les données arrivent par propriétés (valeurs de démonstration par défaut) ;
 *   - toutes les actions sortent par signaux ;
 *   - aucune logique métier, aucun accès aux bases de données ni à l'IA.
 */
Rectangle {
    id: root

    // ------------------------------------------------------------------
    // API publique : statistiques (valeurs provisoires)
    // ------------------------------------------------------------------
    property int connectionsCount: 4
    property int databasesCount: 12
    property int queriesCount: 248
    property int reportsCount: 17

    property string connectionsHint: qsTr("Sources de données enregistrées")
    property string databasesHint: qsTr("Bases accessibles via vos connexions")
    property string queriesHint: qsTr("Requêtes exécutées depuis vos analyses")
    property string reportsHint: qsTr("Rapports créés dans l'application")

    // Affiche les pastilles « DÉMO ». À passer à false avec de vraies données.
    property bool demoData: true

    // ------------------------------------------------------------------
    // API publique : activité récente
    // ------------------------------------------------------------------
    // Chaque entrée : { type, title, meta, time, status, tone }
    //   type : "question" | "sql" | "analysis" | "report"
    //   tone : "success" | "warning" | "danger" | autre (neutre)
    property var recentActivities: [
        { type: "question", title: qsTr("Quels clients ont réduit leurs commandes ce trimestre ?"),
          meta: qsTr("Question posée à l'IA · ventes_prod"),
          time: qsTr("Il y a 12 min"), status: qsTr("Réussie"), tone: "success" },
        { type: "sql", title: qsTr("Chiffre d'affaires par région, T3"),
          meta: qsTr("Requête SQL exécutée · ventes_prod"),
          time: qsTr("Il y a 34 min"), status: qsTr("Réussie"), tone: "success" },
        { type: "analysis", title: qsTr("Évolution mensuelle des ventes"),
          meta: qsTr("Analyse réalisée · ventes_prod"),
          time: qsTr("Hier"), status: qsTr("Terminée"), tone: "success" },
        { type: "report", title: qsTr("Rapport trimestriel, direction commerciale"),
          meta: qsTr("Rapport créé · brouillon"),
          time: qsTr("Hier"), status: qsTr("Brouillon"), tone: "warning" }
    ]

    // ------------------------------------------------------------------
    // API publique : état de l'application
    // ------------------------------------------------------------------
    // "ready" | "busy" | "unconfigured" | "error"
    property string aiEngineStatus: "unconfigured"
    // Nom du fournisseur d'IA (optionnel, affiché sous « Moteur IA »).
    property string aiEngineName: ""
    property int activeConnections: 1
    property string appVersion: "0.1.0"

    // ------------------------------------------------------------------
    // API publique : raccourcis
    // ------------------------------------------------------------------
    // Chaque entrée : { destination, icon, title, description, action }
    // `action` est optionnel : "createReport" déclenche aussi createReportRequested().
    property var shortcuts: [
        { destination: "connections", icon: "\u21C4", title: qsTr("Gérer les connexions"),
          description: qsTr("Ajouter, tester et organiser vos sources de données.") },
        { destination: "explorer", icon: "\u26C1", title: qsTr("Explorer les données"),
          description: qsTr("Parcourir les bases, tables et colonnes.") },
        { destination: "assistant", icon: "\u2726", title: qsTr("Interroger l'assistant IA"),
          description: qsTr("Poser une question en français sur vos données.") },
        { destination: "reports", icon: "\u2263", title: qsTr("Créer un rapport"),
          description: qsTr("Rédiger et exporter une analyse exploitable."),
          action: "createReport" }
    ]

    // ------------------------------------------------------------------
    // API publique : signaux
    // ------------------------------------------------------------------
    signal newConnectionRequested()
    signal openAssistantRequested()
    signal createReportRequested()
    // `destination` : "connections", "explorer", "assistant", "reports", "history"...
    signal navigateRequested(string destination)

    // ------------------------------------------------------------------
    // Thème (aligné sur main.qml, Sidebar.qml et TopBar.qml)
    // ------------------------------------------------------------------
    readonly property QtObject theme: QtObject {
        readonly property color background:    "#0B1020"
        readonly property color card:          "#131B34"
        readonly property color cardHover:     "#192345"
        readonly property color hover:         "#18213D"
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
        readonly property int radius: 14
    }

    color: theme.background

    // ------------------------------------------------------------------
    // Mise en page adaptative
    // ------------------------------------------------------------------
    readonly property real pageWidth: scroll.availableWidth
    readonly property int gap: 16
    readonly property int cardColumns: pageWidth >= 960 ? 4 : (pageWidth >= 520 ? 2 : 1)
    readonly property bool splitBottom: pageWidth >= 960

    // ------------------------------------------------------------------
    // Données dérivées
    // ------------------------------------------------------------------
    readonly property var statCards: [
        { iconText: "\u21C4", tint: "#6D8CFF", title: qsTr("Connexions enregistrées"),
          value: connectionsCount, hint: connectionsHint },
        { iconText: "\u26C1", tint: "#9B7BFF", title: qsTr("Bases de données accessibles"),
          value: databasesCount, hint: databasesHint },
        { iconText: "\u276F", tint: "#2DD4A7", title: qsTr("Requêtes exécutées"),
          value: queriesCount, hint: queriesHint },
        { iconText: "\u2263", tint: "#F5B544", title: qsTr("Rapports générés"),
          value: reportsCount, hint: reportsHint }
    ]

    readonly property var statusRows: [
        { label: qsTr("Moteur IA"), detail: aiEngineName,
          value: engineStatusText(), tone: toneColor(engineTone()) },
        { label: qsTr("Connexions actives"),
          detail: qsTr("sur %1 enregistrée(s)").arg(connectionsCount),
          value: String(activeConnections),
          tone: toneColor(activeConnections > 0 ? "success" : "warning") },
        { label: qsTr("Version de l'application"), detail: "",
          value: appVersion, tone: theme.textMuted }
    ]

    // ------------------------------------------------------------------
    // Fonctions utilitaires
    // ------------------------------------------------------------------
    function toneColor(tone) {
        if (tone === "success") return theme.success
        if (tone === "warning") return theme.warning
        if (tone === "danger")  return theme.danger
        return theme.textMuted
    }

    function engineStatusText() {
        switch (aiEngineStatus) {
        case "ready": return qsTr("Prêt")
        case "busy":  return qsTr("Traitement en cours")
        case "error": return qsTr("Erreur")
        default:      return qsTr("Non configuré")
        }
    }

    function engineTone() {
        switch (aiEngineStatus) {
        case "ready": return "success"
        case "error": return "danger"
        default:      return "warning"
        }
    }

    function activityIcon(type) {
        switch (type) {
        case "question": return "\u2726"
        case "sql":      return "\u276F"
        case "analysis": return "\u25D4"
        case "report":   return "\u2263"
        default:         return "\u2022"
        }
    }

    // Largeur d'une cellule dans une grille de `columns` colonnes.
    function cellWidth(totalWidth, columns) {
        return Math.floor((totalWidth - gap * (columns - 1)) / columns)
    }

    function activateShortcut(shortcut) {
        navigateRequested(shortcut.destination)
        if (shortcut.action === "createReport")
            createReportRequested()
    }

    // ==================================================================
    // COMPOSANTS RÉUTILISABLES
    // (les inline components reçoivent le thème par propriété)
    // ==================================================================

    // Label avec la police de la plateforme.
    component AppLabel: Label {
        font.family: Qt.platform.os === "windows" ? "Segoe UI"
                   : Qt.platform.os === "osx"     ? "Helvetica Neue"
                   : "Inter"
    }

    // Petite pastille d'avertissement (« DÉMO »).
    component DemoTag: Rectangle {
        id: tag

        property var theme
        property string label: qsTr("DÉMO")

        implicitWidth: tagLabel.implicitWidth + 14
        implicitHeight: 20
        width: implicitWidth
        height: implicitHeight
        radius: 6
        color: Qt.alpha(theme.warning, 0.14)

        AppLabel {
            id: tagLabel
            anchors.centerIn: parent
            text: tag.label
            color: tag.theme.warning
            font.pixelSize: 11
            font.weight: Font.Bold
        }
    }

    // Titre de section avec pastille optionnelle à droite.
    component SectionHeader: Item {
        id: header

        property var theme
        property string title: ""
        property string badgeText: ""

        implicitHeight: 28
        height: implicitHeight

        AppLabel {
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            text: header.title
            color: header.theme.textPrimary
            font.pixelSize: 18
            font.weight: Font.DemiBold
        }

        DemoTag {
            visible: header.badgeText.length > 0
            theme: header.theme
            label: header.badgeText
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    // Bouton de l'en-tête (posé sur le dégradé).
    component ActionButton: Rectangle {
        id: btn

        property bool primary: false
        property string iconText: ""
        property string label: ""
        readonly property bool hovered: btnHover.hovered

        signal clicked()

        implicitHeight: 44
        height: implicitHeight
        width: btnRow.implicitWidth + 40
        radius: 11

        color: primary ? (hovered ? "#EEF0FF" : "#FFFFFF")
                       : (hovered ? Qt.rgba(1, 1, 1, 0.24) : Qt.rgba(1, 1, 1, 0.14))
        border.width: 2
        border.color: activeFocus ? (primary ? "#B9C0FF" : "#FFFFFF")
                                  : (primary ? "transparent" : Qt.rgba(1, 1, 1, 0.35))
        Behavior on color { ColorAnimation { duration: 120 } }

        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: label
        Accessible.onPressAction: btn.clicked()
        Keys.onReturnPressed: btn.clicked()
        Keys.onEnterPressed: btn.clicked()
        Keys.onSpacePressed: btn.clicked()

        Row {
            id: btnRow
            anchors.centerIn: parent
            spacing: 8

            Text {
                height: 20
                verticalAlignment: Text.AlignVCenter
                text: btn.iconText
                color: btn.primary ? "#3A46C8" : "white"
                font.pixelSize: 16
            }
            AppLabel {
                height: 20
                verticalAlignment: Text.AlignVCenter
                text: btn.label
                color: btn.primary ? "#3A46C8" : "white"
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
        }

        HoverHandler { id: btnHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: btn.clicked() }
    }

    // Carte statistique.
    component StatCard: Rectangle {
        id: card

        property var theme
        property string iconText: ""
        property color tint: "white"
        property string title: ""
        property string value: ""
        property string hint: ""
        property bool demo: false

        height: cardColumn.implicitHeight + 40
        radius: theme.radius
        color: cardHover.hovered ? theme.cardHover : theme.card
        border.width: 1
        border.color: cardHover.hovered ? Qt.alpha(tint, 0.55) : theme.border
        Behavior on color { ColorAnimation { duration: 120 } }
        Behavior on border.color { ColorAnimation { duration: 120 } }

        HoverHandler { id: cardHover }

        Column {
            id: cardColumn

            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 20
            spacing: 4

            Item {
                width: parent.width
                height: 40

                Rectangle {
                    width: 40
                    height: 40
                    radius: 11
                    color: Qt.alpha(card.tint, 0.16)

                    Text {
                        anchors.centerIn: parent
                        text: card.iconText
                        color: card.tint
                        font.pixelSize: 20
                    }
                }

                DemoTag {
                    visible: card.demo
                    theme: card.theme
                    anchors.right: parent.right
                    anchors.top: parent.top
                }
            }

            Item { width: 1; height: 6 }

            AppLabel {
                width: parent.width
                text: card.value
                color: card.theme.textPrimary
                font.pixelSize: 30
                font.weight: Font.Bold
                elide: Text.ElideRight
            }
            AppLabel {
                width: parent.width
                text: card.title
                color: card.theme.textSecondary
                font.pixelSize: 13
                elide: Text.ElideRight
            }
            AppLabel {
                width: parent.width
                text: card.hint
                color: card.theme.textMuted
                font.pixelSize: 12
                elide: Text.ElideRight
            }
        }
    }

    // Carte d'accès rapide.
    component ShortcutCard: Rectangle {
        id: tile

        property var theme
        property string iconText: ""
        property string title: ""
        property string description: ""
        readonly property bool hovered: tileHover.hovered

        signal activated()

        height: 150
        radius: theme.radius
        color: hovered ? theme.cardHover : theme.card
        border.width: 1
        border.color: (hovered || activeFocus) ? theme.accent : theme.border
        Behavior on color { ColorAnimation { duration: 120 } }
        Behavior on border.color { ColorAnimation { duration: 120 } }

        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: title
        Accessible.description: description
        Accessible.onPressAction: tile.activated()
        Keys.onReturnPressed: tile.activated()
        Keys.onEnterPressed: tile.activated()
        Keys.onSpacePressed: tile.activated()

        HoverHandler { id: tileHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: tile.activated() }

        Column {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 20
            spacing: 4

            Rectangle {
                width: 40
                height: 40
                radius: 11
                color: tile.theme.accentSoft

                Text {
                    anchors.centerIn: parent
                    text: tile.iconText
                    color: tile.theme.accent
                    font.pixelSize: 20
                }
            }

            Item { width: 1; height: 8 }

            AppLabel {
                width: parent.width
                text: tile.title
                color: tile.theme.textPrimary
                font.pixelSize: 15
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }
            AppLabel {
                width: parent.width
                text: tile.description
                color: tile.theme.textMuted
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }

        // Flèche discrète
        Text {
            anchors.right: parent.right
            anchors.rightMargin: 18
            anchors.top: parent.top
            anchors.topMargin: 14
            text: "\u203A"
            font.pixelSize: 26
            color: tile.theme.accent
            opacity: tile.hovered ? 1.0 : 0.35
            Behavior on opacity { NumberAnimation { duration: 120 } }
        }
    }

    // Ligne de la liste d'activité.
    component ActivityRow: Item {
        id: row

        property var theme
        property bool first: false
        property string iconText: ""
        property string title: ""
        property string meta: ""
        property string status: ""
        property string time: ""
        property color statusColor: "white"

        implicitHeight: 64
        height: implicitHeight

        Rectangle {
            visible: !row.first
            anchors.top: parent.top
            width: parent.width
            height: 1
            color: row.theme.border
        }

        Rectangle {
            id: rowIcon
            width: 36
            height: 36
            radius: 10
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            color: row.theme.accentSoft

            Text {
                anchors.centerIn: parent
                text: row.iconText
                color: row.theme.accent
                font.pixelSize: 17
            }
        }

        // Statut et horodatage, alignés à droite
        Item {
            id: rightBox
            width: Math.max(statusLabel.implicitWidth, timeLabel.implicitWidth)
            height: parent.height
            anchors.right: parent.right

            AppLabel {
                id: statusLabel
                anchors.right: parent.right
                anchors.bottom: parent.verticalCenter
                anchors.bottomMargin: 1
                text: row.status
                color: row.statusColor
                font.pixelSize: 12
                font.weight: Font.DemiBold
            }
            AppLabel {
                id: timeLabel
                anchors.right: parent.right
                anchors.top: parent.verticalCenter
                anchors.topMargin: 1
                text: row.time
                color: row.theme.textMuted
                font.pixelSize: 11
            }
        }

        Column {
            anchors.left: rowIcon.right
            anchors.leftMargin: 14
            anchors.right: rightBox.left
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2

            AppLabel {
                width: parent.width
                text: row.title
                color: row.theme.textPrimary
                font.pixelSize: 13
                font.weight: Font.Medium
                elide: Text.ElideRight
            }
            AppLabel {
                width: parent.width
                text: row.meta
                color: row.theme.textMuted
                font.pixelSize: 12
                elide: Text.ElideRight
            }
        }
    }

    // Ligne de la section « État de l'application ».
    component StatusRow: Item {
        id: srow

        property var theme
        property bool first: false
        property string label: ""
        property string detail: ""
        property string value: ""
        property color tone: "white"

        implicitHeight: detail.length > 0 ? 62 : 50
        height: implicitHeight

        Rectangle {
            visible: !srow.first
            anchors.top: parent.top
            width: parent.width
            height: 1
            color: srow.theme.border
        }

        Row {
            id: valueRow
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8

            Item {
                width: 8
                height: 20

                Rectangle {
                    anchors.centerIn: parent
                    width: 8
                    height: 8
                    radius: 4
                    color: srow.tone
                }
            }
            AppLabel {
                height: 20
                verticalAlignment: Text.AlignVCenter
                text: srow.value
                color: srow.theme.textPrimary
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }
        }

        Column {
            anchors.left: parent.left
            anchors.right: valueRow.left
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2

            AppLabel {
                width: parent.width
                text: srow.label
                color: srow.theme.textSecondary
                font.pixelSize: 13
                elide: Text.ElideRight
            }
            AppLabel {
                visible: srow.detail.length > 0
                width: parent.width
                text: srow.detail
                color: srow.theme.textMuted
                font.pixelSize: 12
                elide: Text.ElideRight
            }
        }
    }

    // ==================================================================
    // CONTENU DÉFILANT
    // ==================================================================
    ScrollView {
        id: scroll

        anchors.fill: parent
        padding: 32
        clip: true
        contentWidth: availableWidth
        contentHeight: content.implicitHeight

        Column {
            id: content

            width: scroll.availableWidth
            spacing: 28

            // ----------------------------------------------------------
            // A. EN-TÊTE DE BIENVENUE
            // ----------------------------------------------------------
            Rectangle {
                id: banner

                width: parent.width
                height: bannerColumn.implicitHeight + 64
                radius: 18

                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: "#3A46C8" }
                    GradientStop { position: 1.0; color: "#7541D8" }
                }

                // Motif décoratif discret
                Text {
                    id: bannerGlyph
                    visible: root.pageWidth >= 760
                    anchors.right: parent.right
                    anchors.rightMargin: 40
                    anchors.verticalCenter: parent.verticalCenter
                    text: "\u26C1"
                    font.pixelSize: 130
                    color: Qt.rgba(1, 1, 1, 0.16)
                }

                Column {
                    id: bannerColumn

                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.margins: 32
                    width: parent.width - 64 - (bannerGlyph.visible ? 180 : 0)
                    spacing: 10

                    AppLabel {
                        width: parent.width
                        text: qsTr("Bienvenue sur AI Data Assistant")
                        color: "white"
                        font.pixelSize: 28
                        font.weight: Font.Bold
                        wrapMode: Text.WordWrap
                    }

                    AppLabel {
                        width: Math.min(parent.width, 640)
                        text: qsTr("Interrogez vos données en langage naturel et transformez-les en analyses exploitables.")
                        color: "#DCE0FF"
                        font.pixelSize: 15
                        lineHeight: 1.2
                        wrapMode: Text.WordWrap
                    }

                    Item { width: 1; height: 8 }

                    Flow {
                        width: parent.width
                        spacing: 12

                        ActionButton {
                            primary: true
                            iconText: "\u2726"
                            label: qsTr("Poser une question à l'IA")
                            onClicked: root.openAssistantRequested()
                        }
                        ActionButton {
                            primary: false
                            iconText: "+"
                            label: qsTr("Nouvelle connexion")
                            onClicked: root.newConnectionRequested()
                        }
                    }
                }
            }

            // ----------------------------------------------------------
            // B. CARTES STATISTIQUES
            // ----------------------------------------------------------
            Column {
                width: parent.width
                spacing: 14

                SectionHeader {
                    width: parent.width
                    theme: root.theme
                    title: qsTr("Vue d'ensemble")
                    badgeText: root.demoData ? qsTr("Données de démonstration") : ""
                }

                Grid {
                    id: statsGrid

                    width: parent.width
                    columns: root.cardColumns
                    spacing: root.gap

                    Repeater {
                        model: root.statCards

                        delegate: StatCard {
                            required property var modelData

                            width: root.cellWidth(statsGrid.width, root.cardColumns)
                            theme: root.theme
                            iconText: modelData.iconText
                            tint: modelData.tint
                            title: modelData.title
                            value: String(modelData.value)
                            hint: modelData.hint
                            demo: root.demoData
                        }
                    }
                }
            }

            // ----------------------------------------------------------
            // C. ACCÈS RAPIDES
            // ----------------------------------------------------------
            Column {
                width: parent.width
                spacing: 14

                SectionHeader {
                    width: parent.width
                    theme: root.theme
                    title: qsTr("Accès rapides")
                }

                Grid {
                    id: shortcutsGrid

                    width: parent.width
                    columns: root.cardColumns
                    spacing: root.gap

                    Repeater {
                        model: root.shortcuts

                        delegate: ShortcutCard {
                            required property var modelData

                            width: root.cellWidth(shortcutsGrid.width, root.cardColumns)
                            theme: root.theme
                            iconText: modelData.icon
                            title: modelData.title
                            description: modelData.description
                            onActivated: root.activateShortcut(modelData)
                        }
                    }
                }
            }

            // ----------------------------------------------------------
            // D + E. ACTIVITÉ RÉCENTE ET ÉTAT DE L'APPLICATION
            // ----------------------------------------------------------
            Grid {
                id: bottomGrid

                readonly property real activityWidth: root.splitBottom
                    ? Math.floor((width - root.gap) * 0.62)
                    : width
                readonly property real statusWidth: root.splitBottom
                    ? width - root.gap - activityWidth
                    : width

                width: parent.width
                columns: root.splitBottom ? 2 : 1
                spacing: root.gap

                // ---------- D. Activité récente ----------
                Rectangle {
                    width: bottomGrid.activityWidth
                    height: activityColumn.implicitHeight + 44
                    radius: root.theme.radius
                    color: root.theme.card
                    border.width: 1
                    border.color: root.theme.border

                    Column {
                        id: activityColumn

                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 22
                        spacing: 0

                        Item {
                            width: parent.width
                            height: 36

                            AppLabel {
                                anchors.left: parent.left
                                anchors.verticalCenter: parent.verticalCenter
                                text: qsTr("Activité récente")
                                color: root.theme.textPrimary
                                font.pixelSize: 16
                                font.weight: Font.DemiBold
                            }

                            Row {
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 12

                                DemoTag {
                                    visible: root.demoData
                                    theme: root.theme
                                    anchors.verticalCenter: parent.verticalCenter
                                }

                                AppLabel {
                                    id: seeAllLink
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: qsTr("Tout voir")
                                    color: seeAllHover.hovered ? root.theme.textPrimary : root.theme.accent
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                    Behavior on color { ColorAnimation { duration: 120 } }

                                    HoverHandler { id: seeAllHover; cursorShape: Qt.PointingHandCursor }
                                    TapHandler { onTapped: root.navigateRequested("history") }
                                }
                            }
                        }

                        Repeater {
                            model: root.recentActivities

                            delegate: ActivityRow {
                                required property var modelData
                                required property int index

                                width: activityColumn.width
                                theme: root.theme
                                first: index === 0
                                iconText: root.activityIcon(modelData.type)
                                title: modelData.title
                                meta: modelData.meta
                                status: modelData.status
                                time: modelData.time
                                statusColor: root.toneColor(modelData.tone)
                            }
                        }

                        AppLabel {
                            visible: root.recentActivities.length === 0
                            width: parent.width
                            topPadding: 16
                            bottomPadding: 8
                            text: qsTr("Aucune activité pour le moment. Vos questions, requêtes, analyses et rapports apparaîtront ici.")
                            color: root.theme.textMuted
                            font.pixelSize: 13
                            wrapMode: Text.WordWrap
                        }
                    }
                }

                // ---------- E. État de l'application ----------
                Rectangle {
                    width: bottomGrid.statusWidth
                    height: statusColumn.implicitHeight + 44
                    radius: root.theme.radius
                    color: root.theme.card
                    border.width: 1
                    border.color: root.theme.border

                    Column {
                        id: statusColumn

                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 22
                        spacing: 0

                        Item {
                            width: parent.width
                            height: 36

                            AppLabel {
                                anchors.left: parent.left
                                anchors.verticalCenter: parent.verticalCenter
                                text: qsTr("État de l'application")
                                color: root.theme.textPrimary
                                font.pixelSize: 16
                                font.weight: Font.DemiBold
                            }
                        }

                        Repeater {
                            model: root.statusRows

                            delegate: StatusRow {
                                required property var modelData
                                required property int index

                                width: statusColumn.width
                                theme: root.theme
                                first: index === 0
                                label: modelData.label
                                detail: modelData.detail
                                value: modelData.value
                                tone: modelData.tone
                            }
                        }
                    }
                }
            }

            // Marge de fin de page
            Item { width: 1; height: 8 }
        }
    }
}

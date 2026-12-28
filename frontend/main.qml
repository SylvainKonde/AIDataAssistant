import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "pages"

/*
 * AI Data Assistant - Fenêtre principale (frontend/main.qml)
 *
 * Rôle : assemblage et navigation uniquement.
 *   ├── Sidebar   (components/Sidebar.qml)  : navigation latérale
 *   ├── TopBar    (components/TopBar.qml)   : titre, connexion, notifications, profil
 *   └── Loader                              : page active
 *         ├── "dashboard"   -> Dashboard          (pages/Dashboard.qml)
 *         ├── "connections" -> DataSourcesPage    (pages/DataSourcesPage.qml)
 *         ├── "dictionary"  -> DataDictionaryPage (pages/DataDictionaryPage.qml)
 *         └── autres clés   -> page provisoire
 *
 * Aucune logique métier ici.
 */
ApplicationWindow {
    id: root

    // ------------------------------------------------------------------
    // Fenêtre
    // ------------------------------------------------------------------
    width: 1440
    height: 900
    minimumWidth: 1100
    minimumHeight: 700
    visible: true
    title: qsTr("AI Data Assistant")
    color: theme.background

    // ------------------------------------------------------------------
    // Navigation
    // ------------------------------------------------------------------

    // Clé de la page active.
    property string currentPage: "dashboard"

    // Barre latérale réduite (icônes seules) quand la fenêtre est étroite.
    readonly property bool compactSidebar: width < 1240

    // Rubriques du menu principal : source unique, transmise à Sidebar.
    // Les icônes sont identiques à celles par défaut de Sidebar.qml.
    readonly property var mainNavItems: [
        { key: "dashboard",   icon: "\u25A6", label: qsTr("Tableau de bord"),
          section: qsTr("Vue d'ensemble"),
          description: qsTr("Vue d'ensemble de votre activité d'analyse.") },
        { key: "connections", icon: "\u21C4", label: qsTr("Connexions"),
          section: qsTr("Sources de données"),
          description: qsTr("Gérez vos connexions aux systèmes de gestion de bases de données.") },
        { key: "explorer",    icon: "\u26C1", label: qsTr("Explorateur de données"),
          section: qsTr("Sources de données"),
          description: qsTr("Parcourez les bases, tables et colonnes de vos connexions.") },
        { key: "dictionary",  icon: "\u2637", label: qsTr("Dictionnaire métier"),
          section: qsTr("Sources de données"),
          description: qsTr("Décrivez vos données en termes métier pour guider l'IA.") },
        { key: "assistant",   icon: "\u2726", label: qsTr("Assistant IA"),
          section: qsTr("Analyse"),
          description: qsTr("Posez vos questions en français et obtenez des requêtes contrôlées.") },
        { key: "analyses",    icon: "\u25D4", label: qsTr("Analyses"),
          section: qsTr("Analyse"),
          description: qsTr("Tableaux, statistiques et graphiques issus de vos requêtes.") },
        { key: "reports",     icon: "\u2263", label: qsTr("Rapports"),
          section: qsTr("Analyse"),
          description: qsTr("Rédigez et exportez des rapports dans un éditeur riche.") },
        { key: "history",     icon: "\u21BA", label: qsTr("Historique"),
          section: qsTr("Analyse"),
          description: qsTr("Retrouvez vos conversations et analyses passées.") }
    ]

    // Rubrique Paramètres (pied de la barre latérale).
    readonly property var settingsNavItem: ({
        key: "settings", icon: "\u2699", label: qsTr("Paramètres"),
        section: qsTr("Application"),
        description: qsTr("Configurez l'application, les fournisseurs d'IA et les exports.")
    })

    // Toutes les rubriques, pour retrouver les informations d'une page.
    readonly property var navItems: mainNavItems.concat([settingsNavItem])

    // Informations de la page active (titre, section, icône, description).
    readonly property var currentPageInfo: pageInfo(currentPage)

    // Composant de la page active. Pour brancher une nouvelle page :
    // déclarer son Component plus bas et ajouter un `case` ici.
    readonly property Component currentPageComponent: {
        switch (currentPage) {
        case "dashboard":   return dashboardPage
        case "connections": return dataSourcesPage
        case "dictionary":  return dataDictionaryPage
        case "assistant":   return assistantPage
        case "reports":     return reportsPage
        default:            return placeholderPage
        }
    }

    function pageInfo(key) {
        for (let i = 0; i < navItems.length; ++i) {
            if (navItems[i].key === key)
                return navItems[i]
        }
        return navItems[0]
    }

    // Change de page si la clé existe ; sinon, avertit sans rien changer.
    function navigateTo(pageKey) {
        if (pageKey === currentPage)
            return
        for (let i = 0; i < navItems.length; ++i) {
            if (navItems[i].key === pageKey) {
                currentPage = pageKey
                return
            }
        }
        console.warn("Page inconnue :", pageKey)
    }

    // Petit fondu à chaque changement de page.
    onCurrentPageChanged: pageFade.restart()

    // ------------------------------------------------------------------
    // Enregistrement des descriptions
    // La page émet un signal par description. Chaque enregistrement recharge
    // l'objet : on attend donc que tous les signaux soient émis avant d'écrire,
    // sinon la liste des modifications changerait pendant son parcours.
    // ------------------------------------------------------------------
    property var pendingSaves: []

    function queueSave(action) {
        pendingSaves.push(action)
        Qt.callLater(root.flushSaves)
    }

    function flushSaves() {
        const actions = pendingSaves
        pendingSaves = []
        databaseBridge.clearSaveError()
        for (let i = 0; i < actions.length; ++i)
            actions[i]()
    }

    // ------------------------------------------------------------------
    // Préparation de la communication avec Python (journal console)
    // ------------------------------------------------------------------

    // Le mot de passe saisi ne doit jamais apparaître dans les journaux.
    function logSaveRequested(config) {
        const safe = Object.assign({}, config)
        if (safe.password !== undefined && safe.password !== "")
            safe.password = "***"
        console.log("[Sources] saveRequested :", JSON.stringify(safe))
    }

    // ------------------------------------------------------------------
    // Données provisoires (à remplacer par des objets Python)
    // ------------------------------------------------------------------
    property string appVersion: "0.1.0"

    // Utilisateur
    property string userName: qsTr("Utilisateur démo")
    property string userRole: qsTr("Analyste de données")
    property int unreadNotifications: 3

    // Connexion : "connected", "connecting", "disconnected" ou "error"
    property string connectionStatus: "connected"
    property string activeConnectionName: "ventes_prod · PostgreSQL"
    property int activeConnectionCount: 1
    property int totalConnectionCount: 4

    // Statistiques du tableau de bord
    property int databasesCount: 12
    property int queriesCount: 248
    property int reportsCount: 17

    // Moteur IA : "ready", "busy", "unconfigured" ou "error"
    property string aiEngineStatus: assistantBridge.providerState
    property string aiEngineName: assistantBridge.providerName

    // ------------------------------------------------------------------
    // Thème (aligné sur les composants)
    // ------------------------------------------------------------------
    QtObject {
        id: theme

        readonly property color background:    "#0B1020"
        readonly property color card:          "#131B34"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color accentStrong:  "#5B63F0"
        readonly property color accentSoft:    Qt.alpha("#7280FF", 0.16)
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    // ==================================================================
    // ASSEMBLAGE
    // ==================================================================
    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ---------------- Barre latérale ----------------
        Sidebar {
            id: sidebar

            Layout.fillHeight: true
            Layout.preferredWidth: sidebar.implicitWidth

            currentPage: root.currentPage
            compact: root.compactSidebar
            appVersion: root.appVersion
            menuItems: root.mainNavItems
            settingsItem: root.settingsNavItem

            onPageSelected: (page) => root.navigateTo(page)
            onInfoRequested: aboutPopup.open()
        }

        // ---------------- Zone de travail ----------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            TopBar {
                id: topBar

                Layout.fillWidth: true
                Layout.preferredHeight: topBar.implicitHeight

                pageTitle: root.currentPageInfo.label
                pageSubtitle: root.currentPageInfo.section

                userName: root.userName
                userRole: root.userRole

                connectionStatus: root.connectionStatus
                connectionName: root.connectionStatus === "disconnected"
                                ? "" : root.activeConnectionName

                notificationCount: root.unreadNotifications

                onNotificationsClicked: console.log("Notifications : à brancher plus tard")
                onConnectionClicked: root.navigateTo("connections")
                onProfileRequested: console.log("Profil : à brancher plus tard")
                onPreferencesRequested: root.navigateTo("settings")
                onLogoutRequested: console.log("Déconnexion : à brancher plus tard")
            }

            // Page active.
            Loader {
                id: pageLoader

                Layout.fillWidth: true
                Layout.fillHeight: true

                sourceComponent: root.currentPageComponent
            }
        }
    }

    NumberAnimation {
        id: pageFade
        target: pageLoader
        property: "opacity"
        from: 0
        to: 1
        duration: 180
        easing.type: Easing.OutCubic
    }

    // ==================================================================
    // PAGE : TABLEAU DE BORD
    // ==================================================================
    Component {
        id: dashboardPage

        Dashboard {
            connectionsCount: root.totalConnectionCount
            databasesCount: root.databasesCount
            queriesCount: root.queriesCount
            reportsCount: root.reportsCount

            aiEngineStatus: root.aiEngineStatus
            aiEngineName: root.aiEngineName
            activeConnections: root.activeConnectionCount
            appVersion: root.appVersion

            onNewConnectionRequested: root.navigateTo("connections")
            onOpenAssistantRequested: root.navigateTo("assistant")
            onNavigateRequested: (destination) => root.navigateTo(destination)
            // createReportRequested() est émis en plus de navigateRequested("reports") :
            // à brancher quand un assistant de création de rapport existera.
        }
    }

    // ==================================================================
    // PAGE : SOURCES DE DONNÉES
    // ==================================================================
    Component {
        id: dataSourcesPage

        DataSourcesPage {
            demoMode: false

            // Récupération des connexions depuis Python.
            connections: databaseBridge.connections

            // Enregistrement.
            onSaveRequested: (config) => {
                databaseBridge.saveConnection(config)
            }

            // Test réel.
            onTestRequested: (connectionId) => {
                databaseBridge.testConnection(connectionId)
            }

            // Suppression.
            onDeleteRequested: (connectionId) => {
                databaseBridge.deleteConnection(connectionId)
            }

            // Actualisation ODBC.
            onOdbcRefreshRequested: {
                databaseBridge.refreshOdbcSources()
            }
        }
    }

    // ==================================================================
    // PAGE : DICTIONNAIRE DE DONNÉES
    // La sélection appartient au pont Python : la page lit, puis émet.
    // ==================================================================
    Component {
        id: dataDictionaryPage

        DataDictionaryPage {
            id: dictionaryPage

            readonly property var current: databaseBridge.selectedObject

            demoData: false
            connections: databaseBridge.connections
            selectedConnectionId: databaseBridge.dictionaryConnectionId
            loadState: databaseBridge.dictionaryState
            errorMessage: databaseBridge.dictionaryError
            tree: databaseBridge.dictionaryTree
            stats: databaseBridge.dictionaryStats

            selectedObject: current
            selectedSchema: current && current.schema !== undefined ? current.schema : ""
            selectedName: current && current.name !== undefined ? current.name : ""
            selectedKind: current && current.kind !== undefined ? current.kind : ""
            objectLoading: false

            saving: databaseBridge.saving
            saveError: databaseBridge.saveError

            onConnectionSelected: (connectionId) =>
                databaseBridge.selectDictionaryConnection(connectionId)
            onRefreshRequested: databaseBridge.refreshDictionary()
            onSyncRequested: databaseBridge.syncDictionary()
            onObjectSelected: (schema, name, kind) =>
                databaseBridge.selectObject(schema, name, kind)
            onTableDescriptionSaved: (schema, name, text) =>
                root.queueSave(() => databaseBridge.saveTableDescription(schema, name, text))
            onColumnDescriptionSaved: (schema, table, column, text) =>
                root.queueSave(() => databaseBridge.saveColumnDescription(schema, table, column, text))
            onOpenConnectionsRequested: root.navigateTo("connections")
        }
    }

    // ==================================================================
    // PAGE : ASSISTANT IA (l'état de la conversation reste côté Python)
    // ==================================================================
    Component {
        id: assistantPage

        AssistantPage {
            connections: databaseBridge.connections
            selectedConnectionId: assistantBridge.selectedConnectionId
            messages: assistantBridge.messages
            generatedSql: assistantBridge.generatedSql
            queryResult: assistantBridge.queryResult
            processing: assistantBridge.processing
            errorMessage: assistantBridge.errorMessage
            providerState: assistantBridge.providerState
            providerStatusText: assistantBridge.providerStatusText
            hasApiKey: assistantBridge.hasApiKey
            models: assistantBridge.models
            model: assistantBridge.model
            sendResults: assistantBridge.sendResults

            onConnectionSelected: (connectionId) => assistantBridge.selectConnection(connectionId)
            conversations: assistantBridge.conversations
            currentConversationId: assistantBridge.currentConversationId
            restoredNotice: assistantBridge.restoredNotice
            reports: reportBridge
            hasExchange: assistantBridge.hasExchange
            onConversationSelected: (conversationId) => assistantBridge.openConversation(conversationId)
            onConversationDeleteRequested: (conversationId) => assistantBridge.deleteConversation(conversationId)
            onConversationRenameRequested: (conversationId, title) =>
                assistantBridge.renameConversation(conversationId, title)
            onQuestionSubmitted: (question, connectionId) => {
                if (!assistantBridge.submitQuestion(question, connectionId))
                    draft = question
            }
            onNewConversationRequested: assistantBridge.newConversation()
            onOpenConnectionsRequested: root.navigateTo("connections")
            onSaveApiKeyRequested: (key) => assistantBridge.saveApiKey(key)
            onDeleteApiKeyRequested: assistantBridge.deleteApiKey()
            onTestProviderRequested: assistantBridge.testProvider()
            onModelSelected: (model) => assistantBridge.setModel(model)
            onSendResultsToggled: (enabled) => assistantBridge.setSendResults(enabled)
        }
    }

    // ==================================================================
    // PAGE : RAPPORTS
    // ==================================================================
    Component {
        id: reportsPage

        ReportsPage { bridge: reportBridge }
    }

    // ==================================================================
    // PAGE PROVISOIRE (rubriques non encore développées)
    // ==================================================================
    Component {
        id: placeholderPage

        Item {
            ColumnLayout {
                anchors.centerIn: parent
                width: Math.min(parent.width - 64, 460)
                spacing: 14

                Rectangle {
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredWidth: 84
                    Layout.preferredHeight: 84
                    radius: 22
                    color: theme.accentSoft

                    Text {
                        anchors.centerIn: parent
                        text: root.currentPageInfo.icon
                        color: theme.accent
                        font.pixelSize: 38
                    }
                }

                Label {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: root.currentPageInfo.label
                    color: theme.textPrimary
                    font.family: theme.fontFamily
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                }

                Label {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: root.currentPageInfo.description
                    color: theme.textSecondary
                    font.family: theme.fontFamily
                    font.pixelSize: 14
                    wrapMode: Text.WordWrap
                }

                Label {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: qsTr("Cette fonctionnalité est en cours de développement.")
                    color: theme.textMuted
                    font.family: theme.fontFamily
                    font.pixelSize: 13
                    wrapMode: Text.WordWrap
                }

                Rectangle {
                    id: backButton

                    Layout.alignment: Qt.AlignHCenter
                    Layout.topMargin: 10
                    Layout.preferredHeight: 40
                    Layout.preferredWidth: backLabel.implicitWidth + 40
                    radius: 10
                    color: backHover.hovered ? theme.accentStrong : theme.accent
                    border.width: 2
                    border.color: activeFocus ? "white" : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }

                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: backLabel.text
                    Accessible.onPressAction: root.navigateTo("dashboard")
                    Keys.onReturnPressed: root.navigateTo("dashboard")
                    Keys.onSpacePressed: root.navigateTo("dashboard")

                    Label {
                        id: backLabel
                        anchors.centerIn: parent
                        text: qsTr("Retour au tableau de bord")
                        color: "white"
                        font.family: theme.fontFamily
                        font.weight: Font.DemiBold
                    }

                    HoverHandler { id: backHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: root.navigateTo("dashboard") }
                }
            }
        }
    }

    // ==================================================================
    // FENÊTRE « À PROPOS » (bouton du pied de la barre latérale)
    // ==================================================================
    Popup {
        id: aboutPopup

        parent: Overlay.overlay
        anchors.centerIn: Overlay.overlay
        width: 360
        padding: 24
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        background: Rectangle {
            radius: 14
            color: theme.card
            border.width: 1
            border.color: theme.border
        }

        contentItem: ColumnLayout {
            spacing: 8

            Label {
                text: "AI Data Assistant"
                color: theme.textPrimary
                font.family: theme.fontFamily
                font.pixelSize: 18
                font.weight: Font.Bold
            }
            Label {
                text: qsTr("Version %1").arg(root.appVersion)
                color: theme.textSecondary
                font.family: theme.fontFamily
                font.pixelSize: 13
            }
            Label {
                Layout.fillWidth: true
                text: qsTr("Interrogez vos bases de données en langage naturel et transformez les résultats en analyses exploitables. Prototype d'interface : données de démonstration.")
                color: theme.textMuted
                font.family: theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }

            Rectangle {
                Layout.alignment: Qt.AlignRight
                Layout.topMargin: 8
                Layout.preferredWidth: closeLabel.implicitWidth + 32
                Layout.preferredHeight: 36
                radius: 9
                color: closeHover.hovered ? theme.accentStrong : theme.accent
                Behavior on color { ColorAnimation { duration: 120 } }

                Label {
                    id: closeLabel
                    anchors.centerIn: parent
                    text: qsTr("Fermer")
                    color: "white"
                    font.family: theme.fontFamily
                    font.weight: Font.DemiBold
                }

                HoverHandler { id: closeHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: aboutPopup.close() }
            }
        }
    }
}

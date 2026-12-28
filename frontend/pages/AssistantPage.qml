import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "../components"

/*
 * AI Data Assistant - Page « Assistant IA »
 * (frontend/pages/AssistantPage.qml)
 *
 * Affichage uniquement : aucune réponse n'est générée et aucun SQL n'est
 * exécuté ici. Les données arrivent par propriétés, les actions sortent par
 * signaux. La page n'écrit jamais dans les propriétés reçues.
 */
Rectangle {
    id: root

    // ------------------------------------------------------------------
    // API publique : propriétés
    // ------------------------------------------------------------------
    // Connexions : [{ id, name, ... }] (celles de DatabaseBridge).
    property var connections: []
    property string selectedConnectionId: ""

    // Conversation : [{ role: "user" | "assistant" | "error", content }]
    property var messages: []
    property string generatedSql: ""
    // Format de sqlQueryFinished : { success, columns, rows, rowCount,
    // executionTime, truncated, cellsTruncated, error }. null = aucun résultat.
    property var queryResult: null
    property bool processing: false
    property string errorMessage: ""

    // Texte en cours de saisie (le parent peut le restaurer après un échec).
    property alias draft: input.text

    // Insertion dans un rapport (`reports` : ReportBridge).
    property var reports: null
    property bool hasExchange: false

    // Historique : [{ id, title, date, connectionName }]
    property var conversations: []
    property string currentConversationId: ""
    property string restoredNotice: ""

    // Fournisseur IA : "unconfigured", "ready", "busy" ou "error".
    property string providerState: "unconfigured"
    property string providerStatusText: ""
    property bool hasApiKey: false
    property var models: []
    property string model: ""
    property bool sendResults: false

    // ------------------------------------------------------------------
    // API publique : signaux
    // ------------------------------------------------------------------
    signal questionSubmitted(string question, string connectionId)
    signal newConversationRequested()
    signal connectionSelected(string connectionId)
    signal openConnectionsRequested()
    signal conversationSelected(string conversationId)
    signal conversationDeleteRequested(string conversationId)
    signal conversationRenameRequested(string conversationId, string title)
    signal saveApiKeyRequested(string key)
    signal deleteApiKeyRequested()
    signal testProviderRequested()
    signal modelSelected(string model)
    signal sendResultsToggled(bool enabled)

    AiSettingsDialog {
        id: settingsDialog

        hasApiKey: root.hasApiKey
        providerState: root.providerState
        statusText: root.providerStatusText
        models: root.models
        model: root.model
        sendResults: root.sendResults
        onSaveApiKeyRequested: (key) => root.saveApiKeyRequested(key)
        onDeleteApiKeyRequested: root.deleteApiKeyRequested()
        onTestRequested: root.testProviderRequested()
        onModelSelected: (model) => root.modelSelected(model)
        onSendResultsToggled: (enabled) => root.sendResultsToggled(enabled)
    }

    // ------------------------------------------------------------------
    // Thème (aligné sur main.qml)
    // ------------------------------------------------------------------
    readonly property QtObject theme: QtObject {
        readonly property color background:    "#0B1020"
        readonly property color card:          "#131B34"
        readonly property color field:         "#0E1529"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color accentStrong:  "#5B63F0"
        readonly property color warning:       "#F5B544"
        readonly property color danger:        "#F2677A"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
        readonly property string monoFamily:   Qt.platform.os === "windows" ? "Consolas"
                                             : Qt.platform.os === "osx"     ? "Menlo"
                                             : "monospace"
    }

    color: theme.background

    // ------------------------------------------------------------------
    // Données dérivées
    // ------------------------------------------------------------------
    readonly property var connectionOptions: (connections || []).map(function (c) {
        return { key: String(c.id), label: String(c.name) }
    })
    readonly property bool hasConnection: connectionOptions.some(function (o) {
        return o.key === root.selectedConnectionId
    })
    readonly property bool canSend: hasConnection && !processing && input.text.trim() !== ""

    // Côte à côte si la place le permet, sinon deux vues alternées.
    // La barre d'historique reste visible si la place le permet.
    readonly property bool historyDocked: width >= 1000
    property bool historyOpen: false
    readonly property int historyWidth: 248
    readonly property real contentWidth: width - (historyDocked ? historyWidth : 0)
    readonly property bool wide: contentWidth >= 860
    readonly property bool showBody: hasConnection || (messages || []).length > 0

    function startConversation() {
        input.clear()
        showResults = false
        historyOpen = false
        newConversationRequested()
    }
    property bool showResults: false
    property bool showChart: false

    readonly property bool hasResult: queryResult !== null && queryResult !== undefined
                                      && queryResult.success !== undefined
    readonly property var resultColumns: hasResult && queryResult.success
                                         ? (queryResult.columns || []) : []
    readonly property var tableColumns: {
        const out = []
        for (let i = 0; i < resultColumns.length; ++i) {
            const name = String(resultColumns[i])
            out.push({ key: name, title: plain(name), stretch: 1, kind: "text" })
        }
        return out
    }
    readonly property var tableRows: {
        const source = hasResult && queryResult.success ? (queryResult.rows || []) : []
        const out = []
        for (let i = 0; i < source.length; ++i) {
            const row = {}
            for (let j = 0; j < resultColumns.length; ++j) {
                const key = String(resultColumns[j])
                row[key] = plain(source[i][key])
            }
            out.push(row)
        }
        return out
    }

    // DataTable utilise des Label en détection automatique du texte enrichi :
    // une espace invisible après « < » empêche les données d'être lues en HTML.
    function plain(value) {
        if (value === null || value === undefined)
            return value
        const s = typeof value === "object" ? JSON.stringify(value) : String(value)
        return s.replace(/</g, "<\u200B")
    }

    function submit() {
        if (!canSend)
            return
        const question = input.text.trim()
        input.clear()
        questionSubmitted(question, selectedConnectionId)
    }

    function scrollToEnd() {
        Qt.callLater(messageList.positionViewAtEnd)
    }

    // Carte commune aux trois zones de la page.
    ReportInsertDialog {
        id: insertDialog
        bridge: root.reports
    }

    component Panel: Rectangle {
        radius: 14
        color: "#131B34"
        border.width: 1
        border.color: "#222C4C"
    }

    ConversationSidebar {
        z: 5
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: root.historyWidth
        visible: root.historyDocked || root.historyOpen
        conversations: root.conversations
        currentId: root.currentConversationId
        onNewRequested: root.startConversation()
        onSelected: (conversationId) => {
            input.clear()
            root.historyOpen = false
            root.conversationSelected(conversationId)
        }
        onDeleteRequested: (conversationId) => root.conversationDeleteRequested(conversationId)
        onRenameRequested: (conversationId, title) =>
            root.conversationRenameRequested(conversationId, title)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.wide ? 24 : 20
        anchors.leftMargin: (root.historyDocked ? root.historyWidth : 0) + (root.wide ? 24 : 20)
        spacing: 16

        // ---------------- En-tête ----------------
        GridLayout {
            id: header

            Layout.fillWidth: true
            columns: root.contentWidth >= 1040 ? 2 : 1
            columnSpacing: 24
            rowSpacing: 12

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 6

                Label {
                    text: qsTr("Assistant IA")
                    color: root.theme.textPrimary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 26
                    font.weight: Font.Bold
                }
                Label {
                    Layout.fillWidth: true
                    text: qsTr("Interrogez vos bases de données en français.")
                    color: root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 14
                    wrapMode: Text.WordWrap
                }
            }

            RowLayout {
                spacing: 10

                AppButton {
                    visible: !root.historyDocked
                    label: qsTr("Historique")
                    onClicked: root.historyOpen = !root.historyOpen
                }
                Tag {
                    text: root.providerState === "ready" ? qsTr("Gemini prêt")
                        : root.providerState === "busy" ? qsTr("Traitement en cours")
                        : root.providerState === "error" ? qsTr("Erreur Gemini")
                        : qsTr("Gemini non configuré")
                    tint: root.providerState === "ready" ? "#2DD4A7"
                        : root.providerState === "error" ? root.theme.danger
                        : root.theme.warning
                }
                AppButton {
                    label: qsTr("Configurer")
                    onClicked: settingsDialog.open()
                }
                ChoiceField {
                    Layout.preferredWidth: 220
                    options: root.connectionOptions
                    currentKey: root.selectedConnectionId
                    placeholder: qsTr("Choisir une connexion")
                    enabled: !root.processing
                    onPicked: (key) => root.connectionSelected(key)
                }
                AppButton {
                    visible: !root.historyDocked
                    iconText: "+"
                    label: qsTr("Nouvelle conversation")
                    onClicked: root.startConversation()
                }
            }
        }

        // Choix de la vue (fenêtre étroite)
        RowLayout {
            visible: !root.wide && root.showBody
            spacing: 8

            AppButton {
                compact: true
                variant: root.showResults ? "ghost" : "primary"
                label: qsTr("Conversation")
                onClicked: root.showResults = false
            }
            AppButton {
                compact: true
                variant: root.showResults ? "primary" : "ghost"
                label: qsTr("SQL et résultats")
                onClicked: root.showResults = true
            }
        }

        Label {
            Layout.fillWidth: true
            visible: root.restoredNotice !== ""
            text: root.restoredNotice
            textFormat: Text.PlainText
            color: root.theme.warning
            font.family: root.theme.fontFamily
            font.pixelSize: 12
            wrapMode: Text.WordWrap
        }

        // Erreur (visible même sans connexion)
        Rectangle {
            Layout.fillWidth: true
            visible: root.errorMessage !== ""
            implicitHeight: errorLabel.implicitHeight + 20
            radius: 10
            color: Qt.alpha(root.theme.danger, 0.10)
            border.width: 1
            border.color: Qt.alpha(root.theme.danger, 0.35)

            Label {
                id: errorLabel
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.margins: 12
                text: "\u26A0  " + root.errorMessage
                textFormat: Text.PlainText
                color: root.theme.textPrimary
                font.family: root.theme.fontFamily
                font.pixelSize: 13
                wrapMode: Text.WordWrap
                Accessible.role: Accessible.AlertMessage
                Accessible.name: root.errorMessage
            }
        }

        // ---------------- Corps ----------------
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            Panel {
                anchors.fill: parent
                visible: !root.showBody

                StateView {
                    anchors.fill: parent
                    readonly property bool none: root.connectionOptions.length === 0
                    iconText: "\u21C4"
                    title: none ? qsTr("Aucune connexion enregistrée")
                                : qsTr("Sélectionnez une connexion")
                    message: none ? qsTr("Ajoutez une source de données pour poser vos questions.")
                                  : qsTr("Choisissez la base à interroger dans la liste en haut de la page.")
                    actionLabel: none ? qsTr("Ouvrir les connexions") : ""
                    onActionClicked: root.openConnectionsRequested()
                }
            }

            RowLayout {
                anchors.fill: parent
                visible: root.showBody
                spacing: 16

                // ========== Conversation ==========
                Panel {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 100
                    Layout.horizontalStretchFactor: 4
                    visible: root.wide || !root.showResults

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12

                        Item {
                            Layout.fillWidth: true
                            Layout.fillHeight: true

                            ListView {
                                id: messageList

                                anchors.fill: parent
                                clip: true
                                spacing: 10
                                model: root.messages
                                boundsBehavior: Flickable.StopAtBounds
                                onModelChanged: root.scrollToEnd()
                                onHeightChanged: root.scrollToEnd()
                                ScrollBar.vertical: ScrollBar {}

                                delegate: Item {
                                    id: message

                                    required property var modelData
                                    readonly property bool fromUser: modelData.role === "user"
                                    readonly property bool failed: modelData.role === "error"

                                    width: ListView.view.width
                                    height: bubble.height

                                    Rectangle {
                                        id: bubble

                                        x: message.fromUser ? message.width - width : 0
                                        width: messageText.width + 28
                                        height: messageText.implicitHeight + 22
                                        radius: 12
                                        color: message.fromUser ? root.theme.accentStrong
                                             : message.failed ? Qt.alpha(root.theme.danger, 0.12)
                                             : root.theme.field
                                        border.width: message.fromUser ? 0 : 1
                                        border.color: message.failed
                                                      ? Qt.alpha(root.theme.danger, 0.4)
                                                      : root.theme.border

                                        TextEdit {
                                            id: messageText

                                            x: 14
                                            y: 11
                                            width: Math.min(implicitWidth, message.width * 0.88 - 28)
                                            text: String(message.modelData.content || "")
                                            textFormat: TextEdit.PlainText
                                            readOnly: true
                                            selectByMouse: true
                                            wrapMode: TextEdit.Wrap
                                            color: message.fromUser ? "white" : root.theme.textPrimary
                                            selectionColor: root.theme.accent
                                            font.family: root.theme.fontFamily
                                            font.pixelSize: 14
                                        }
                                    }
                                }

                                footer: Item {
                                    width: messageList.width
                                    height: root.processing ? 44 : 0
                                    visible: root.processing

                                    Row {
                                        anchors.verticalCenter: parent.verticalCenter
                                        spacing: 10

                                        BusyIndicator {
                                            width: 22
                                            height: 22
                                            padding: 0
                                            running: root.processing
                                            palette.dark: root.theme.accent
                                        }
                                        Label {
                                            anchors.verticalCenter: parent.verticalCenter
                                            text: qsTr("Traitement en cours…")
                                            color: root.theme.textSecondary
                                            font.family: root.theme.fontFamily
                                            font.pixelSize: 13
                                        }
                                    }
                                    onHeightChanged: root.scrollToEnd()
                                }
                            }

                            StateView {
                                anchors.fill: parent
                                visible: (root.messages || []).length === 0 && !root.processing
                                compact: true
                                iconText: "\u2726"
                                title: qsTr("Posez votre première question")
                                message: qsTr("Décrivez en une phrase les données que vous cherchez.")
                            }
                        }

                        // ---------- Saisie ----------
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 92
                            radius: 10
                            color: root.theme.field
                            border.width: 1
                            border.color: input.activeFocus ? root.theme.accent : root.theme.border

                            ScrollView {
                                anchors.fill: parent
                                anchors.margins: 2

                                TextArea {
                                    id: input

                                    placeholderText: qsTr("Votre question…")
                                    placeholderTextColor: root.theme.textMuted
                                    textFormat: TextEdit.PlainText
                                    wrapMode: TextArea.Wrap
                                    color: root.theme.textPrimary
                                    selectionColor: root.theme.accent
                                    selectedTextColor: "white"
                                    font.family: root.theme.fontFamily
                                    font.pixelSize: 14
                                    background: null
                                    Accessible.name: qsTr("Question en langage naturel")

                                    // Entrée envoie ; Maj + Entrée ajoute une ligne.
                                    Keys.onPressed: (event) => {
                                        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                                                && !(event.modifiers & Qt.ShiftModifier)) {
                                            event.accepted = true
                                            root.submit()
                                        }
                                    }
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true

                            Label {
                                Layout.fillWidth: true
                                text: qsTr("Entrée pour envoyer, Maj + Entrée pour aller à la ligne")
                                color: root.theme.textMuted
                                font.family: root.theme.fontFamily
                                font.pixelSize: 11
                                elide: Text.ElideRight
                            }
                            AppButton {
                                variant: "primary"
                                label: qsTr("Envoyer")
                                busy: root.processing
                                enabled: root.canSend || root.processing
                                onClicked: root.submit()
                            }
                        }
                    }
                }

                // ========== SQL et résultats ==========
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 100
                    Layout.horizontalStretchFactor: 5
                    visible: root.wide || root.showResults
                    spacing: 16

                    Panel {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 180

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 16
                            spacing: 8

                            RowLayout {
                                Layout.fillWidth: true

                                Label {
                                    Layout.fillWidth: true
                                    text: root.restoredNotice !== "" ? qsTr("SQL enregistré (non réexécuté)")
                                                                     : qsTr("SQL généré")
                                    color: root.theme.textPrimary
                                    font.family: root.theme.fontFamily
                                    font.pixelSize: 15
                                    font.weight: Font.DemiBold
                                }
                                AppButton {
                                    compact: true
                                    label: qsTr("Copier")
                                    enabled: root.generatedSql !== ""
                                    onClicked: {
                                        sqlView.selectAll()
                                        sqlView.copy()
                                        sqlView.deselect()
                                    }
                                }
                            }

                            ScrollView {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true

                                TextArea {
                                    id: sqlView

                                    text: root.generatedSql
                                    placeholderText: qsTr("La requête générée s'affichera ici.")
                                    placeholderTextColor: root.theme.textMuted
                                    textFormat: TextEdit.PlainText
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextArea.Wrap
                                    color: root.theme.textPrimary
                                    selectionColor: root.theme.accent
                                    selectedTextColor: "white"
                                    font.family: root.theme.monoFamily
                                    font.pixelSize: 13
                                    background: null
                                }
                            }
                        }
                    }

                    Panel {
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 16
                            spacing: 10

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8

                                Label {
                                    Layout.fillWidth: true
                                    text: qsTr("Résultats")
                                    color: root.theme.textPrimary
                                    font.family: root.theme.fontFamily
                                    font.pixelSize: 15
                                    font.weight: Font.DemiBold
                                }
                                Tag {
                                    visible: root.hasResult && root.queryResult.success
                                    text: visible ? qsTr("%1 ligne(s) en %2 ms")
                                                    .arg(root.queryResult.rowCount)
                                                    .arg(root.queryResult.executionTime) : ""
                                }
                                Tag {
                                    visible: root.hasResult && (root.queryResult.truncated === true
                                             || root.queryResult.cellsTruncated === true)
                                    text: qsTr("Résultat tronqué")
                                    tint: root.theme.warning
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6

                                AppButton {
                                    compact: true
                                    variant: root.showChart ? "ghost" : "primary"
                                    label: qsTr("Tableau")
                                    onClicked: root.showChart = false
                                }
                                AppButton {
                                    compact: true
                                    variant: root.showChart ? "primary" : "ghost"
                                    label: qsTr("Graphique")
                                    onClicked: root.showChart = true
                                }
                                Item { Layout.fillWidth: true }
                                AppButton {
                                    compact: true
                                    label: qsTr("Ajouter au rapport")
                                    enabled: root.reports !== null && root.hasExchange
                                             && !root.processing
                                    onClicked: insertDialog.openFor(
                                        root.queryResult, resultChart.chartType,
                                        resultChart.xColumn, resultChart.yColumn, root.showChart)
                                }
                            }

                            Item {
                                id: resultArea

                                Layout.fillWidth: true
                                Layout.fillHeight: true

                                // Défilement horizontal quand les colonnes sont nombreuses.
                                Flickable {
                                    anchors.fill: parent
                                    visible: !root.showChart && !root.processing
                                             && root.tableColumns.length > 0
                                    clip: true
                                    contentWidth: table.width
                                    contentHeight: height
                                    flickableDirection: Flickable.HorizontalFlick
                                    boundsBehavior: Flickable.StopAtBounds
                                    ScrollBar.horizontal: ScrollBar {}

                                    DataTable {
                                        id: table

                                        width: Math.max(resultArea.width,
                                                        root.tableColumns.length * 150)
                                        height: resultArea.height
                                        columns: root.tableColumns
                                        rows: root.tableRows
                                        emptyText: qsTr("La requête n'a retourné aucune ligne.")
                                    }
                                }

                                ResultChart {
                                    id: resultChart
                                    anchors.fill: parent
                                    visible: root.showChart && !root.processing
                                             && root.tableColumns.length > 0
                                    queryResult: root.queryResult
                                }

                                StateView {
                                    anchors.fill: parent
                                    visible: root.processing || root.tableColumns.length === 0
                                    compact: true
                                    readonly property bool failed: !root.processing && root.hasResult
                                                                   && !root.queryResult.success
                                    busy: root.processing
                                    tone: failed ? "error" : "neutral"
                                    iconText: failed ? "\u26A0" : "\u25A6"
                                    title: root.processing ? qsTr("Traitement en cours…")
                                         : failed ? qsTr("La requête a échoué")
                                         : qsTr("Aucun résultat à afficher")
                                    message: root.processing || failed ? ""
                                             : qsTr("Les données obtenues apparaîtront dans ce tableau.")
                                    detail: failed ? root.plain(root.queryResult.error || "") : ""
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

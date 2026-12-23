import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import QtQuick.Dialogs

/*
 * AI Data Assistant - Page « Sources de données »
 * (frontend/pages/Connections.qml)
 *
 * Structure :
 *   1. API publique         : propriétés, signaux, fonctions appelables depuis Python
 *   2. Registres            : types de SGBD et formats de fichiers (extensibles)
 *   3. Logique d'affichage  : petites fonctions utilitaires
 *   4. Composants internes  : bouton, champs, cartes... (inline components)
 *   5. Page                 : en-tête + liste de cartes
 *   6. Fenêtre de création / modification (modale)
 *   7. Confirmation de suppression
 *
 * Règles de sécurité :
 *   - la liste `connections` ne contient JAMAIS de mot de passe (seulement
 *     l'indicateur `hasPassword`) ;
 *   - le mot de passe n'existe que dans le champ de saisie : il est transmis
 *     une seule fois dans `saveRequested`, puis le champ est vidé ;
 *   - c'est à la couche Python de stocker ce secret dans un coffre sécurisé
 *     (par exemple le trousseau du système), jamais dans un fichier en clair.
 *
 * Les connexions réelles sont gérées par le backend Python.
 * QML assure uniquement l'affichage et la transmission des actions.
 */
Rectangle {
    id: root

    // ==================================================================
    // 1. API PUBLIQUE
    // ==================================================================

    // Les connexions sont fournies exclusivement par le backend Python.
    property bool demoMode: false
    property var connections: []

    // Sources et pilotes ODBC fournis ultérieurement par Python.
    property var odbcDataSources: []
    property var odbcDrivers: []


    // Registre des SGBD natifs. Pour en ajouter un : une ligne ici.
    //   key, label, defaultPort, fileBased (true = pas d'hôte, un fichier),
    //   extensions (si fileBased), available (false = prévu mais pas encore pris en charge).
    property var nativeProviders: [
        { key: "postgresql", label: "PostgreSQL", defaultPort: 5432 },
        { key: "mysql",      label: "MySQL",      defaultPort: 3306 },
        { key: "sqlite",     label: "SQLite",     fileBased: true,
          extensions: ["db", "sqlite", "sqlite3"] },
        { key: "sqlserver",  label: "SQL Server", defaultPort: 1433 },
        { key: "oracle",     label: "Oracle",     defaultPort: 1521, available: false }
    ]

    // Registre des formats de fichiers locaux. Pour en ajouter un : une ligne ici.
    property var fileFormats: [
        { key: "sqlite",  label: "SQLite",  extensions: ["db", "sqlite", "sqlite3"] },
        { key: "excel",   label: "Excel",   extensions: ["xlsx", "xls"] },
        { key: "csv",     label: "CSV",     extensions: ["csv"] },
        { key: "json",    label: "JSON",    extensions: ["json"] },
        { key: "parquet", label: "Parquet", extensions: ["parquet"] }
    ]


    // --- Signaux vers Python -------------------------------------------

    // Création ou modification. `config` contient le mot de passe saisi
    // (chaîne vide = inchangé en modification). Il doit être stocké de façon sécurisée.
    signal saveRequested(var config)
    // Test d'une source enregistrée. Python répond avec setConnectionStatus().
    signal testRequested(string connectionId)
    // Suppression confirmée par l'utilisateur.
    signal deleteRequested(string connectionId)
    // Demande de relecture de la liste des DSN ODBC.
    signal odbcRefreshRequested()

    // --- Fonctions appelables depuis l'extérieur -------------------------


    // Ouvre la fenêtre de création.
    function openNewSource() {
        editor.prepareNew()
        editor.open()
    }

    // Ouvre la fenêtre de modification d'une source existante.
    function openEditSource(connectionId) {
        const c = findById(connectionId)
        if (!c)
            return
        editor.prepareEdit(c)
        editor.open()
    }

    // ==================================================================
    // 2. APPARENCE DE LA PAGE
    // ==================================================================
    readonly property QtObject theme: AppTheme {}
    color: theme.background

    // ==================================================================
    // 3. LOGIQUE D'AFFICHAGE (fonctions utilitaires)
    // ==================================================================
    function findById(id) {
        for (let i = 0; i < connections.length; ++i) {
            if (connections[i].id === id)
                return connections[i]
        }
        return undefined
    }

    function providerByKey(key) {
        for (let i = 0; i < nativeProviders.length; ++i) {
            if (nativeProviders[i].key === key)
                return nativeProviders[i]
        }
        return undefined
    }

    function formatByKey(key) {
        for (let i = 0; i < fileFormats.length; ++i) {
            if (fileFormats[i].key === key)
                return fileFormats[i]
        }
        return undefined
    }

    function dsnByName(name) {
        const wanted = String(name).trim().toLowerCase()
        if (wanted === "")
            return undefined
        for (let i = 0; i < odbcDataSources.length; ++i) {
            if (odbcDataSources[i].name.toLowerCase() === wanted)
                return odbcDataSources[i]
        }
        return undefined
    }

    // Libellé du type (« PostgreSQL », « Excel », « ODBC »...).
    function typeLabel(c) {
        if (c.mode === "native") {
            const p = providerByKey(c.type)
            return p ? p.label : c.type
        }
        if (c.mode === "file") {
            const f = formatByKey(c.type)
            return f ? f.label : c.type
        }
        return "ODBC"
    }

    function modeLabel(mode) {
        if (mode === "native") return qsTr("Native")
        if (mode === "odbc")   return "ODBC"
        return qsTr("Fichier local")
    }

    function modeIcon(mode) {
        if (mode === "native") return "\u26C1"
        if (mode === "odbc")   return "\u21C4"
        return "\u25A4"
    }

    function modeTint(mode) {
        if (mode === "native") return "#6D8CFF"
        if (mode === "odbc")   return "#9B7BFF"
        return "#2DD4A7"
    }

    function statusInfo(status) {
        switch (status) {
        case "connected": return { text: qsTr("Connectée"),      color: theme.success }
        case "testing":   return { text: qsTr("Test en cours…"), color: theme.warning }
        case "error":     return { text: qsTr("Erreur"),         color: theme.danger }
        default:          return { text: qsTr("Non testée"),     color: theme.textMuted }
        }
    }

    // Emplacement affiché sur la carte, déduit de la configuration.
    function locationOf(c) {
        if (c.mode === "native") {
            const p = providerByKey(c.type)
            if (p && p.fileBased)
                return c.filePath || ""
            return (c.host || "") + ":" + (c.port || "") + " / " + (c.database || "")
        }
        if (c.mode === "odbc") {
            if (c.odbcSource === "string")
                return c.connectionString || ""
            return qsTr("DSN : %1").arg(c.dsn || "")
        }
        return c.filePath || ""
    }

    // Vrai si le chemin se termine par l'une des extensions données.
    function hasExtension(path, extensions) {
        const p = String(path).trim()
        const i = p.lastIndexOf(".")
        if (i < 0)
            return false
        return extensions.indexOf(p.substring(i + 1).toLowerCase()) >= 0
    }

    // Convertit une URL « file:///... » en chemin local lisible.
    function urlToPath(url) {
        let s = decodeURIComponent(url.toString())
        if (s.startsWith("file:///")) {
            s = s.substring(8)
            if (Qt.platform.os !== "windows")
                s = "/" + s
        } else if (s.startsWith("file://")) {
            s = s.substring(7)
        }
        return s
    }

    // Texte d'un filtre de la boîte de dialogue : « CSV (*.csv) ».
    function fileFilter(label, extensions) {
        return label + " (" + extensions.map(function (e) { return "*." + e }).join(" ") + ")"
    }

    function nextId() {
        return "conn-" + Date.now()
    }

    // ---- Actions de la liste -------------------------------------------

    property string pendingDeleteId: ""

    // Demande de test au backend Python.
    function requestTest(connectionId) {
        testRequested(connectionId)
    }

    // Ouvre la confirmation de suppression.
    function requestDelete(connectionId) {
        pendingDeleteId = connectionId
        confirmPopup.open()
    }

    // Confirme et transmet la suppression au backend.
    function confirmDelete() {
        const id = pendingDeleteId
        pendingDeleteId = ""

        if (id !== "")
            deleteRequested(id)
    }

    // Boîte de dialogue de sélection de fichier (partagée par les formulaires).
    FileDialog {
        id: fileDialog

        property string target: "file"   // "native" (SQLite) ou "file" (fichier local)

        fileMode: FileDialog.OpenFile
        title: qsTr("Sélectionner un fichier")
        onAccepted: editor.applyPickedFile(fileDialog.target, root.urlToPath(fileDialog.selectedFile))
    }

    // ==================================================================
    // 4. COMPOSANTS INTERNES
    // Chaque composant possède sa propre copie du thème : il n'a donc
    // pas besoin de recevoir `theme` en paramètre.
    // ==================================================================

    // Palette sombre (identique à main.qml, Sidebar, TopBar et Dashboard).
    component AppTheme: QtObject {
        readonly property color background:    "#0B1020"
        readonly property color card:          "#131B34"
        readonly property color cardHover:     "#192345"
        readonly property color hover:         "#18213D"
        readonly property color field:         "#0E1529"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color accentStrong:  "#5B63F0"
        readonly property color accentSoft:    Qt.alpha("#7280FF", 0.16)
        readonly property color success:       "#2DD4A7"
        readonly property color warning:       "#F5B544"
        readonly property color danger:        "#F2677A"
        readonly property int radius: 14
        readonly property string fontFamily: Qt.platform.os === "windows" ? "Segoe UI"
                                           : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                           : "Inter"
    }

    // Texte avec la police de la plateforme.
    component AppLabel: Label {
        font.family: Qt.platform.os === "windows" ? "Segoe UI"
                   : Qt.platform.os === "osx"     ? "Helvetica Neue"
                   : "Inter"
    }

    // Petite étiquette colorée (type de source, pastille « DÉMO »...).
    component Tag: Rectangle {
        id: tag

        property string text: ""
        property color tint: "#6F7B9E"

        implicitWidth: tagLabel.implicitWidth + 16
        implicitHeight: 22
        radius: 6
        color: Qt.alpha(tint, 0.14)

        AppLabel {
            id: tagLabel
            anchors.centerIn: parent
            text: tag.text
            color: tag.tint
            font.pixelSize: 11
            font.weight: Font.DemiBold
        }
    }

    // Bouton générique. variant : "primary", "secondary", "danger" ou "ghost".
    component AppButton: Rectangle {
        id: btn

        property QtObject theme: AppTheme {}
        property string label: ""
        property string iconText: ""
        property string variant: "secondary"
        property bool compact: false
        readonly property bool hovered: btnHover.hovered && enabled

        signal clicked()

        readonly property color fg: variant === "primary" ? "white"
                                  : variant === "danger"  ? theme.danger
                                  : theme.textPrimary

        implicitHeight: compact ? 34 : 42
        implicitWidth: btnRow.implicitWidth + (compact ? 24 : 36)
        radius: compact ? 9 : 11
        opacity: enabled ? 1.0 : 0.45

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

        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: label.length > 0 ? label : iconText
        Accessible.onPressAction: btn.clicked()
        Keys.onReturnPressed: btn.clicked()
        Keys.onEnterPressed: btn.clicked()
        Keys.onSpacePressed: btn.clicked()

        Row {
            id: btnRow
            anchors.centerIn: parent
            spacing: 8

            Text {
                visible: btn.iconText.length > 0
                anchors.verticalCenter: parent.verticalCenter
                text: btn.iconText
                color: btn.fg
                font.pixelSize: btn.compact ? 14 : 16
            }
            AppLabel {
                visible: btn.label.length > 0
                anchors.verticalCenter: parent.verticalCenter
                text: btn.label
                color: btn.fg
                font.pixelSize: btn.compact ? 13 : 14
                font.weight: Font.DemiBold
            }
        }

        HoverHandler { id: btnHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { enabled: btn.enabled; onTapped: btn.clicked() }
    }

    // Champ de saisie avec libellé et aide.
    component FormField: ColumnLayout {
        id: field

        property QtObject theme: AppTheme {}
        property string label: ""
        property string hint: ""
        property string placeholder: ""
        property bool secret: false       // mot de passe : saisie masquée
        property bool optional: false
        property alias text: input.text
        property alias validator: input.validator
        readonly property bool acceptable: input.acceptableInput

        spacing: 6

        RowLayout {
            spacing: 6
            AppLabel {
                text: field.label
                color: field.theme.textSecondary
                font.pixelSize: 13
                font.weight: Font.Medium
            }
            AppLabel {
                visible: field.optional
                text: qsTr("(facultatif)")
                color: field.theme.textMuted
                font.pixelSize: 12
            }
        }

        TextField {
            id: input

            Layout.fillWidth: true
            implicitHeight: 40
            leftPadding: 12
            rightPadding: 12
            color: field.theme.textPrimary
            placeholderText: field.placeholder
            placeholderTextColor: field.theme.textMuted
            selectionColor: field.theme.accent
            selectedTextColor: "white"
            font.family: field.theme.fontFamily
            font.pixelSize: 14
            echoMode: field.secret ? TextInput.Password : TextInput.Normal
            // Évite l'enregistrement du mot de passe par les claviers prédictifs.
            inputMethodHints: field.secret ? (Qt.ImhSensitiveData | Qt.ImhNoPredictiveText)
                                           : Qt.ImhNone

            background: Rectangle {
                radius: 10
                color: field.theme.field
                border.width: 1
                border.color: input.activeFocus ? field.theme.accent : field.theme.border
            }
        }

        AppLabel {
            visible: field.hint.length > 0
            Layout.fillWidth: true
            text: field.hint
            color: field.theme.textMuted
            font.pixelSize: 12
            wrapMode: Text.WordWrap
        }
    }

    // Liste déroulante avec libellé. `options` : [{ key, label }].
    component ChoiceField: ColumnLayout {
        id: choice

        property QtObject theme: AppTheme {}
        property string label: ""
        property var options: []
        property string currentKey: ""

        // Émis quand l'utilisateur choisit une option. Le parent met à jour `currentKey`.
        signal picked(string key)

        spacing: 6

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
        onOptionsChanged: Qt.callLater(choice.syncIndex)
        Component.onCompleted: syncIndex()

        AppLabel {
            text: choice.label
            color: choice.theme.textSecondary
            font.pixelSize: 13
            font.weight: Font.Medium
        }

        ComboBox {
            id: combo

            Layout.fillWidth: true
            implicitHeight: 40
            model: choice.options
            textRole: "label"
            font.family: choice.theme.fontFamily
            font.pixelSize: 14
            onActivated: (index) => choice.picked(choice.options[index].key)

            background: Rectangle {
                radius: 10
                color: choice.theme.field
                border.width: 1
                border.color: (combo.activeFocus || combo.popup.visible)
                              ? choice.theme.accent : choice.theme.border
            }

            contentItem: Text {
                leftPadding: 12
                rightPadding: 34
                text: combo.displayText
                color: choice.theme.textPrimary
                font: combo.font
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }

            indicator: Text {
                x: combo.width - width - 12
                y: (combo.height - height) / 2
                text: "\u25BE"
                color: choice.theme.textSecondary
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
                    color: choice.theme.textPrimary
                    font.family: choice.theme.fontFamily
                    font.pixelSize: 14
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }
                background: Rectangle {
                    radius: 8
                    color: option.highlighted ? choice.theme.hover : "transparent"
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
                    color: choice.theme.card
                    border.width: 1
                    border.color: choice.theme.border
                }
            }
        }
    }

    // Sélecteur segmenté (2 à 4 choix côte à côte). `options` : [{ key, label }].
    component Segmented: Rectangle {
        id: seg

        property QtObject theme: AppTheme {}
        property var options: []
        property string currentKey: ""

        signal picked(string key)

        implicitHeight: 42
        radius: 11
        color: theme.field
        border.width: 1
        border.color: theme.border

        Row {
            anchors.fill: parent
            anchors.margins: 3
            spacing: 3

            Repeater {
                model: seg.options

                delegate: Rectangle {
                    id: segment

                    required property var modelData
                    readonly property bool selected: seg.currentKey === modelData.key

                    width: (seg.width - 6 - 3 * (seg.options.length - 1)) / seg.options.length
                    height: seg.height - 6
                    radius: 9
                    color: selected ? seg.theme.accentSoft
                         : segHover.hovered ? seg.theme.hover : "transparent"
                    border.width: 1
                    border.color: selected ? Qt.alpha(seg.theme.accent, 0.5) : "transparent"
                    Behavior on color { ColorAnimation { duration: 120 } }

                    AppLabel {
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 8
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        text: segment.modelData.label
                        color: segment.selected ? seg.theme.textPrimary : seg.theme.textSecondary
                        font.pixelSize: 13
                        font.weight: segment.selected ? Font.DemiBold : Font.Normal
                        elide: Text.ElideRight
                    }

                    HoverHandler { id: segHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: seg.picked(segment.modelData.key) }
                }
            }
        }
    }

    // Grande carte de choix du mode (Native, ODBC, Fichier local).
    component ModeCard: Rectangle {
        id: mode

        property QtObject theme: AppTheme {}
        property string iconText: ""
        property string title: ""
        property string description: ""
        property color tint: "#7280FF"
        property bool selected: false

        signal clicked()

        implicitHeight: modeColumn.implicitHeight + 28
        radius: 12
        opacity: enabled ? 1.0 : 0.5
        color: selected ? Qt.alpha(tint, 0.12) : (modeHover.hovered ? theme.hover : theme.field)
        border.width: selected ? 2 : 1
        border.color: selected ? tint : theme.border
        Behavior on color { ColorAnimation { duration: 120 } }

        activeFocusOnTab: true
        Accessible.role: Accessible.RadioButton
        Accessible.name: title
        Accessible.checked: selected
        Accessible.onPressAction: mode.clicked()
        Keys.onReturnPressed: mode.clicked()
        Keys.onSpacePressed: mode.clicked()

        Column {
            id: modeColumn

            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 14
            spacing: 4

            Row {
                spacing: 10

                Rectangle {
                    width: 30
                    height: 30
                    radius: 8
                    color: Qt.alpha(mode.tint, 0.18)

                    Text {
                        anchors.centerIn: parent
                        text: mode.iconText
                        color: mode.tint
                        font.pixelSize: 16
                    }
                }
                AppLabel {
                    anchors.verticalCenter: parent.verticalCenter
                    text: mode.title
                    color: mode.theme.textPrimary
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }
            }

            AppLabel {
                width: parent.width
                text: mode.description
                color: mode.theme.textMuted
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }
        }

        HoverHandler { id: modeHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { enabled: mode.enabled; onTapped: mode.clicked() }
    }

    // Encadré d'information. tone : "info", "warning" ou "danger".
    component NoticeBox: Rectangle {
        id: notice

        property QtObject theme: AppTheme {}
        property string tone: "info"
        property string text: ""
        readonly property color toneColor: tone === "danger"  ? theme.danger
                                         : tone === "warning" ? theme.warning
                                         : theme.accent

        implicitHeight: noticeLabel.implicitHeight + 24
        radius: 10
        color: Qt.alpha(toneColor, 0.10)
        border.width: 1
        border.color: Qt.alpha(toneColor, 0.35)

        Text {
            id: noticeIcon
            anchors.left: parent.left
            anchors.leftMargin: 12
            anchors.top: parent.top
            anchors.topMargin: 11
            text: notice.tone === "info" ? "\u24D8" : "\u26A0"
            color: notice.toneColor
            font.pixelSize: 16
        }

        AppLabel {
            id: noticeLabel
            anchors.left: noticeIcon.right
            anchors.leftMargin: 10
            anchors.right: parent.right
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            text: notice.text
            color: notice.theme.textSecondary
            font.pixelSize: 12
            wrapMode: Text.WordWrap
        }
    }

    // Carte d'une source enregistrée.
    component SourceCard: Rectangle {
        id: card

        property QtObject theme: AppTheme {}
        property string iconText: ""
        property color tint: "#7280FF"
        property string title: ""
        property string typeText: ""
        property string modeText: ""
        property string location: ""
        property string statusText: ""
        property color statusColor: "#6F7B9E"
        property string statusMessage: ""
        property bool testing: false

        signal testClicked()
        signal editClicked()
        signal deleteClicked()

        // Large : tout sur une ligne. Étroit : les boutons passent dessous.
        readonly property bool wide: width >= 820

        implicitHeight: cardGrid.implicitHeight + 36
        radius: theme.radius
        color: cardHover.hovered ? theme.cardHover : theme.card
        border.width: 1
        border.color: cardHover.hovered ? Qt.alpha(tint, 0.5) : theme.border
        Behavior on color { ColorAnimation { duration: 120 } }
        Behavior on border.color { ColorAnimation { duration: 120 } }

        HoverHandler { id: cardHover }

        GridLayout {
            id: cardGrid

            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 18
            columns: card.wide ? 4 : 3
            columnSpacing: 16
            rowSpacing: 14

            // Icône
            Rectangle {
                Layout.preferredWidth: 44
                Layout.preferredHeight: 44
                Layout.alignment: Qt.AlignVCenter
                radius: 12
                color: Qt.alpha(card.tint, 0.16)

                Text {
                    anchors.centerIn: parent
                    text: card.iconText
                    color: card.tint
                    font.pixelSize: 22
                }
            }

            // Nom, type, emplacement
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 6

                AppLabel {
                    Layout.fillWidth: true
                    text: card.title
                    color: card.theme.textPrimary
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Tag { text: card.typeText; tint: card.tint }
                    Tag { text: card.modeText; tint: card.theme.textMuted }
                    AppLabel {
                        id: locationLabel
                        Layout.fillWidth: true
                        text: card.location
                        color: card.theme.textMuted
                        font.pixelSize: 12
                        elide: Text.ElideMiddle

                        // Chemin complet au survol quand il est tronqué
                        HoverHandler { id: locationHover }
                        ToolTip.visible: locationHover.hovered && locationLabel.truncated
                        ToolTip.text: card.location
                        ToolTip.delay: 500
                    }
                }

                AppLabel {
                    visible: card.statusMessage.length > 0
                    Layout.fillWidth: true
                    text: card.statusMessage
                    color: card.statusColor
                    font.pixelSize: 12
                    elide: Text.ElideRight
                }
            }

            // Statut
            Rectangle {
                Layout.alignment: Qt.AlignVCenter
                implicitWidth: statusRow.implicitWidth + 24
                implicitHeight: 28
                radius: 14
                color: Qt.alpha(card.statusColor, 0.12)

                Row {
                    id: statusRow
                    anchors.centerIn: parent
                    spacing: 8

                    Rectangle {
                        id: statusDot
                        anchors.verticalCenter: parent.verticalCenter
                        width: 8
                        height: 8
                        radius: 4
                        color: card.statusColor

                        SequentialAnimation on opacity {
                            running: card.testing
                            loops: Animation.Infinite
                            NumberAnimation { to: 0.25; duration: 600 }
                            NumberAnimation { to: 1.0;  duration: 600 }
                        }
                        // Retour à l'opacité pleine quand le test se termine
                        onColorChanged: if (!card.testing) opacity = 1.0
                    }
                    AppLabel {
                        anchors.verticalCenter: parent.verticalCenter
                        text: card.statusText
                        color: card.statusColor
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                    }
                }
            }

            // Actions
            RowLayout {
                Layout.columnSpan: card.wide ? 1 : 3
                Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                spacing: 8

                AppButton {
                    compact: true
                    iconText: "\u25B6"
                    label: card.testing ? qsTr("Test…") : qsTr("Tester")
                    enabled: !card.testing
                    onClicked: card.testClicked()
                }
                AppButton {
                    compact: true
                    iconText: "\u270E"
                    label: qsTr("Modifier")
                    onClicked: card.editClicked()
                }
                AppButton {
                    compact: true
                    variant: "danger"
                    iconText: "\u2715"
                    label: qsTr("Supprimer")
                    onClicked: card.deleteClicked()
                }
            }
        }
    }

    // ==================================================================
    // 5. PAGE : EN-TÊTE + LISTE DES SOURCES
    // ==================================================================
    ScrollView {
        id: scroll

        anchors.fill: parent
        padding: 32
        clip: true
        contentWidth: availableWidth
        contentHeight: pageColumn.implicitHeight

        ColumnLayout {
            id: pageColumn

            width: scroll.availableWidth
            spacing: 24

            // ---------- En-tête ----------
            RowLayout {
                Layout.fillWidth: true
                spacing: 16

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    AppLabel {
                        text: qsTr("Sources de données")
                        color: root.theme.textPrimary
                        font.pixelSize: 26
                        font.weight: Font.Bold
                    }
                    AppLabel {
                        Layout.fillWidth: true
                        Layout.maximumWidth: 680
                        text: qsTr("Connectez des bases de données, des sources ODBC ou des fichiers locaux. Chaque source pourra ensuite être explorée et interrogée en langage naturel.")
                        color: root.theme.textSecondary
                        font.pixelSize: 14
                        wrapMode: Text.WordWrap
                        lineHeight: 1.2
                    }
                }

                AppButton {
                    Layout.alignment: Qt.AlignTop
                    variant: "primary"
                    iconText: "+"
                    label: qsTr("Nouvelle source de données")
                    onClicked: root.openNewSource()
                }
            }

            // ---------- Titre de la liste ----------
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                AppLabel {
                    text: qsTr("Sources enregistrées")
                    color: root.theme.textPrimary
                    font.pixelSize: 18
                    font.weight: Font.DemiBold
                }
                Tag {
                    text: String(root.connections.length)
                    tint: root.theme.accent
                }
                Item { Layout.fillWidth: true }
                Tag {
                    visible: root.demoMode
                    text: qsTr("Données de démonstration")
                    tint: root.theme.warning
                }
            }

            // ---------- Cartes ----------
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 12

                Repeater {
                    model: root.connections

                    delegate: SourceCard {
                        required property var modelData

                        Layout.fillWidth: true
                        iconText: root.modeIcon(modelData.mode)
                        tint: root.modeTint(modelData.mode)
                        title: modelData.name
                        typeText: root.typeLabel(modelData)
                        modeText: root.modeLabel(modelData.mode)
                        location: modelData.location || root.locationOf(modelData)
                        statusText: root.statusInfo(modelData.status).text
                        statusColor: root.statusInfo(modelData.status).color
                        statusMessage: modelData.statusMessage || ""
                        testing: modelData.status === "testing"

                        onTestClicked: root.requestTest(modelData.id)
                        onEditClicked: root.openEditSource(modelData.id)
                        onDeleteClicked: root.requestDelete(modelData.id)
                    }
                }

                // État vide
                Rectangle {
                    visible: root.connections.length === 0
                    Layout.fillWidth: true
                    implicitHeight: emptyColumn.implicitHeight + 64
                    radius: root.theme.radius
                    color: root.theme.card
                    border.width: 1
                    border.color: root.theme.border

                    ColumnLayout {
                        id: emptyColumn
                        anchors.centerIn: parent
                        width: Math.min(parent.width - 48, 420)
                        spacing: 12

                        AppLabel {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: qsTr("Aucune source de données")
                            color: root.theme.textPrimary
                            font.pixelSize: 17
                            font.weight: Font.DemiBold
                        }
                        AppLabel {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: qsTr("Ajoutez votre première source pour commencer à explorer vos données.")
                            color: root.theme.textMuted
                            font.pixelSize: 13
                            wrapMode: Text.WordWrap
                        }
                        AppButton {
                            Layout.alignment: Qt.AlignHCenter
                            variant: "primary"
                            iconText: "+"
                            label: qsTr("Nouvelle source de données")
                            onClicked: root.openNewSource()
                        }
                    }
                }
            }

            Item { Layout.preferredHeight: 8 }
        }
    }

    // ==================================================================
    // 6. FENÊTRE DE CRÉATION / MODIFICATION
    // ==================================================================
    Popup {
        id: editor

        // ---------- État du formulaire ----------
        property string editingId: ""          // vide = création
        property string mode: "native"         // "native" | "odbc" | "file"
        property string providerKey: "postgresql"
        property string odbcSource: "dsn"      // "dsn" | "custom" | "string"
        property string odbcDsn: ""
        property string fileFormat: "csv"
        property bool hadPassword: false       // la source modifiée avait déjà un mot de passe

        readonly property var currentProvider: root.providerByKey(providerKey) || ({})
        readonly property bool providerFileBased: currentProvider.fileBased === true
        readonly property bool providerAvailable: currentProvider.available !== false
        readonly property var currentFormat: root.formatByKey(fileFormat) || ({})

        readonly property bool extensionMismatch:
            filePathField.text.trim() !== ""
            && !root.hasExtension(filePathField.text, currentFormat.extensions || [])

        readonly property bool connStringHasSecret:
            /(^|;)\s*(pwd|password)\s*=/i.test(connStringField.text)

        // Informations sur le pilote ODBC utilisé (recalculées automatiquement).
        readonly property var driverState: computeDriverState()

        // Premier problème du formulaire ("" = formulaire valide).
        readonly property string formError: computeError()

        // ---------- Taille et apparence ----------
        anchors.centerIn: parent
        width: Math.min(780, root.width - 64)
        height: Math.min(root.height - 48, dialogColumn.implicitHeight + topPadding + bottomPadding)
        padding: 24
        modal: true
        focus: true
        // Pas de fermeture au clic extérieur : évite de perdre une saisie par erreur.
        closePolicy: Popup.CloseOnEscape

        enter: Transition { NumberAnimation { property: "opacity"; from: 0.0; to: 1.0; duration: 140 } }
        exit: Transition { NumberAnimation { property: "opacity"; from: 1.0; to: 0.0; duration: 100 } }

        background: Rectangle {
            radius: 16
            color: root.theme.card
            border.width: 1
            border.color: root.theme.border
        }

        onOpened: nameField.forceActiveFocus()
        // Les mots de passe ne restent jamais en mémoire dans la page.
        onClosed: clearSecrets()

        // ---------- Fonctions du formulaire ----------
        function clearSecrets() {
            passwordField.text = ""
            odbcPasswordField.text = ""
        }

        function resetForm() {
            editingId = ""
            hadPassword = false
            nameField.text = ""
            hostField.text = ""
            portField.text = ""
            databaseField.text = ""
            userField.text = ""
            nativePathField.text = ""
            customDsnField.text = ""
            connStringField.text = ""
            odbcUserField.text = ""
            filePathField.text = ""
            clearSecrets()
        }

        function prepareNew() {
            resetForm()
            mode = "native"
            odbcSource = "dsn"
            odbcDsn = root.odbcDataSources.length > 0 ? root.odbcDataSources[0].name : ""
            fileFormat = root.fileFormats.length > 0 ? root.fileFormats[0].key : ""
            selectProvider(root.nativeProviders.length > 0 ? root.nativeProviders[0].key : "")
        }

        function prepareEdit(c) {
            prepareNew()
            editingId = c.id
            mode = c.mode
            nameField.text = c.name || ""
            hadPassword = c.hasPassword === true

            if (c.mode === "native") {
                providerKey = c.type
                hostField.text = c.host || ""
                portField.text = c.port ? String(c.port) : ""
                databaseField.text = c.database || ""
                userField.text = c.username || ""
                nativePathField.text = c.filePath || ""
            } else if (c.mode === "odbc") {
                odbcSource = c.odbcSource || "dsn"
                if (odbcSource === "dsn")
                    odbcDsn = c.dsn || odbcDsn
                else if (odbcSource === "custom")
                    customDsnField.text = c.dsn || ""
                connStringField.text = c.connectionString || ""
                odbcUserField.text = c.username || ""
            } else {
                fileFormat = c.type
                filePathField.text = c.filePath || ""
            }
        }

        // Choix d'un SGBD : propose son port par défaut.
        function selectProvider(key) {
            providerKey = key
            const p = root.providerByKey(key)
            if (p && !p.fileBased && p.defaultPort)
                portField.text = String(p.defaultPort)
            else
                portField.text = ""
        }

        // Ouvre la boîte de sélection de fichier avec les bons filtres.
        function browse(target) {
            fileDialog.target = target
            let filters = []
            if (target === "native") {
                filters.push(root.fileFilter(currentProvider.label || "SQLite",
                                             currentProvider.extensions || ["db"]))
            } else {
                filters.push(root.fileFilter(currentFormat.label || "", currentFormat.extensions || []))
            }
            filters.push(qsTr("Tous les fichiers (*)"))
            fileDialog.nameFilters = filters
            fileDialog.open()
        }

        // Applique le fichier choisi (et devine le format d'après l'extension).
        function applyPickedFile(target, path) {
            if (target === "native") {
                nativePathField.text = path
                return
            }
            filePathField.text = path
            for (let i = 0; i < root.fileFormats.length; ++i) {
                if (root.hasExtension(path, root.fileFormats[i].extensions)) {
                    fileFormat = root.fileFormats[i].key
                    break
                }
            }
        }

        function detectDriver(connectionString) {
            const m = /driver\s*=\s*\{?([^};]+)\}?/i.exec(connectionString)
            return m ? m[1].trim() : ""
        }

        function computeDriverState() {
            let name = ""
            let detail = ""

            if (odbcSource === "dsn") {
                const d = root.dsnByName(odbcDsn)
                if (!d)
                    return { name: "—", detail: qsTr("Sélectionnez un DSN pour afficher son pilote."), state: "unknown" }
                name = d.driver
                detail = d.description || ""
            } else if (odbcSource === "custom") {
                const d2 = root.dsnByName(customDsnField.text)
                if (!d2)
                    return { name: qsTr("Défini par le DSN"),
                             detail: qsTr("Le pilote sera lu dans la configuration de ce DSN par le gestionnaire ODBC."),
                             state: "unknown" }
                name = d2.driver
                detail = qsTr("DSN reconnu sur cette machine.")
            } else {
                name = detectDriver(connStringField.text)
                if (name === "")
                    return { name: qsTr("Non détecté"),
                             detail: qsTr("Ajoutez « Driver={nom du pilote} » à la chaîne de connexion."),
                             state: "warning" }
            }

            if (root.odbcDrivers.length === 0)
                return { name: name, detail: detail, state: "unknown" }

            const installed = root.odbcDrivers.some(function (d) {
                return d.toLowerCase() === name.toLowerCase()
            })
            return { name: name, detail: detail, state: installed ? "ok" : "warning" }
        }

        function nameTaken(name) {
            const wanted = name.toLowerCase()
            for (let i = 0; i < root.connections.length; ++i) {
                const c = root.connections[i]
                if (c.id !== editingId && String(c.name).toLowerCase() === wanted)
                    return true
            }
            return false
        }

        function computeError() {
            const name = nameField.text.trim()
            if (name.length === 0)
                return qsTr("Saisissez un nom pour cette source.")
            if (nameTaken(name))
                return qsTr("Une source porte déjà ce nom.")

            if (mode === "native") {
                if (!providerAvailable)
                    return qsTr("Ce type de base de données n'est pas encore disponible.")
                if (providerFileBased) {
                    if (nativePathField.text.trim() === "")
                        return qsTr("Sélectionnez le fichier de base de données.")
                } else {
                    if (hostField.text.trim() === "")
                        return qsTr("Renseignez l'hôte.")
                    if (portField.text.trim() !== "" && !portField.acceptable)
                        return qsTr("Le port doit être un nombre entre 1 et 65535.")
                    if (databaseField.text.trim() === "")
                        return qsTr("Renseignez le nom de la base de données.")
                }
            } else if (mode === "odbc") {
                if (odbcSource === "dsn" && odbcDsn === "")
                    return qsTr("Sélectionnez un DSN.")
                if (odbcSource === "custom" && customDsnField.text.trim() === "")
                    return qsTr("Saisissez le nom du DSN.")
                if (odbcSource === "string") {
                    if (connStringField.text.trim() === "")
                        return qsTr("Saisissez la chaîne de connexion.")
                    if (connStringHasSecret)
                        return qsTr("Retirez le mot de passe de la chaîne de connexion.")
                }
            } else {
                if (filePathField.text.trim() === "")
                    return qsTr("Sélectionnez un fichier.")
                if (extensionMismatch)
                    return qsTr("L'extension du fichier ne correspond pas au format choisi.")
            }
            return ""
        }

        // Construit la configuration transmise à Python.
        function collectConfig() {
            const c = { id: editingId, name: nameField.text.trim(), mode: mode, password: "" }

            if (mode === "native") {
                c.type = providerKey
                if (providerFileBased) {
                    c.filePath = nativePathField.text.trim()
                } else {
                    c.host = hostField.text.trim()
                    c.port = portField.text.trim() === "" ? currentProvider.defaultPort
                                                          : parseInt(portField.text)
                    c.database = databaseField.text.trim()
                    c.username = userField.text.trim()
                    c.password = passwordField.text
                }
            } else if (mode === "odbc") {
                c.type = "odbc"
                c.odbcSource = odbcSource
                c.dsn = odbcSource === "dsn" ? odbcDsn
                      : odbcSource === "custom" ? customDsnField.text.trim() : ""
                c.connectionString = odbcSource === "string" ? connStringField.text.trim() : ""
                c.username = odbcUserField.text.trim()
                c.password = odbcPasswordField.text
            } else {
                c.type = fileFormat
                c.filePath = filePathField.text.trim()
            }

            // En modification, un mot de passe vide signifie « conserver l'actuel ».
            c.keepExistingPassword = editingId !== "" && c.password === ""
            return c
        }

        function submit() {
            if (formError !== "")
                return

            const config = collectConfig()

            // Transmettre la configuration au backend Python.
            root.saveRequested(config)

            // Effacer les secrets après transmission.
            clearSecrets()

            close()
        }

        // ---------- Contenu ----------
        contentItem: ColumnLayout {
            id: dialogColumn
            spacing: 16

            // Titre
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    AppLabel {
                        text: editor.editingId === "" ? qsTr("Nouvelle source de données")
                                                      : qsTr("Modifier la source")
                        color: root.theme.textPrimary
                        font.pixelSize: 20
                        font.weight: Font.Bold
                    }
                    AppLabel {
                        text: qsTr("Choisissez le mode de connexion, puis renseignez les informations.")
                        color: root.theme.textMuted
                        font.pixelSize: 13
                    }
                }
                AppButton {
                    Layout.alignment: Qt.AlignTop
                    variant: "ghost"
                    compact: true
                    iconText: "\u2715"
                    onClicked: editor.close()
                }
            }

            // Choix du mode
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ModeCard {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    iconText: root.modeIcon("native")
                    tint: root.modeTint("native")
                    title: qsTr("Native")
                    description: qsTr("PostgreSQL, MySQL, SQLite, SQL Server...")
                    selected: editor.mode === "native"
                    enabled: editor.editingId === "" || editor.mode === "native"
                    onClicked: editor.mode = "native"
                }
                ModeCard {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    iconText: root.modeIcon("odbc")
                    tint: root.modeTint("odbc")
                    title: "ODBC"
                    description: qsTr("Disponible dans une prochaine version.")
                    selected: editor.mode === "odbc"
                    enabled: false
                    onClicked: {}
                }
                ModeCard {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    iconText: root.modeIcon("file")
                    tint: root.modeTint("file")
                    title: qsTr("Fichier local")
                    description: qsTr("Disponible dans une prochaine version.")
                    selected: editor.mode === "file"
                    enabled: false
                    onClicked: {}
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: root.theme.border
            }

            // Formulaire dynamique (défile si la fenêtre est trop basse)
            ScrollView {
                id: formScroll

                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 140
                Layout.preferredHeight: formColumn.implicitHeight
                clip: true
                rightPadding: 14
                contentWidth: availableWidth
                contentHeight: formColumn.implicitHeight

                ColumnLayout {
                    id: formColumn

                    width: formScroll.availableWidth
                    spacing: 16

                    // ----- Nom (commun aux trois modes) -----
                    FormField {
                        id: nameField
                        Layout.fillWidth: true
                        label: qsTr("Nom de la connexion")
                        placeholder: qsTr("Ex. : ventes_prod")
                    }

                    // ======== MODE NATIF ========
                    ColumnLayout {
                        id: nativeForm

                        visible: editor.mode === "native"
                        Layout.fillWidth: true
                        spacing: 16

                        ChoiceField {
                            Layout.fillWidth: true
                            label: qsTr("Type de base de données")
                            options: root.nativeProviders.map(function (p) {
                                return { key: p.key,
                                         label: p.available === false
                                                ? p.label + qsTr(" (bientôt disponible)") : p.label }
                            })
                            currentKey: editor.providerKey
                            onPicked: (key) => editor.selectProvider(key)
                        }

                        NoticeBox {
                            visible: !editor.providerAvailable
                            Layout.fillWidth: true
                            tone: "warning"
                            text: qsTr("Le pilote %1 n'est pas encore pris en charge. Cette entrée est réservée pour une prochaine version.")
                                  .arg(editor.currentProvider.label || "")
                        }

                        // SGBD basé sur un fichier (SQLite)
                        RowLayout {
                            visible: editor.providerAvailable && editor.providerFileBased
                            Layout.fillWidth: true
                            spacing: 10

                            FormField {
                                id: nativePathField
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignTop
                                label: qsTr("Fichier de base de données")
                                placeholder: qsTr("Chemin complet du fichier")
                            }
                            AppButton {
                                Layout.alignment: Qt.AlignBottom
                                iconText: "\uD83D\uDCC2"
                                label: qsTr("Parcourir…")
                                onClicked: editor.browse("native")
                            }
                        }

                        // SGBD réseau (PostgreSQL, MySQL, SQL Server...)
                        ColumnLayout {
                            visible: editor.providerAvailable && !editor.providerFileBased
                            Layout.fillWidth: true
                            spacing: 16

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                FormField {
                                    id: hostField
                                    Layout.fillWidth: true
                                    Layout.alignment: Qt.AlignTop
                                    label: qsTr("Hôte")
                                    placeholder: "localhost"
                                }
                                FormField {
                                    id: portField
                                    Layout.preferredWidth: 140
                                    Layout.alignment: Qt.AlignTop
                                    label: qsTr("Port")
                                    placeholder: String(editor.currentProvider.defaultPort || "")
                                    validator: IntValidator { bottom: 1; top: 65535 }
                                }
                            }

                            FormField {
                                id: databaseField
                                Layout.fillWidth: true
                                label: qsTr("Base de données")
                                placeholder: qsTr("Nom de la base")
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12

                                FormField {
                                    id: userField
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    Layout.alignment: Qt.AlignTop
                                    label: qsTr("Utilisateur")
                                }
                                FormField {
                                    id: passwordField
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    Layout.alignment: Qt.AlignTop
                                    label: qsTr("Mot de passe")
                                    secret: true
                                    hint: editor.editingId !== "" && editor.hadPassword
                                          ? qsTr("Laissez vide pour conserver le mot de passe actuel.") : ""
                                }
                            }
                        }
                    }

                    // ======== MODE ODBC ========
                    ColumnLayout {
                        id: odbcForm

                        visible: editor.mode === "odbc"
                        Layout.fillWidth: true
                        spacing: 16

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            AppLabel {
                                text: qsTr("Méthode de connexion")
                                color: root.theme.textSecondary
                                font.pixelSize: 13
                                font.weight: Font.Medium
                            }
                            Segmented {
                                Layout.fillWidth: true
                                options: [
                                    { key: "dsn",    label: qsTr("DSN existant") },
                                    { key: "custom", label: qsTr("DSN personnalisé") },
                                    { key: "string", label: qsTr("Chaîne de connexion") }
                                ]
                                currentKey: editor.odbcSource
                                onPicked: (key) => editor.odbcSource = key
                            }
                        }

                        // DSN existant
                        RowLayout {
                            visible: editor.odbcSource === "dsn"
                            Layout.fillWidth: true
                            spacing: 10

                            ChoiceField {
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignTop
                                label: qsTr("DSN détectés sur cette machine")
                                options: root.odbcDataSources.map(function (d) {
                                    return { key: d.name, label: d.name }
                                })
                                currentKey: editor.odbcDsn
                                onPicked: (key) => editor.odbcDsn = key
                            }
                            AppButton {
                                Layout.alignment: Qt.AlignBottom
                                iconText: "\u21BB"
                                label: qsTr("Actualiser")
                                onClicked: root.odbcRefreshRequested()
                            }
                        }
                        NoticeBox {
                            visible: editor.odbcSource === "dsn" && root.odbcDataSources.length === 0
                            Layout.fillWidth: true
                            tone: "warning"
                            text: qsTr("Aucun DSN détecté. Créez-en un dans l'administrateur de sources de données ODBC, ou utilisez un DSN personnalisé ou une chaîne de connexion.")
                        }

                        // DSN personnalisé
                        FormField {
                            id: customDsnField
                            visible: editor.odbcSource === "custom"
                            Layout.fillWidth: true
                            label: qsTr("Nom du DSN")
                            placeholder: qsTr("Ex. : MonDSN")
                        }

                        // Chaîne de connexion
                        FormField {
                            id: connStringField
                            visible: editor.odbcSource === "string"
                            Layout.fillWidth: true
                            label: qsTr("Chaîne de connexion ODBC")
                            placeholder: "Driver={PostgreSQL Unicode};Server=localhost;Port=5432;Database=ma_base;"
                            hint: qsTr("Ne mettez pas le mot de passe ici : utilisez le champ prévu ci-dessous.")
                        }
                        NoticeBox {
                            visible: editor.odbcSource === "string" && editor.connStringHasSecret
                            Layout.fillWidth: true
                            tone: "danger"
                            text: qsTr("La chaîne contient un mot de passe (PWD ou Password). Il serait stocké en clair : retirez-le et saisissez-le dans le champ « Mot de passe ».")
                        }

                        // Identifiants (si nécessaires)
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12

                            FormField {
                                id: odbcUserField
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Layout.alignment: Qt.AlignTop
                                label: qsTr("Utilisateur")
                                optional: true
                            }
                            FormField {
                                id: odbcPasswordField
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Layout.alignment: Qt.AlignTop
                                label: qsTr("Mot de passe")
                                optional: true
                                secret: true
                                hint: editor.editingId !== "" && editor.hadPassword
                                      ? qsTr("Laissez vide pour conserver le mot de passe actuel.") : ""
                            }
                        }

                        // Informations sur le pilote
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: driverColumn.implicitHeight + 32
                            radius: 12
                            color: root.theme.field
                            border.width: 1
                            border.color: root.theme.border

                            ColumnLayout {
                                id: driverColumn

                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.margins: 16
                                spacing: 6

                                RowLayout {
                                    Layout.fillWidth: true

                                    AppLabel {
                                        text: qsTr("Pilote ODBC utilisé")
                                        color: root.theme.textSecondary
                                        font.pixelSize: 13
                                        font.weight: Font.Medium
                                    }
                                    Item { Layout.fillWidth: true }
                                    Tag {
                                        text: editor.driverState.state === "ok" ? qsTr("Installé")
                                            : editor.driverState.state === "warning" ? qsTr("À vérifier")
                                            : qsTr("Inconnu")
                                        tint: editor.driverState.state === "ok" ? root.theme.success
                                            : editor.driverState.state === "warning" ? root.theme.warning
                                            : root.theme.textMuted
                                    }
                                }
                                AppLabel {
                                    Layout.fillWidth: true
                                    text: editor.driverState.name
                                    color: root.theme.textPrimary
                                    font.pixelSize: 15
                                    font.weight: Font.DemiBold
                                    elide: Text.ElideRight
                                }
                                AppLabel {
                                    visible: editor.driverState.detail !== ""
                                    Layout.fillWidth: true
                                    text: editor.driverState.detail
                                    color: root.theme.textMuted
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                }
                                AppLabel {
                                    visible: editor.driverState.state === "warning" && root.odbcDrivers.length > 0
                                    Layout.fillWidth: true
                                    text: qsTr("Ce pilote ne figure pas dans la liste des pilotes détectés sur cette machine.")
                                    color: root.theme.warning
                                    font.pixelSize: 12
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }

                    // ======== MODE FICHIER LOCAL ========
                    ColumnLayout {
                        id: fileForm

                        visible: editor.mode === "file"
                        Layout.fillWidth: true
                        spacing: 16

                        ChoiceField {
                            Layout.fillWidth: true
                            label: qsTr("Format du fichier")
                            options: root.fileFormats.map(function (f) {
                                return { key: f.key,
                                         label: f.label + "  (" + f.extensions.map(function (e) {
                                             return "." + e }).join(", ") + ")" }
                            })
                            currentKey: editor.fileFormat
                            onPicked: (key) => editor.fileFormat = key
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10

                            FormField {
                                id: filePathField
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignTop
                                label: qsTr("Chemin complet du fichier")
                                placeholder: qsTr("Cliquez sur « Parcourir » ou collez le chemin")
                            }
                            AppButton {
                                Layout.alignment: Qt.AlignBottom
                                iconText: "\uD83D\uDCC2"
                                label: qsTr("Parcourir…")
                                onClicked: editor.browse("file")
                            }
                        }

                        NoticeBox {
                            visible: editor.extensionMismatch
                            Layout.fillWidth: true
                            tone: "warning"
                            text: qsTr("L'extension de ce fichier ne correspond pas au format %1 (%2).")
                                  .arg(editor.currentFormat.label || "")
                                  .arg((editor.currentFormat.extensions || []).map(function (e) {
                                      return "." + e }).join(", "))
                        }
                    }

                    // ----- Note de sécurité (modes avec mot de passe) -----
                    NoticeBox {
                        visible: (editor.mode === "native" && editor.providerAvailable && !editor.providerFileBased)
                                 || editor.mode === "odbc"
                        Layout.fillWidth: true
                        text: qsTr("Le mot de passe n'est jamais réaffiché ni conservé dans cette page : il est transmis une seule fois à l'application, qui doit le stocker de façon sécurisée.")
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: root.theme.border
            }

            // Pied de la fenêtre
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                AppLabel {
                    Layout.fillWidth: true
                    text: editor.formError
                    color: root.theme.textMuted
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                }
                AppButton {
                    label: qsTr("Annuler")
                    onClicked: editor.close()
                }
                AppButton {
                    variant: "primary"
                    label: editor.editingId === "" ? qsTr("Ajouter la source") : qsTr("Enregistrer")
                    enabled: editor.formError === ""
                    onClicked: editor.submit()
                }
            }
        }
    }

    // ==================================================================
    // 7. CONFIRMATION DE SUPPRESSION
    // ==================================================================
    Popup {
        id: confirmPopup

        anchors.centerIn: parent
        width: Math.min(420, root.width - 64)
        padding: 24
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape

        background: Rectangle {
            radius: 16
            color: root.theme.card
            border.width: 1
            border.color: root.theme.border
        }

        contentItem: ColumnLayout {
            spacing: 12

            AppLabel {
                text: qsTr("Supprimer cette source ?")
                color: root.theme.textPrimary
                font.pixelSize: 18
                font.weight: Font.Bold
            }
            AppLabel {
                Layout.fillWidth: true
                text: qsTr("La source « %1 » sera retirée de la liste. Cette action est irréversible.")
                      .arg(root.findById(root.pendingDeleteId) ? root.findById(root.pendingDeleteId).name : "")
                color: root.theme.textSecondary
                font.pixelSize: 13
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 8
                spacing: 10

                Item { Layout.fillWidth: true }
                AppButton {
                    label: qsTr("Annuler")
                    onClicked: { root.pendingDeleteId = ""; confirmPopup.close() }
                }
                AppButton {
                    variant: "danger"
                    iconText: "\u2715"
                    label: qsTr("Supprimer")
                    onClicked: { root.confirmDelete(); confirmPopup.close() }
                }
            }
        }
    }
}

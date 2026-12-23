import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "../components"
import "../components/dictionary"

/*
 * AI Data Assistant - Page « Dictionnaire de données »
 * (frontend/pages/DataDictionaryPage.qml)
 *
 * Orchestration uniquement : en-tête, cartes statistiques, arborescence,
 * détails et états. Aucune donnée codée en dur, aucune logique métier.
 *
 * Contrat avec Python (via main.qml) : propriétés en entrée, signaux en sortie.
 * La sélection (connexion, objet ouvert) appartient à main.qml : la page
 * n'écrit jamais dans ces propriétés, elle émet des signaux.
 */
Rectangle {
    id: root

    // ==================================================================
    // API PUBLIQUE : propriétés
    // ==================================================================

    // Affiche des pastilles « DÉMO » quand les données sont provisoires.
    property bool demoData: false

    // Connexions disponibles : [{ id, name, ... }] (celles de DatabaseBridge).
    property var connections: []
    property string selectedConnectionId: ""

    // "noConnection", "notExplored", "loading", "error" ou "ready".
    property string loadState: "notExplored"
    property string errorMessage: ""

    // { connections, schemas, tables, views, columns, relations }
    property var stats: ({})

    // Liste PLATE des objets explorés :
    //   [{ schema, name, kind ("table" | "view"), relationCount, columnNames: [...] }]
    // `columnNames` sert à la recherche par nom de colonne.
    property var tree: []

    // Objet ouvert (conservé par main.qml) et ses détails (fournis par Python).
    property string selectedSchema: ""
    property string selectedName: ""
    property string selectedKind: ""
    property var selectedObject: null
    property bool objectLoading: false

    // Enregistrement d'une description.
    property bool saving: false
    property string saveError: ""

    // ==================================================================
    // API PUBLIQUE : signaux
    // ==================================================================
    signal connectionSelected(string connectionId)
    signal refreshRequested()
    signal syncRequested()
    signal objectSelected(string schema, string name, string kind)
    signal tableDescriptionSaved(string schema, string name, string text)
    signal columnDescriptionSaved(string schema, string table, string column, string text)
    // Ajout au contrat : lien vers la rubrique « Connexions » quand la liste est vide.
    signal openConnectionsRequested()

    // ==================================================================
    // Thème
    // ==================================================================
    readonly property QtObject theme: QtObject {
        readonly property color background:    "#0B1020"
        readonly property color card:          "#131B34"
        readonly property color border:        "#222C4C"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    color: theme.background

    // ==================================================================
    // Données dérivées
    // ==================================================================
    readonly property bool hasConnection: selectedConnectionId !== ""
    readonly property bool loading: hasConnection && loadState === "loading"

    // État effectivement affiché.
    readonly property string viewState: {
        if (!hasConnection)
            return "noConnection"
        if (loadState === "loading" || loadState === "error")
            return loadState
        if (loadState === "ready" && (tree || []).length > 0)
            return "ready"
        return "notExplored"
    }

    readonly property var connectionOptions: (connections || []).map(function (c) {
        return { key: String(c.id), label: String(c.name) }
    })

    readonly property string connectionName: {
        const list = connections || []
        for (let i = 0; i < list.length; ++i) {
            if (String(list[i].id) === selectedConnectionId)
                return String(list[i].name)
        }
        return ""
    }

    readonly property var schemaNames: {
        const seen = {}
        const out = []
        const list = tree || []
        for (let i = 0; i < list.length; ++i) {
            const s = list[i].schema !== undefined && list[i].schema !== null ? String(list[i].schema) : ""
            if (!seen[s]) {
                seen[s] = true
                out.push(s)
            }
        }
        out.sort(function (a, b) { return a.localeCompare(b) })
        return out
    }

    // Filtrage côté QML (première version).
    function filterObjects() {
        const source = tree || []
        const q = filters.searchText.trim().toLowerCase()
        const out = []
        for (let i = 0; i < source.length; ++i) {
            const o = source[i]
            if (filters.schemaKey !== "" && String(o.schema) !== filters.schemaKey)
                continue
            if (filters.kindFilter !== "all" && o.kind !== filters.kindFilter)
                continue
            if (filters.onlyWithRelations && !(o.relationCount > 0))
                continue
            if (q !== "") {
                let hit = String(o.name).toLowerCase().indexOf(q) >= 0
                if (!hit && o.columnNames) {
                    for (let j = 0; j < o.columnNames.length && !hit; ++j)
                        hit = String(o.columnNames[j]).toLowerCase().indexOf(q) >= 0
                }
                if (!hit)
                    continue
            }
            out.push(o)
        }
        return out
    }
    readonly property var filteredTree: filterObjects()

    readonly property bool hasObject: selectedName !== ""
                                      && selectedObject !== null && selectedObject !== undefined
                                      && selectedObject.name !== undefined

    // Cartes statistiques.
    readonly property var statItems: [
        { key: "connections", title: qsTr("Connexions"), icon: "\u21C4", tint: "#6D8CFF" },
        { key: "schemas",     title: qsTr("Schémas"),    icon: "\u25A3", tint: "#9B7BFF" },
        { key: "tables",      title: qsTr("Tables"),     icon: "\u25A6", tint: "#2DD4A7" },
        { key: "views",       title: qsTr("Vues"),       icon: "\u25CE", tint: "#F5B544" },
        { key: "columns",     title: qsTr("Colonnes"),   icon: "\u2263", tint: "#6D8CFF" },
        { key: "relations",   title: qsTr("Relations"),  icon: "\u2194", tint: "#9B7BFF" }
    ]

    function statValue(key) {
        const v = stats ? stats[key] : undefined
        return v === undefined || v === null ? "\u2014" : String(v)
    }

    // ==================================================================
    // CONTENU
    // ==================================================================
    ScrollView {
        id: scroll

        anchors.fill: parent
        padding: 32
        clip: true
        contentWidth: availableWidth
        contentHeight: page.implicitHeight

        ColumnLayout {
            id: page

            width: scroll.availableWidth
            spacing: 20

            // ----------------------------------------------------------
            // A. EN-TÊTE
            // ----------------------------------------------------------
            GridLayout {
                id: header

                Layout.fillWidth: true
                columns: root.width >= 1000 ? 2 : 1
                columnSpacing: 24
                rowSpacing: 14

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    RowLayout {
                        spacing: 12

                        Label {
                            text: qsTr("Dictionnaire de données")
                            color: root.theme.textPrimary
                            font.family: root.theme.fontFamily
                            font.pixelSize: 26
                            font.weight: Font.Bold
                        }
                        Tag {
                            visible: root.demoData
                            text: qsTr("DÉMO")
                            tint: "#F5B544"
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: qsTr("Explorez, comprenez et documentez vos structures de données.")
                        color: root.theme.textSecondary
                        font.family: root.theme.fontFamily
                        font.pixelSize: 14
                        wrapMode: Text.WordWrap
                    }
                }

                RowLayout {
                    Layout.alignment: header.columns === 2 ? (Qt.AlignRight | Qt.AlignTop) : Qt.AlignLeft
                    spacing: 10

                    ChoiceField {
                        Layout.preferredWidth: 260
                        options: root.connectionOptions
                        currentKey: root.selectedConnectionId
                        placeholder: qsTr("Choisir une connexion")
                        enabled: !root.loading
                        onPicked: (key) => root.connectionSelected(key)
                    }
                    AppButton {
                        iconText: "\u21BB"
                        label: qsTr("Actualiser")
                        toolTipText: qsTr("Recharge le dictionnaire enregistré")
                        enabled: root.hasConnection && !root.loading
                        onClicked: root.refreshRequested()
                    }
                    AppButton {
                        variant: "primary"
                        iconText: "\u27F3"
                        label: qsTr("Synchroniser le dictionnaire")
                        toolTipText: qsTr("Relit la structure de la base de données")
                        busy: root.loading
                        enabled: root.hasConnection
                        onClicked: root.syncRequested()
                    }
                }
            }

            // ----------------------------------------------------------
            // B. CARTES STATISTIQUES
            // ----------------------------------------------------------
            GridLayout {
                id: statsGrid

                Layout.fillWidth: true
                visible: root.viewState === "ready"
                columns: root.width >= 1150 ? 6 : (root.width >= 700 ? 3 : 2)
                columnSpacing: 14
                rowSpacing: 14
                uniformCellWidths: true

                Repeater {
                    model: root.statItems

                    delegate: StatCard {
                        required property var modelData

                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.minimumWidth: 120
                        title: modelData.title
                        value: root.statValue(modelData.key)
                        iconText: modelData.icon
                        accentColor: modelData.tint
                        demo: root.demoData
                    }
                }
            }

            // ----------------------------------------------------------
            // C + D + F. CORPS : arborescence, détails et états
            // ----------------------------------------------------------
            Item {
                id: body

                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(540,
                    scroll.availableHeight - header.implicitHeight
                    - (statsGrid.visible ? statsGrid.implicitHeight + page.spacing : 0)
                    - page.spacing)

                // ---------- Dictionnaire chargé ----------
                RowLayout {
                    anchors.fill: parent
                    visible: root.viewState === "ready"
                    spacing: 16

                    // Panneau gauche : filtres + arborescence
                    Rectangle {
                        Layout.fillHeight: true
                        Layout.preferredWidth: scroll.availableWidth < 1100 ? 290 : 340
                        Layout.minimumWidth: 260
                        radius: 14
                        color: root.theme.card
                        border.width: 1
                        border.color: root.theme.border

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 16
                            spacing: 12

                            DictionaryFilters {
                                id: filters

                                Layout.fillWidth: true
                                schemas: root.schemaNames
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 1
                                color: root.theme.border
                            }

                            Item {
                                Layout.fillWidth: true
                                Layout.fillHeight: true

                                SchemaTree {
                                    anchors.fill: parent
                                    visible: root.filteredTree.length > 0
                                    connectionName: root.connectionName
                                    objects: root.filteredTree
                                    selectedSchema: root.selectedSchema
                                    selectedName: root.selectedName
                                    selectedKind: root.selectedKind
                                    forceExpand: filters.active
                                    onObjectSelected: (schema, name, kind) =>
                                        root.objectSelected(schema, name, kind)
                                }

                                // Aucun résultat
                                StateView {
                                    anchors.fill: parent
                                    visible: root.filteredTree.length === 0
                                    compact: true
                                    iconText: "\u2315"
                                    title: qsTr("Aucun résultat")
                                    message: qsTr("Aucune table ou vue ne correspond à votre recherche ou à vos filtres.")
                                    actionLabel: qsTr("Réinitialiser les filtres")
                                    actionVariant: "secondary"
                                    onActionClicked: filters.reset()
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                text: qsTr("%1 objet(s) affiché(s) sur %2")
                                      .arg(root.filteredTree.length).arg((root.tree || []).length)
                                color: root.theme.textMuted
                                font.family: root.theme.fontFamily
                                font.pixelSize: 12
                                elide: Text.ElideRight
                            }
                        }
                    }

                    // Panneau droit : détails de l'objet
                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        ObjectDetailsPane {
                            anchors.fill: parent
                            visible: root.hasObject && !root.objectLoading
                            objectData: root.selectedObject
                            saving: root.saving
                            saveError: root.saveError
                            onTableDescriptionSaved: (schema, name, text) =>
                                root.tableDescriptionSaved(schema, name, text)
                            onColumnDescriptionSaved: (schema, table, column, text) =>
                                root.columnDescriptionSaved(schema, table, column, text)
                        }

                        Rectangle {
                            anchors.fill: parent
                            visible: !root.hasObject || root.objectLoading
                            radius: 14
                            color: root.theme.card
                            border.width: 1
                            border.color: root.theme.border

                            StateView {
                                anchors.fill: parent
                                busy: root.objectLoading
                                iconText: "\u25A6"
                                title: root.objectLoading ? qsTr("Chargement de l'objet...")
                                                          : qsTr("Sélectionnez une table ou une vue")
                                message: root.objectLoading ? ""
                                         : qsTr("Choisissez un objet dans l'arborescence pour consulter ses colonnes, ses relations et sa documentation.")
                            }
                        }
                    }
                }

                // ---------- États sans contenu ----------
                Rectangle {
                    anchors.fill: parent
                    visible: root.viewState !== "ready"
                    radius: 14
                    color: root.theme.card
                    border.width: 1
                    border.color: root.theme.border

                    // Aucune connexion sélectionnée
                    StateView {
                        anchors.fill: parent
                        visible: root.viewState === "noConnection"
                        iconText: "\u21C4"
                        title: (root.connections || []).length === 0
                               ? qsTr("Aucune connexion enregistrée")
                               : qsTr("Sélectionnez une connexion")
                        message: (root.connections || []).length === 0
                                 ? qsTr("Ajoutez une source de données pour explorer et documenter sa structure.")
                                 : qsTr("Choisissez une connexion dans la liste en haut de la page.")
                        actionLabel: (root.connections || []).length === 0 ? qsTr("Ouvrir les connexions") : ""
                        onActionClicked: root.openConnectionsRequested()
                    }

                    // Aucune exploration effectuée
                    StateView {
                        anchors.fill: parent
                        visible: root.viewState === "notExplored"
                        iconText: "\u26C1"
                        title: qsTr("Aucune exploration effectuée")
                        message: qsTr("Synchronisez le dictionnaire pour lire les schémas, tables, vues et relations de « %1 ».")
                                 .arg(root.connectionName)
                        actionLabel: qsTr("Synchroniser le dictionnaire")
                        actionIcon: "\u27F3"
                        onActionClicked: root.syncRequested()
                    }

                    // Chargement
                    StateView {
                        anchors.fill: parent
                        visible: root.viewState === "loading"
                        busy: true
                        title: qsTr("Lecture de la structure en cours...")
                        message: qsTr("Cette opération peut durer quelques instants selon la taille de la base.")
                    }

                    // Erreur de synchronisation
                    StateView {
                        anchors.fill: parent
                        visible: root.viewState === "error"
                        tone: "error"
                        iconText: "\u26A0"
                        title: qsTr("La synchronisation a échoué")
                        message: qsTr("Le dictionnaire n'a pas pu être mis à jour.")
                        detail: root.errorMessage
                        actionLabel: qsTr("Réessayer")
                        actionIcon: "\u27F3"
                        onActionClicked: root.syncRequested()
                    }
                }
            }

            Item { Layout.preferredHeight: 4 }
        }
    }
}

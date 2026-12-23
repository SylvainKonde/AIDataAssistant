import QtQuick
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Arborescence des structures (frontend/components/SchemaTree.qml)
 *
 *   Connexion
 *     └── Schéma
 *           ├── Tables
 *           │     └── table...
 *           └── Vues
 *                 └── vue...
 *
 * Implémentation : une ListView « à plat ». Chaque nœud visible est une
 * ligne avec une profondeur (`depth`).
 *
 * `objects` : liste PLATE d'objets { schema, name, kind ("table" | "view"),
 *             relationCount }. Le filtrage est fait par le parent.
 *
 * Clavier : Haut/Bas pour se déplacer, Droite/Gauche pour déployer/replier,
 * Entrée ou Espace pour ouvrir un objet ou plier/déplier un nœud.
 */
Item {
    id: root

    // ------------------------------------------------------------------
    // API publique
    // ------------------------------------------------------------------
    property string connectionName: ""
    property var objects: []

    // Objet actuellement ouvert (géré par le parent, qui conserve la sélection).
    property string selectedSchema: ""
    property string selectedName: ""
    property string selectedKind: ""

    // Déploie tout (utilisé pendant une recherche) : les plis sont ignorés.
    property bool forceExpand: false

    signal objectSelected(string schema, string name, string kind)

    // ------------------------------------------------------------------
    // État interne
    // ------------------------------------------------------------------
    // Clés des nœuds repliés par l'utilisateur : { "s:public": true, ... }
    property var collapsed: ({})

    readonly property var nodes: buildNodes()

    readonly property QtObject theme: QtObject {
        readonly property color hover:         "#18213D"
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color accentSoft:    Qt.alpha("#7280FF", 0.16)
        readonly property color tableTint:     "#6D8CFF"
        readonly property color viewTint:      "#9B7BFF"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    // ------------------------------------------------------------------
    // Construction de la liste des nœuds visibles
    // ------------------------------------------------------------------
    function buildNodes() {
        const list = objects || []
        const forced = forceExpand
        const result = []

        const rootOpen = forced || collapsed["c"] !== true
        result.push({
            type: "connection", key: "c", depth: 0,
            label: connectionName !== "" ? connectionName : qsTr("Connexion"),
            count: list.length, expandable: true, expanded: rootOpen
        })
        if (!rootOpen)
            return result

        // Regroupement par schéma, puis par type d'objet.
        const bySchema = {}
        const names = []
        for (let i = 0; i < list.length; ++i) {
            const o = list[i]
            const s = o.schema !== undefined && o.schema !== null ? String(o.schema) : ""
            if (bySchema[s] === undefined) {
                bySchema[s] = { table: [], view: [] }
                names.push(s)
            }
            bySchema[s][o.kind === "view" ? "view" : "table"].push(o)
        }
        names.sort(function (a, b) { return a.localeCompare(b) })

        for (let n = 0; n < names.length; ++n) {
            const s = names[n]
            const groups = bySchema[s]
            const skey = "s:" + s
            const sOpen = forced || collapsed[skey] !== true

            result.push({
                type: "schema", key: skey, depth: 1,
                label: s !== "" ? s : qsTr("(schéma par défaut)"),
                count: groups.table.length + groups.view.length,
                expandable: true, expanded: sOpen
            })
            if (!sOpen)
                continue

            const kinds = ["table", "view"]
            for (let k = 0; k < kinds.length; ++k) {
                const kind = kinds[k]
                const items = groups[kind]
                if (items.length === 0)
                    continue

                const gkey = "g:" + s + ":" + kind
                const gOpen = forced || collapsed[gkey] !== true
                result.push({
                    type: "group", key: gkey, depth: 2,
                    label: kind === "table" ? qsTr("Tables") : qsTr("Vues"),
                    kind: kind, count: items.length, expandable: true, expanded: gOpen
                })
                if (!gOpen)
                    continue

                items.sort(function (a, b) { return String(a.name).localeCompare(String(b.name)) })
                for (let j = 0; j < items.length; ++j) {
                    const o2 = items[j]
                    result.push({
                        type: "object", key: "o:" + s + "." + o2.name + ":" + kind, depth: 3,
                        label: String(o2.name), kind: kind, schema: s, name: String(o2.name),
                        relationCount: o2.relationCount || 0, expandable: false
                    })
                }
            }
        }
        return result
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------
    function indexOfKey(key) {
        for (let i = 0; i < nodes.length; ++i) {
            if (nodes[i].key === key)
                return i
        }
        return -1
    }

    // Plie ou déplie un nœud, en conservant la position de défilement.
    function toggle(key) {
        if (forceExpand)
            return
        const y = view.contentY
        const next = Object.assign({}, collapsed)
        if (next[key] === true)
            delete next[key]
        else
            next[key] = true
        collapsed = next

        Qt.callLater(function () {
            view.contentY = y
            const idx = root.indexOfKey(key)
            if (idx >= 0)
                view.currentIndex = idx
        })
    }

    function setExpanded(index, wanted) {
        const n = nodes[index]
        if (n && n.expandable && n.expanded !== wanted)
            toggle(n.key)
    }

    // Ouvre un objet, ou plie/déplie un nœud.
    function activate(index) {
        const n = nodes[index]
        if (!n)
            return
        view.currentIndex = index
        if (n.type === "object")
            root.objectSelected(n.schema, n.name, n.kind)
        else
            toggle(n.key)
    }

    // ------------------------------------------------------------------
    // Affichage
    // ------------------------------------------------------------------
    ListView {
        id: view

        anchors.fill: parent
        clip: true
        model: root.nodes
        boundsBehavior: Flickable.StopAtBounds
        activeFocusOnTab: true
        keyNavigationEnabled: true
        highlightMoveDuration: 0
        spacing: 1

        Keys.onReturnPressed: root.activate(view.currentIndex)
        Keys.onEnterPressed: root.activate(view.currentIndex)
        Keys.onSpacePressed: root.activate(view.currentIndex)
        Keys.onRightPressed: root.setExpanded(view.currentIndex, true)
        Keys.onLeftPressed: root.setExpanded(view.currentIndex, false)

        ScrollBar.vertical: ScrollBar {
            id: vbar
            policy: ScrollBar.AsNeeded
            contentItem: Rectangle {
                implicitWidth: 6
                radius: 3
                color: Qt.alpha(root.theme.textSecondary, vbar.pressed ? 0.6 : 0.35)
            }
        }

        delegate: Rectangle {
            id: row

            required property var modelData
            required property int index

            readonly property bool isObject: modelData.type === "object"
            readonly property bool selected: isObject
                && modelData.schema === root.selectedSchema
                && modelData.name === root.selectedName
                && modelData.kind === root.selectedKind
            readonly property bool keyboardFocus: ListView.isCurrentItem && view.activeFocus
            readonly property color kindTint: modelData.kind === "view" ? root.theme.viewTint
                                                                        : root.theme.tableTint

            width: view.width
            height: 34
            radius: 8
            color: selected ? root.theme.accentSoft
                 : rowHover.hovered ? root.theme.hover
                 : "transparent"
            border.width: keyboardFocus ? 1 : 0
            border.color: root.theme.accent
            Behavior on color { ColorAnimation { duration: 100 } }

            Accessible.role: Accessible.TreeItem
            Accessible.name: modelData.label
            Accessible.selected: selected

            // Barre de sélection
            Rectangle {
                visible: row.selected
                width: 3
                height: 18
                radius: 2
                color: root.theme.accent
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
            }

            Row {
                id: rowContent

                anchors.left: parent.left
                anchors.leftMargin: 10 + row.modelData.depth * 16
                anchors.right: parent.right
                anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6

                // Chevron (vide pour les objets, afin de garder l'alignement)
                Text {
                    width: 12
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignHCenter
                    text: !row.modelData.expandable ? ""
                        : row.modelData.expanded ? "\u25BE" : "\u25B8"
                    color: root.theme.textMuted
                    font.pixelSize: 12
                }

                // Icône du nœud
                Text {
                    width: 18
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignHCenter
                    text: row.modelData.type === "connection" ? "\u26C1"
                        : row.modelData.type === "schema"     ? "\u25A3"
                        : row.modelData.kind === "view"       ? "\u25CE"
                        : "\u25A6"
                    color: row.modelData.type === "object" || row.modelData.type === "group"
                           ? row.kindTint : root.theme.accent
                    font.pixelSize: 14
                }

                Label {
                    id: nodeLabel

                    // Réserve la place du compteur à droite
                    width: Math.max(40, rowContent.width - 12 - 18 - countLabel.width - 18)
                    anchors.verticalCenter: parent.verticalCenter
                    text: row.modelData.label
                    color: row.selected || row.modelData.type !== "object"
                           ? root.theme.textPrimary : root.theme.textSecondary
                    font.family: root.theme.fontFamily
                    font.pixelSize: 13
                    font.weight: row.modelData.type === "connection" ? Font.Bold
                               : row.modelData.type === "object"     ? Font.Normal
                               : Font.DemiBold
                    elide: Text.ElideRight
                }

                // Compteur (nombre d'enfants, ou de relations pour un objet)
                Label {
                    id: countLabel

                    anchors.verticalCenter: parent.verticalCenter
                    text: row.isObject
                          ? (row.modelData.relationCount > 0 ? "\u2194 " + row.modelData.relationCount : "")
                          : String(row.modelData.count)
                    color: root.theme.textMuted
                    font.family: root.theme.fontFamily
                    font.pixelSize: 11
                }
            }

            HoverHandler { id: rowHover; cursorShape: Qt.PointingHandCursor }
            TapHandler {
                onTapped: {
                    view.forceActiveFocus()
                    root.activate(row.index)
                }
            }
        }
    }
}

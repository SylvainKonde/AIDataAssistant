import QtQuick
import ".."

/*
 * AI Data Assistant - Onglet « Relations »
 * (frontend/components/dictionary/RelationsTab.qml)
 *
 * `relationList` : [{ column, refTable, refColumn, constraint }]
 */
DataTable {
    id: root

    property var relationList: []

    rows: relationList
    emptyText: qsTr("Aucune relation (clé étrangère) pour cet objet.")

    columns: [
        { key: "column",     title: qsTr("Colonne source"),      stretch: 1,   kind: "mono" },
        { key: "refTable",   title: qsTr("Table référencée"),    stretch: 1.4, kind: "mono" },
        { key: "refColumn",  title: qsTr("Colonne référencée"),  stretch: 1,   kind: "mono" },
        { key: "constraint", title: qsTr("Contrainte"),          stretch: 1.2, kind: "mono", hideBelow: 560 }
    ]
}

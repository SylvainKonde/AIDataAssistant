import QtQuick
import ".."

/*
 * AI Data Assistant - Onglet « Colonnes »
 * (frontend/components/dictionary/ColumnsTab.qml)
 *
 * `columnList` : [{ name, dataType, nullable, defaultValue, primaryKey, description }]
 */
DataTable {
    id: root

    property var columnList: []

    rows: columnList
    emptyText: qsTr("Cet objet ne contient aucune colonne.")

    columns: [
        { key: "name",         title: qsTr("Nom"),               stretch: 2,  kind: "mono" },
        { key: "dataType",     title: qsTr("Type"),              width: 130,  kind: "mono" },
        { key: "nullable",     title: qsTr("Nullable"),          width: 76,   kind: "check" },
        { key: "defaultValue", title: qsTr("Défaut"),            width: 120,  kind: "mono", hideBelow: 900 },
        { key: "primaryKey",   title: qsTr("Clé"),               width: 48,   kind: "key" },
        { key: "description",  title: qsTr("Description métier"), stretch: 3,               hideBelow: 560 }
    ]
}

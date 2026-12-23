import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import ".."

/*
 * AI Data Assistant - En-tête d'un objet (frontend/components/dictionary/ObjectHeader.qml)
 * Nom, schéma, type d'objet, description métier, date de synchronisation.
 */
ColumnLayout {
    id: root

    property string schema: ""
    property string name: ""
    // "table" ou "view"
    property string kind: "table"
    property string description: ""
    // Date ISO 8601 (ex. « 2026-03-12T08:15:00+00:00 »), ou texte déjà formaté.
    property string syncedAt: ""

    readonly property QtObject theme: QtObject {
        readonly property color textPrimary:   "#EAEEFB"
        readonly property color textSecondary: "#A3AECF"
        readonly property color textMuted:     "#6F7B9E"
        readonly property color accent:        "#7280FF"
        readonly property color tableTint:     "#6D8CFF"
        readonly property color viewTint:      "#9B7BFF"
        readonly property string fontFamily:   Qt.platform.os === "windows" ? "Segoe UI"
                                             : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                             : "Inter"
    }

    function formatDate(value) {
        if (value === "")
            return qsTr("jamais")
        const d = new Date(value)
        return isNaN(d.getTime()) ? value : Qt.formatDateTime(d, "dd/MM/yyyy HH:mm")
    }

    spacing: 8

    RowLayout {
        Layout.fillWidth: true
        spacing: 10

        Label {
            Layout.fillWidth: true
            text: root.name
            color: root.theme.textPrimary
            font.family: root.theme.fontFamily
            font.pixelSize: 22
            font.weight: Font.Bold
            elide: Text.ElideRight
        }
        Tag {
            text: root.kind === "view" ? qsTr("Vue") : qsTr("Table")
            tint: root.kind === "view" ? root.theme.viewTint : root.theme.tableTint
        }
        Tag {
            visible: root.schema !== ""
            text: qsTr("Schéma : %1").arg(root.schema)
            tint: root.theme.textMuted
        }
    }

    Label {
        Layout.fillWidth: true
        text: root.description !== ""
              ? root.description
              : qsTr("Aucune description métier. Ajoutez-en une dans l'onglet Documentation.")
        color: root.description !== "" ? root.theme.textSecondary : root.theme.textMuted
        font.family: root.theme.fontFamily
        font.pixelSize: 13
        font.italic: root.description === ""
        wrapMode: Text.WordWrap
        maximumLineCount: 3
        elide: Text.ElideRight
    }

    Label {
        Layout.fillWidth: true
        text: qsTr("Dernière synchronisation : %1").arg(root.formatDate(root.syncedAt))
        color: root.theme.textMuted
        font.family: root.theme.fontFamily
        font.pixelSize: 12
        elide: Text.ElideRight
    }
}

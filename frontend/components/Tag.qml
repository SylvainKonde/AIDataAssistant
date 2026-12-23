import QtQuick
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Étiquette colorée (frontend/components/Tag.qml)
 * Sert pour les types d'objet, « PK », les compteurs, les statuts...
 */
Rectangle {
    id: root

    property string text: ""
    property color tint: "#6F7B9E"
    // Version réduite (20 px au lieu de 22 px).
    property bool small: false

    readonly property string fontFamily: Qt.platform.os === "windows" ? "Segoe UI"
                                       : Qt.platform.os === "osx"     ? "Helvetica Neue"
                                       : "Inter"

    implicitWidth: tagLabel.implicitWidth + (small ? 12 : 16)
    implicitHeight: small ? 20 : 22
    radius: 6
    color: Qt.alpha(tint, 0.14)

    Label {
        id: tagLabel

        anchors.centerIn: parent
        text: root.text
        color: root.tint
        font.family: root.fontFamily
        font.pixelSize: root.small ? 10 : 11
        font.weight: Font.DemiBold
    }
}

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import QtQuick.Dialogs

// AI Data Assistant - Mise en page, en-tête, pied de page et filigrane.
Popup {
    id: root

    property var bridge: null
    property var draft: null        // copie de travail des réglages
    property string imageKind: ""

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 620
    height: Math.min(680, parent ? parent.height - 40 : 680)
    padding: 20
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape

    palette.windowText: "#EAEEFB"
    palette.text: "#EAEEFB"
    palette.base: "#0E1529"
    palette.button: "#18213D"
    palette.buttonText: "#EAEEFB"
    palette.window: "#131B34"
    palette.mid: "#222C4C"
    palette.dark: "#A3AECF"

    background: Rectangle { radius: 16; color: "#131B34"; border.color: "#222C4C" }

    onAboutToShow: draft = bridge ? JSON.parse(JSON.stringify(bridge.pageSettings)) : null

    function set(group, key, value) {
        const next = JSON.parse(JSON.stringify(draft))
        if (group === "")
            next[key] = value
        else
            next[group][key] = value
        draft = next
    }
    function value(group, key, fallback) {
        if (!draft)
            return fallback
        return group === "" ? draft[key] : draft[group][key]
    }
    function chooseImage(kind) {
        imageKind = kind
        imageDialog.open()
    }

    FileDialog {
        id: imageDialog
        title: qsTr("Choisir une image")
        nameFilters: [qsTr("Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")]
        onAccepted: {
            // L'image est enregistrée aussitôt ; les autres saisies sont gardées.
            if (!root.bridge.setPageImage(root.imageKind, selectedFile.toString()))
                return
            const saved = root.bridge.pageSettings
            if (root.imageKind === "logo")
                root.set("header", "logo", saved.header.logo)
            else {
                root.set("watermark", "image", saved.watermark.image)
                root.set("watermark", "type", "image")
            }
        }
    }

    component Heading: Label {
        color: "#EAEEFB"
        font.pixelSize: 14
        font.weight: Font.DemiBold
        topPadding: 8
    }
    component Field: TextField {
        property string group: ""
        property string key: ""
        Layout.fillWidth: true
        maximumLength: 200
        text: root.value(group, key, "")
        color: "#EAEEFB"
        placeholderTextColor: "#6F7B9E"
        background: Rectangle { radius: 8; color: "#0E1529"; border.color: "#222C4C" }
        onTextEdited: root.set(group, key, text)
    }
    component Number: SpinBox {
        property string group: ""
        property string key: ""
        editable: true
        value: root.value(group, key, from)
        onValueModified: root.set(group, key, value)
    }
    component Choice: AppButton {
        property string group: ""
        property string key: ""
        property string option: ""
        compact: true
        variant: root.value(group, key, "") === option ? "primary" : "secondary"
        onClicked: root.set(group, key, option)
    }

    contentItem: ColumnLayout {
        spacing: 10

        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                width: scroll.availableWidth - 12
                spacing: 8

                Heading { text: qsTr("Page A4") }
                RowLayout {
                    Choice { key: "orientation"; option: "portrait"; label: qsTr("Portrait") }
                    Choice { key: "orientation"; option: "landscape"; label: qsTr("Paysage") }
                }
                GridLayout {
                    columns: 4
                    columnSpacing: 10
                    Label { text: qsTr("Marge haute (mm)") }
                    Number { group: "margins"; key: "top"; from: 5; to: 60 }
                    Label { text: qsTr("basse") }
                    Number { group: "margins"; key: "bottom"; from: 5; to: 60 }
                    Label { text: qsTr("gauche") }
                    Number { group: "margins"; key: "left"; from: 5; to: 60 }
                    Label { text: qsTr("droite") }
                    Number { group: "margins"; key: "right"; from: 5; to: 60 }
                }

                Heading { text: qsTr("En-tête") }
                Field { group: "header"; key: "organisation"; placeholderText: qsTr("Nom de l'organisation") }
                Field { group: "header"; key: "text"; placeholderText: qsTr("Texte d'en-tête") }
                RowLayout {
                    AppButton { compact: true; label: qsTr("Choisir un logo…"); onClicked: root.chooseImage("logo") }
                    AppButton {
                        compact: true
                        label: qsTr("Retirer le logo")
                        enabled: root.value("header", "logo", "") !== ""
                        onClicked: root.set("header", "logo", "")
                    }
                    Label { text: qsTr("Hauteur (mm)") }
                    Number { group: "header"; key: "logoHeight"; from: 6; to: 40 }
                }

                Heading { text: qsTr("Pied de page") }
                Field { group: "footer"; key: "text"; placeholderText: qsTr("Texte de pied de page") }
                CheckBox {
                    text: qsTr("Numéroter les pages")
                    checked: root.value("footer", "pageNumbers", true)
                    onClicked: root.set("footer", "pageNumbers", checked)
                }

                Heading { text: qsTr("Filigrane") }
                RowLayout {
                    Choice { group: "watermark"; key: "type"; option: "none"; label: qsTr("Aucun") }
                    Choice { group: "watermark"; key: "type"; option: "text"; label: qsTr("Texte") }
                    Choice { group: "watermark"; key: "type"; option: "image"; label: qsTr("Image") }
                }
                ColumnLayout {
                    visible: root.value("watermark", "type", "none") !== "none"
                    Layout.fillWidth: true

                    Field {
                        visible: root.value("watermark", "type", "") === "text"
                        group: "watermark"; key: "text"
                        placeholderText: qsTr("Texte du filigrane")
                    }
                    RowLayout {
                        visible: root.value("watermark", "type", "") === "text"
                        Label { text: qsTr("Taille") }
                        Number { group: "watermark"; key: "size"; from: 8; to: 200 }
                        Repeater {
                            model: ["#808080", "#C62828", "#1565C0", "#2E7D32"]
                            delegate: Rectangle {
                                required property string modelData
                                width: 24
                                height: 24
                                radius: 5
                                color: modelData
                                border.width: root.value("watermark", "color", "") === modelData ? 3 : 0
                                border.color: "#EAEEFB"
                                Accessible.role: Accessible.Button
                                Accessible.name: qsTr("Couleur %1").arg(modelData)
                                TapHandler { onTapped: root.set("watermark", "color", modelData) }
                            }
                        }
                    }
                    RowLayout {
                        visible: root.value("watermark", "type", "") === "image"
                        AppButton { compact: true; label: qsTr("Choisir une image…"); onClicked: root.chooseImage("watermark") }
                        Label {
                            text: root.value("watermark", "image", "") !== "" ? qsTr("Image choisie")
                                                                             : qsTr("Aucune image")
                        }
                        Label { text: qsTr("Largeur (%)") }
                        Number { group: "watermark"; key: "scale"; from: 10; to: 100 }
                    }
                    RowLayout {
                        Label { text: qsTr("Opacité (%)") }
                        Number { group: "watermark"; key: "opacity"; from: 3; to: 100 }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 6
                        Choice { group: "watermark"; key: "position"; option: "diagonal"; label: qsTr("Diagonale") }
                        Choice { group: "watermark"; key: "position"; option: "center"; label: qsTr("Centre") }
                        Choice { group: "watermark"; key: "position"; option: "top"; label: qsTr("Haut") }
                        Choice { group: "watermark"; key: "position"; option: "bottom"; label: qsTr("Bas") }
                    }
                }
            }
        }

        RowLayout {
            Item { Layout.fillWidth: true }
            AppButton { label: qsTr("Annuler"); onClicked: root.close() }
            AppButton {
                variant: "primary"
                label: qsTr("Appliquer")
                onClicked: if (root.bridge.setPageSettings(root.draft)) root.close()
            }
        }
    }
}

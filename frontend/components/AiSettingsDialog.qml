import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - Configuration de Gemini
 * (frontend/components/AiSettingsDialog.qml)
 *
 * La clé saisie est transmise une fois par signal puis effacée. Elle n'est
 * jamais renvoyée à QML : seul `hasApiKey` indique qu'elle existe.
 */
Popup {
    id: root

    property bool hasApiKey: false
    property string providerState: "unconfigured"
    property string statusText: ""
    property var models: []
    property string model: ""
    property bool sendResults: false

    signal saveApiKeyRequested(string key)
    signal deleteApiKeyRequested()
    signal testRequested()
    signal modelSelected(string model)
    signal sendResultsToggled(bool enabled)

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 520
    padding: 24
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    onClosed: keyField.clear()

    background: Rectangle {
        radius: 16
        color: "#131B34"
        border.width: 1
        border.color: "#222C4C"
    }

    component Note: Label {
        Layout.fillWidth: true
        color: "#A3AECF"
        font.pixelSize: 12
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
    }

    contentItem: ColumnLayout {
        spacing: 12

        Label {
            text: qsTr("Configurer Google Gemini")
            color: "#EAEEFB"
            font.pixelSize: 18
            font.weight: Font.Bold
        }
        Note {
            text: root.hasApiKey
                  ? qsTr("Une clé est enregistrée dans le coffre du système. Saisissez-en une autre pour la remplacer.")
                  : qsTr("Collez votre clé Google AI Studio. Elle sera conservée dans le coffre du système.")
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            TextField {
                id: keyField
                Layout.fillWidth: true
                implicitHeight: 40
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                placeholderText: qsTr("Clé API")
                placeholderTextColor: "#6F7B9E"
                color: "#EAEEFB"
                leftPadding: 12
                Accessible.name: qsTr("Clé API Gemini")
                background: Rectangle {
                    radius: 10
                    color: "#0E1529"
                    border.width: 1
                    border.color: keyField.activeFocus ? "#7280FF" : "#222C4C"
                }
            }
            AppButton {
                variant: "primary"
                label: qsTr("Enregistrer")
                enabled: keyField.text.trim() !== ""
                onClicked: {
                    root.saveApiKeyRequested(keyField.text)
                    keyField.clear()
                }
            }
        }

        ChoiceField {
            Layout.fillWidth: true
            label: qsTr("Modèle")
            placeholder: root.model !== "" ? root.model
                                           : qsTr("Choisi automatiquement après le test")
            options: (root.models || []).map(function (m) {
                return { key: String(m), label: String(m) }
            })
            currentKey: root.model
            enabled: root.hasApiKey
            onPicked: (key) => root.modelSelected(key)
        }

        CheckBox {
            id: sendBox
            text: qsTr("Envoyer un extrait des résultats à Gemini pour les expliquer")
            checked: root.sendResults
            palette.windowText: "#EAEEFB"
            onClicked: root.sendResultsToggled(checked)
        }
        Note {
            text: qsTr("Au plus 20 lignes. Avec l'offre gratuite, Google peut utiliser les contenus envoyés : n'activez pas cette option sur des données personnelles ou confidentielles. Votre question et la structure de la base sont toujours envoyées.")
        }

        Note {
            visible: root.statusText !== ""
            text: root.statusText
            color: root.providerState === "error" ? "#F2677A" : "#2DD4A7"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            AppButton {
                variant: "danger"
                label: qsTr("Supprimer la clé")
                enabled: root.hasApiKey
                onClicked: root.deleteApiKeyRequested()
            }
            Item { Layout.fillWidth: true }
            AppButton {
                label: qsTr("Tester la connexion")
                busy: root.providerState === "busy"
                enabled: root.hasApiKey
                onClicked: root.testRequested()
            }
            AppButton {
                label: qsTr("Fermer")
                onClicked: root.close()
            }
        }
    }
}

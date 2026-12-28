import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

/*
 * AI Data Assistant - « Ajouter au rapport »
 * Étapes : 0 choix, 1 confirmation, 2 terminé. Aucune requête n'est lancée.
 */
Popup {
    id: root

    property var bridge: null
    property var info: ({ available: false })
    property int step: 0
    property bool useTable: false
    property bool useChart: false
    property bool useAnalysis: false
    property int rowLimit: 100
    property string targetId: ""          // "" = nouveau rapport
    property var chartImage: null
    property bool capturing: false
    property bool confirmed: false
    property var outcome: ({ ok: false, message: "" })
    property string errorText: ""

    readonly property bool chartAvailable: info.hasTable === true && preview.chart.ok
    readonly property bool needsConfirm: (info.sensitive || []).length > 0
    readonly property int insertedRows: Math.min(rowLimit, info.rowCount || 0)
    readonly property bool anySelected: useTable || useChart || useAnalysis

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 700
    height: Math.min(720, parent ? parent.height - 40 : 720)
    padding: 20
    modal: true
    focus: true
    closePolicy: capturing ? Popup.NoAutoClose : Popup.CloseOnEscape
    background: Rectangle { radius: 16; color: "#131B34"; border.color: "#222C4C" }

    palette.windowText: "#EAEEFB"
    palette.text: "#EAEEFB"
    palette.base: "#0E1529"

    function openFor(result, type, x, y, chartShown) {
        info = bridge.captureForReport()
        // Le graphique n'est proposé que pour le résultat affiché, réussi.
        preview.queryResult = info.hasTable === true && result && result.success ? result : null
        preview.chartType = type
        preview.xColumn = x
        preview.yColumn = y
        step = 0
        rowLimit = 100
        targetId = bridge.currentId
        titleField.text = qsTr("Nouveau rapport")
        chartImage = null
        capturing = false
        confirmed = false
        errorText = ""
        useTable = info.hasTable === true
        useChart = chartAvailable && chartShown
        useAnalysis = info.available === true
        open()
    }

    function caption() {
        const kinds = { bar: qsTr("Graphique en barres"), line: qsTr("Graphique linéaire"),
                        pie: qsTr("Diagramme circulaire") }
        let text = kinds[preview.chartType] + " : " + preview.yColumn + qsTr(" par ")
                   + preview.xColumn + qsTr(", sur les %1 lignes reçues.").arg(info.rowCount)
        const warnings = preview.chart.warnings || []
        for (let i = 0; i < warnings.length; ++i)
            text += " " + warnings[i]
        return text
    }

    // La capture se fait tant que le graphique est visible.
    function next() {
        errorText = ""
        if (!anySelected)
            return
        confirmed = false
        chartImage = null
        if (!useChart) {
            step = 1
            return
        }
        capturing = true
        const started = sheet.grabToImage(function (grab) {
            root.capturing = false
            root.chartImage = grab.image
            root.step = 1
        }, Qt.size(sheet.width * 2, sheet.height * 2))
        if (!started) {
            capturing = false
            errorText = qsTr("La capture du graphique a échoué.")
        }
    }

    function confirm() {
        outcome = bridge.insertIntoReport(
            targetId, titleField.text, useTable, rowLimit, useAnalysis,
            useChart ? chartImage : null, useChart ? caption() : "",
            !needsConfirm || confirmed)
        if (outcome.ok)
            step = 2
        else
            errorText = outcome.message
    }

    component Note: Label {
        Layout.fillWidth: true
        color: "#A3AECF"
        font.pixelSize: 12
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
    }
    component Heading: Label {
        color: "#EAEEFB"
        font.pixelSize: 14
        font.weight: Font.DemiBold
    }

    contentItem: ColumnLayout {
        spacing: 10

        Heading {
            font.pixelSize: 18
            text: root.step === 2 ? qsTr("Ajouté au rapport") : qsTr("Ajouter au rapport")
        }

        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.step === 0
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                width: scroll.availableWidth - 12
                spacing: 8

                Heading { text: qsTr("Rapport de destination") }
                ChoiceField {
                    Layout.fillWidth: true
                    options: [{ key: "", label: qsTr("+ Nouveau rapport") }].concat(
                        (root.bridge ? root.bridge.reports : []).map(function (r) {
                            return { key: r.id, label: r.title.replace(/</g, "<\u200B")
                                                      + " (" + r.updated + ")" }
                        }))
                    currentKey: root.targetId
                    onPicked: (key) => root.targetId = key
                }
                TextField {
                    id: titleField
                    visible: root.targetId === ""
                    Layout.fillWidth: true
                    maximumLength: 120
                    color: "#EAEEFB"
                    Accessible.name: qsTr("Titre du nouveau rapport")
                    background: Rectangle { radius: 8; color: "#0E1529"; border.color: "#222C4C" }
                }

                CheckBox {
                    text: qsTr("Question et réponse de l'assistant")
                    enabled: root.info.available === true
                    checked: root.useAnalysis
                    onClicked: root.useAnalysis = checked
                }
                Note {
                    visible: root.info.available === true
                    text: (root.info.question || "") + "\n" + (root.info.answer || "")
                    maximumLineCount: 5
                    elide: Text.ElideRight
                }
                Note {
                    visible: root.info.available === true && root.info.explainsData !== true
                    color: "#F5B544"
                    text: qsTr("Cette réponse présente la requête, elle n'analyse pas les données.")
                }

                CheckBox {
                    text: qsTr("Tableau SQL")
                    enabled: root.info.hasTable === true
                    checked: root.useTable
                    onClicked: root.useTable = checked
                }
                Note {
                    text: root.info.hasTable === true
                          ? qsTr("%1 ligne(s) disponible(s), %2 seront insérée(s). Colonnes : %3")
                              .arg(root.info.rowCount).arg(root.insertedRows)
                              .arg(root.info.columns.join(", "))
                          : qsTr("Aucune ligne disponible (résultat vide ou conversation restaurée).")
                }
                RowLayout {
                    visible: root.useTable
                    Repeater {
                        model: [100, 250, 500]
                        delegate: AppButton {
                            required property int modelData
                            compact: true
                            variant: root.rowLimit === modelData ? "primary" : "secondary"
                            label: qsTr("%1 lignes").arg(modelData)
                            onClicked: root.rowLimit = modelData
                        }
                    }
                }
                Note {
                    visible: root.info.truncated === true
                    color: "#F5B544"
                    text: qsTr("Résultat tronqué à la source : la base contient d'autres lignes.")
                }

                CheckBox {
                    text: qsTr("Graphique")
                    enabled: root.chartAvailable
                    checked: root.useChart
                    onClicked: root.useChart = checked
                }
                Note {
                    visible: !root.chartAvailable
                    text: root.info.hasTable === true ? preview.chart.message
                                                      : qsTr("Aucun résultat à représenter.")
                }
                Rectangle {
                    id: sheet
                    visible: root.chartAvailable
                    Layout.preferredWidth: 630
                    Layout.preferredHeight: 370
                    color: "white"

                    ResultChart {
                        id: preview
                        anchors.fill: parent
                        anchors.margins: 8
                        exportMode: true
                        interactive: false
                    }
                }
            }
        }

        ColumnLayout {
            visible: root.step === 1
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            Heading { text: qsTr("Récapitulatif") }
            Note {
                text: (root.useAnalysis ? "• " + qsTr("Question et réponse") + "\n" : "")
                    + (root.useTable ? "• " + qsTr("Tableau : %1 ligne(s)").arg(root.insertedRows) + "\n" : "")
                    + (root.useChart ? "• " + qsTr("Graphique") + "\n" : "")
                    + qsTr("Destination : ") + (root.targetId === "" ? titleField.text
                                                                     : qsTr("rapport sélectionné"))
            }
            Note {
                visible: root.needsConfirm
                color: "#F5B544"
                text: qsTr("Données potentiellement sensibles : %1. Les rapports sont enregistrés sans chiffrement.")
                      .arg((root.info.sensitive || []).join(", "))
            }
            CheckBox {
                visible: root.needsConfirm
                text: qsTr("J'ai vérifié et je confirme leur insertion")
                checked: root.confirmed
                onClicked: root.confirmed = checked
            }
            Item { Layout.fillHeight: true }
        }

        ColumnLayout {
            visible: root.step === 2
            Layout.fillWidth: true
            Layout.fillHeight: true
            Note { text: (root.outcome.message || "") + "\n" + qsTr("Rapport : ") + (root.outcome.title || "") }
            Item { Layout.fillHeight: true }
        }

        Note { visible: root.errorText !== ""; color: "#F2677A"; text: root.errorText }

        RowLayout {
            AppButton {
                visible: root.step === 2
                label: qsTr("Annuler cette insertion")
                onClicked: {
                    if (root.bridge.undoInsertion())
                        root.close()
                    else
                        root.errorText = qsTr("Annulation impossible : le rapport a changé.")
                }
            }
            Item { Layout.fillWidth: true }
            AppButton {
                label: root.step === 1 ? qsTr("Retour") : root.step === 2 ? qsTr("Fermer") : qsTr("Annuler")
                onClicked: root.step === 1 ? (root.step = 0) : root.close()
            }
            AppButton {
                visible: root.step === 0
                variant: "primary"
                label: qsTr("Continuer")
                busy: root.capturing
                enabled: root.anySelected
                onClicked: root.next()
            }
            AppButton {
                visible: root.step === 1
                variant: "primary"
                label: qsTr("Insérer")
                enabled: !root.needsConfirm || root.confirmed
                onClicked: root.confirm()
            }
        }
    }
}

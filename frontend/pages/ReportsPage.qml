import QtCore
import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "../components"

/*
 * AI Data Assistant - Page « Rapports » (frontend/pages/ReportsPage.qml)
 *
 * La saisie se fait dans le TextArea ; la mise en forme et l'enregistrement
 * sont confiés à `bridge` (ReportBridge).
 */
Rectangle {
    id: root

    property var bridge: null
    property var formatState: ({})
    readonly property bool hasReport: bridge !== null && bridge.currentId !== ""

    color: "#0B1020"

    property string exportTarget: ""

    function showPreview() {
        const url = bridge.preview()
        if (url !== "")
            previewPopup.show(url, bridge.previewPages)
    }

    function exportTo(url, overwrite) {
        exportTarget = url
        const outcome = bridge.exportPdf(url, overwrite)
        if (outcome === "exists")
            overwritePopup.open()
        else if (outcome === "ok")
            donePopup.open()
    }

    ReportPageSettings {
        id: pageSettings
        bridge: root.bridge
    }
    ReportPreview { id: previewPopup }

    FileDialog {
        id: imageDialog
        title: qsTr("Insérer une image")
        nameFilters: [qsTr("Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")]
        onAccepted: {
            root.bridge.insertImage(selectedFile.toString(), editor.cursorPosition)
            editor.forceActiveFocus()
        }
    }
    FileDialog {
        id: exportDialog
        title: qsTr("Exporter en PDF")
        fileMode: FileDialog.SaveFile
        options: FileDialog.DontConfirmOverwrite   // confirmation faite ci-dessous
        nameFilters: [qsTr("PDF (*.pdf)")]
        defaultSuffix: "pdf"
        currentFolder: StandardPaths.writableLocation(StandardPaths.DocumentsLocation)
        onAccepted: root.exportTo(selectedFile.toString(), false)
    }

    component Message: Popup {
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 420
        padding: 22
        modal: true
        focus: true
        background: Rectangle { radius: 16; color: "#131B34"; border.color: "#222C4C" }
    }

    Message {
        id: overwritePopup
        contentItem: ColumnLayout {
            spacing: 14
            Label {
                Layout.fillWidth: true
                text: qsTr("Ce fichier existe déjà. Le remplacer ?")
                color: "#EAEEFB"
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Item { Layout.fillWidth: true }
                AppButton { label: qsTr("Annuler"); onClicked: overwritePopup.close() }
                AppButton {
                    variant: "danger"
                    label: qsTr("Remplacer")
                    onClicked: { overwritePopup.close(); root.exportTo(root.exportTarget, true) }
                }
            }
        }
    }
    Message {
        id: donePopup
        contentItem: ColumnLayout {
            spacing: 14
            Label { text: qsTr("Le PDF a été exporté."); color: "#EAEEFB" }
            AppButton { Layout.alignment: Qt.AlignRight; label: qsTr("Fermer"); onClicked: donePopup.close() }
        }
    }

    function refresh() {
        if (hasReport)
            formatState = bridge.formatState(editor.selectionStart, editor.selectionEnd,
                                             editor.cursorPosition)
    }

    function run(name, value) {
        if (!hasReport)
            return
        bridge.format(name, value, editor.selectionStart, editor.selectionEnd,
                      editor.cursorPosition)
        editor.forceActiveFocus()
        refresh()
    }

    // Enregistre et conserve le contenu avant la destruction de la page.
    Component.onDestruction: if (bridge) bridge.detach()
    Component.onCompleted: {
        titleField.text = bridge ? bridge.title : ""
        refresh()
    }

    Connections {
        target: root.bridge
        function onContentLoaded() {
            titleField.text = root.bridge.title
            editor.cursorPosition = 0
            Qt.callLater(root.refresh)
        }
        function onContentEdited() { Qt.callLater(root.refresh) }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 16

        ReportList {
            Layout.preferredWidth: 236
            Layout.fillHeight: true
            reports: root.bridge ? root.bridge.reports : []
            currentId: root.bridge ? root.bridge.currentId : ""
            onNewRequested: if (root.bridge.newReport()) titleField.forceActiveFocus()
            onOpenRequested: (reportId) => root.bridge.openReport(reportId)
            onDeleteRequested: (reportId) => root.bridge.deleteReport(reportId)
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 10

                TextField {
                    id: titleField
                    Layout.fillWidth: true
                    implicitHeight: 40
                    enabled: root.hasReport
                    maximumLength: 120
                    placeholderText: qsTr("Titre du rapport")
                    placeholderTextColor: "#6F7B9E"
                    color: "#EAEEFB"
                    font.pixelSize: 18
                    Accessible.name: qsTr("Titre du rapport")
                    onTextEdited: root.bridge.setTitle(text)
                    background: Rectangle {
                        radius: 10
                        color: "#0E1529"
                        border.color: titleField.activeFocus ? "#7280FF" : "#222C4C"
                    }
                }
                AppButton {
                    label: qsTr("Enregistrer")
                    enabled: root.hasReport
                    onClicked: root.bridge.saveNow()
                }
                AppButton {
                    label: qsTr("Mise en page")
                    enabled: root.hasReport
                    onClicked: pageSettings.open()
                }
                AppButton {
                    label: qsTr("Aperçu")
                    enabled: root.hasReport
                    onClicked: root.showPreview()
                }
                AppButton {
                    variant: "primary"
                    label: qsTr("Exporter PDF")
                    enabled: root.hasReport
                    onClicked: {
                        const name = root.bridge.title.replace(/[\\/:*?"<>|]/g, "_").trim() || "rapport"
                        exportDialog.selectedFile = exportDialog.currentFolder + "/"
                                + encodeURIComponent(name) + ".pdf"
                        exportDialog.open()
                    }
                }
            }

            ReportToolbar {
                Layout.fillWidth: true
                enabled: root.hasReport
                current: root.formatState
                canUndo: editor.canUndo
                canRedo: editor.canRedo
                onAction: (name, value) => root.run(name, value)
                onCommand: (name) => {
                    if (name === "image") {
                        imageDialog.open()
                        return
                    }
                    editor[name]()
                    editor.forceActiveFocus()
                }
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true

                // Feuille blanche : les rapports sont destinés au papier.
                ScrollView {
                    id: paper

                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    readonly property real sheetWidth: root.bridge ? root.bridge.pageWidth : 794
                    width: Math.min(parent.width, sheetWidth)
                    contentWidth: sheetWidth
                    visible: root.hasReport
                    clip: true
                    background: Rectangle { color: "#FFFFFF"; radius: 6 }

                    TextArea {
                        id: editor
                        objectName: "reportEditor"

                        textFormat: TextEdit.RichText
                        wrapMode: TextArea.Wrap
                        persistentSelection: true
                        selectByMouse: true
                        color: "#111111"
                        selectionColor: "#7280FF"
                        selectedTextColor: "white"
                        font.family: "Segoe UI"
                        font.pointSize: 11
                        width: paper.sheetWidth
                        topPadding: 36
                        bottomPadding: 36
                        leftPadding: root.bridge ? root.bridge.marginLeft : 76
                        rightPadding: root.bridge ? root.bridge.marginRight : 76
                        background: null
                        // Le menu par défaut collerait sans filtrage.
                        ContextMenu.menu: null
                        Accessible.name: qsTr("Contenu du rapport")

                        Component.onCompleted: if (root.bridge) root.bridge.attach(textDocument)
                        onCursorPositionChanged: {
                            // Seule une position choisie par l'utilisateur est retenue.
                            if (activeFocus && root.bridge)
                                root.bridge.rememberCursor(cursorPosition)
                            Qt.callLater(root.refresh)
                        }
                        onSelectionStartChanged: Qt.callLater(root.refresh)
                        onSelectionEndChanged: Qt.callLater(root.refresh)

                        Keys.onPressed: (event) => {
                            const control = event.modifiers & Qt.ControlModifier
                            let action = ""
                            if (event.matches(StandardKey.Paste)) action = "paste"
                            else if (control && event.key === Qt.Key_B) action = "bold"
                            else if (control && event.key === Qt.Key_I) action = "italic"
                            else if (control && event.key === Qt.Key_U) action = "underline"
                            if (action !== "") {
                                root.run(action, "")
                                event.accepted = true
                            } else if (control && event.key === Qt.Key_S) {
                                root.bridge.saveNow()
                                event.accepted = true
                            } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                                       && !(event.modifiers & Qt.ShiftModifier)
                                       && selectionStart === selectionEnd) {
                                event.accepted = root.bridge.handleReturn(cursorPosition)
                            }
                        }
                    }
                }

                StateView {
                    anchors.fill: parent
                    visible: !root.hasReport
                    iconText: "\u2263"
                    title: qsTr("Aucun rapport ouvert")
                    message: qsTr("Créez un rapport ou choisissez-en un dans la liste.")
                }
            }

            Label {
                Layout.fillWidth: true
                readonly property bool failed: root.bridge !== null && root.bridge.errorMessage !== ""
                text: !root.bridge ? ""
                    : failed ? root.bridge.errorMessage
                    : !root.hasReport ? ""
                    : root.bridge.status === "dirty" ? qsTr("Modifications non enregistrées…")
                    : qsTr("Enregistré")
                textFormat: Text.PlainText
                color: failed ? "#F2677A" : "#6F7B9E"
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }
        }
    }
}

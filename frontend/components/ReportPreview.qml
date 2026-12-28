import QtQuick
import QtQuick.Layouts
import QtQuick.Pdf
import QtQuick.Controls.Basic

// AI Data Assistant - Aperçu : affiche le PDF réellement généré.
Popup {
    id: root

    property int pages: 0
    property int page: 0
    property real zoom: 1.0

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: parent ? parent.width - 60 : 900
    height: parent ? parent.height - 40 : 700
    padding: 16
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { radius: 16; color: "#131B34"; border.color: "#222C4C" }

    function show(url, count) {
        pdfDocument.source = url
        pages = count
        page = 0
        open()
    }
    function go(target) {
        page = Math.max(0, Math.min(pages - 1, target))
        view.contentY = 0
    }

    PdfDocument { id: pdfDocument }

    contentItem: ColumnLayout {
        spacing: 10

        RowLayout {
            spacing: 8
            AppButton { compact: true; label: "\u25C0"; enabled: root.page > 0; onClicked: root.go(root.page - 1) }
            Label {
                text: qsTr("Page %1 / %2").arg(root.page + 1).arg(root.pages)
                color: "#EAEEFB"
            }
            AppButton { compact: true; label: "\u25B6"; enabled: root.page < root.pages - 1; onClicked: root.go(root.page + 1) }
            Item { Layout.preferredWidth: 20 }
            AppButton { compact: true; label: "\u2212"; enabled: root.zoom > 0.4; onClicked: root.zoom = Math.max(0.4, root.zoom - 0.2) }
            Label { text: Math.round(root.zoom * 100) + " %"; color: "#EAEEFB" }
            AppButton { compact: true; label: "+"; enabled: root.zoom < 2.4; onClicked: root.zoom = Math.min(2.4, root.zoom + 0.2) }
            Item { Layout.fillWidth: true }
            AppButton { compact: true; label: qsTr("Fermer"); onClicked: root.close() }
        }

        Flickable {
            id: view
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: Math.max(width, sheet.width)
            contentHeight: Math.max(height, sheet.height)
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            ScrollBar.horizontal: ScrollBar {}

            Rectangle {
                id: sheet

                readonly property size points: pdfDocument.status === PdfDocument.Ready
                                               ? pdfDocument.pagePointSize(root.page) : Qt.size(595, 842)

                x: Math.max(0, (view.width - width) / 2)
                width: points.width * 96 / 72 * root.zoom
                height: points.height * 96 / 72 * root.zoom
                color: "white"

                PdfPageImage {
                    objectName: "previewPage"
                    anchors.fill: parent
                    document: pdfDocument
                    currentFrame: root.page
                    sourceSize.width: Math.round(sheet.width)
                    fillMode: Image.PreserveAspectFit
                }
            }
        }
    }
}

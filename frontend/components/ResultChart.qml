import QtQuick
import QtQuick.Layouts
import QtQuick.Shapes
import QtQuick.Controls.Basic
import "ChartData.js" as ChartData

/*
 * AI Data Assistant - Graphiques des résultats SQL
 * (frontend/components/ResultChart.qml)
 *
 * Lit uniquement `queryResult`. Les textes issus des données sont en PlainText.
 */
Flickable {
    id: root

    property var queryResult: null

    property string chartType: "bar"    // "bar" | "line" | "pie"
    property string xColumn: ""
    property string yColumn: ""
    property string columnSignature: ""
    property string detail: ""
    // Rendu pour le papier : sans commandes, couleurs sur fond blanc.
    property bool exportMode: false

    readonly property var columns: ChartData.columnNames(queryResult)
    readonly property var chart: ChartData.build(queryResult, chartType, xColumn, yColumn)
    readonly property var colors: ["#7280FF", "#2DD4A7", "#F5B544", "#F2677A",
                                   "#9B7BFF", "#4CC3F1", "#E58BD0", "#A3AECF"]

    clip: true
    contentWidth: width
    contentHeight: Math.max(height, body.implicitHeight)
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar {}

    // Les axes ne sont recalculés que si les colonnes changent.
    function syncAxes() {
        const names = ChartData.columnNames(queryResult)
        detail = ""
        if (names.length === 0)
            return
        const signature = JSON.stringify(names)
        const axes = ChartData.defaultAxes(queryResult)
        if (signature !== columnSignature) {
            columnSignature = signature
            xColumn = axes.x
            yColumn = axes.y
        } else if (yColumn === "") {
            xColumn = axes.x
            yColumn = axes.y
        }
    }
    onQueryResultChanged: syncAxes()
    onChartTypeChanged: detail = ""
    Component.onCompleted: syncAxes()

    function format(value) {
        if (value !== 0 && Math.abs(value) < 0.01)
            return String(Number(value.toPrecision(3)))
        return Number(value).toLocaleString(Qt.locale("fr_FR"), "f",
                                            Number.isInteger(value) ? 0 : 2)
    }

    function options(names) {
        return names.map(function (n) {
            return { key: n, label: n.replace(/</g, "<\u200B") }
        })
    }

    ColumnLayout {
        id: body

        width: root.width
        height: root.contentHeight
        spacing: 8

        Flow {
            visible: !root.exportMode
            Layout.fillWidth: true
            spacing: 6

            Repeater {
                model: [{ key: "bar", label: qsTr("Graphique en barres") },
                        { key: "line", label: qsTr("Graphique linéaire") },
                        { key: "pie", label: qsTr("Diagramme circulaire") }]
                delegate: AppButton {
                    required property var modelData
                    compact: true
                    variant: root.chartType === modelData.key ? "primary" : "ghost"
                    label: modelData.label
                    onClicked: root.chartType = modelData.key
                }
            }
        }

        RowLayout {
            visible: !root.exportMode
            Layout.fillWidth: true
            spacing: 10

            ChoiceField {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                fieldHeight: 34
                label: root.chartType === "pie" ? qsTr("Catégories") : qsTr("Axe horizontal")
                options: root.options(root.columns)
                currentKey: root.xColumn
                onPicked: (key) => { root.detail = ""; root.xColumn = key }
            }
            ChoiceField {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                fieldHeight: 34
                label: qsTr("Valeurs (colonnes numériques)")
                options: root.options(ChartData.numericColumns(root.queryResult))
                currentKey: root.yColumn
                onPicked: (key) => { root.detail = ""; root.yColumn = key }
            }
        }

        Repeater {
            model: root.exportMode ? [] : root.chart.warnings
            delegate: Label {
                required property var modelData
                Layout.fillWidth: true
                text: "\u26A0  " + modelData
                textFormat: Text.PlainText
                color: "#F5B544"
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }
        }

        Item {
            id: area

            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 180
            Layout.preferredHeight: 180

            Label {
                anchors.centerIn: parent
                width: parent.width - 32
                visible: !root.chart.ok
                text: root.chart.message
                textFormat: Text.PlainText
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                color: "#A3AECF"
                font.pixelSize: 13
                Accessible.name: text
            }

            // ---------- Barres et lignes ----------
            Item {
                id: cartesian

                anchors.fill: parent
                visible: root.chart.ok && root.chartType !== "pie"

                readonly property var points: visible ? root.chart.points : []
                readonly property var values: points.filter(p => p.value !== null)
                                                    .map(p => p.value)
                // Les barres partent toujours de zéro.
                readonly property real low: values.length === 0 ? 0
                    : root.chartType === "bar" ? Math.min(0, Math.min(...values))
                                               : Math.min(...values)
                readonly property real high: {
                    if (values.length === 0)
                        return 1
                    const top = root.chartType === "bar" ? Math.max(0, Math.max(...values))
                                                         : Math.max(...values)
                    return top > low ? top : low + 1
                }
                readonly property int axisWidth: 72
                readonly property real plotHeight: Math.max(40, height - (tilted ? 96 : 36))
                // Sur papier, rien ne défile : les étiquettes serrées sont inclinées.
                readonly property bool tilted: root.exportMode
                    && (width - axisWidth) / Math.max(1, points.length) < 60

                function yOf(value) {
                    return 8 + (high - value) / (high - low) * (plotHeight - 8)
                }

                Repeater {
                    model: 5
                    delegate: Item {
                        required property int index
                        readonly property real value: cartesian.low
                            + (cartesian.high - cartesian.low) * index / 4
                        y: cartesian.yOf(value)
                        width: cartesian.width

                        Label {
                            width: cartesian.axisWidth - 8
                            anchors.verticalCenter: parent.top
                            horizontalAlignment: Text.AlignRight
                            text: root.format(parent.value)
                            color: root.exportMode ? "#444444" : "#6F7B9E"
                            font.pixelSize: 11
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            x: cartesian.axisWidth
                            width: parent.width - x
                            height: 1
                            color: root.exportMode ? "#DDDDDD" : "#222C4C"
                        }
                    }
                }

                Flickable {
                    id: scroller

                    x: cartesian.axisWidth
                    width: parent.width - x
                    height: parent.height
                    clip: !root.exportMode
                    contentWidth: plot.width
                    contentHeight: height
                    flickableDirection: Flickable.HorizontalFlick
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.horizontal: ScrollBar {}

                    Item {
                        id: plot

                        readonly property int count: cartesian.points.length
                        readonly property real slot: root.exportMode
                            ? scroller.width / Math.max(1, count)
                            : Math.max(root.chartType === "bar" ? 44 : 10,
                                       scroller.width / Math.max(1, count))
                        readonly property int labelStep:
                            Math.max(1, Math.ceil((cartesian.tilted ? 16 : 60) / slot))

                        width: slot * count
                        height: scroller.height

                        // Ligne interrompue à chaque NULL.
                        readonly property string linePath: {
                            let path = "", open = false
                            for (let i = 0; i < cartesian.points.length; ++i) {
                                const v = cartesian.points[i].value
                                if (v === null) {
                                    open = false
                                    continue
                                }
                                path += (open ? " L " : " M ") + (i + 0.5) * slot + " "
                                        + cartesian.yOf(v)
                                open = true
                            }
                            return path
                        }

                        Shape {
                            anchors.fill: parent
                            visible: root.chartType === "line"
                            ShapePath {
                                strokeColor: "#7280FF"
                                strokeWidth: 2
                                fillColor: "transparent"
                                PathSvg { path: plot.linePath || "M 0 0" }
                            }
                        }

                        Repeater {
                            model: cartesian.points
                            delegate: Item {
                                id: point

                                required property var modelData
                                required property int index
                                readonly property bool empty: modelData.value === null

                                x: index * plot.slot
                                width: plot.slot
                                height: plot.height

                                Rectangle {
                                    visible: root.chartType === "bar" && !point.empty
                                    x: plot.slot * 0.18
                                    width: plot.slot * 0.64
                                    y: point.empty ? 0 : cartesian.yOf(Math.max(0, point.modelData.value))
                                    height: point.empty ? 0 : Math.abs(
                                        cartesian.yOf(point.modelData.value) - cartesian.yOf(0))
                                    radius: 3
                                    color: pointHover.hovered ? "#8D98FF" : "#7280FF"
                                }
                                Rectangle {
                                    visible: root.chartType === "line" && !point.empty
                                    width: pointHover.hovered ? 9 : 6
                                    height: width
                                    radius: width / 2
                                    x: (plot.slot - width) / 2
                                    y: point.empty ? 0 : cartesian.yOf(point.modelData.value) - height / 2
                                    color: root.exportMode ? "#1A237E" : "#EAEEFB"
                                }
                                Label {
                                    visible: root.chartType === "bar" && point.empty
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    y: cartesian.plotHeight - height - 2
                                    text: "NULL"
                                    color: root.exportMode ? "#444444" : "#6F7B9E"
                                    font.pixelSize: 10
                                }
                                Label {
                                    visible: point.index % plot.labelStep === 0
                                    y: cartesian.plotHeight + 6
                                    width: cartesian.tilted ? 100 : plot.slot * plot.labelStep - 4
                                    x: cartesian.tilted ? plot.slot / 2 - width : 2
                                    transformOrigin: Item.TopRight
                                    rotation: cartesian.tilted ? -45 : 0
                                    horizontalAlignment: cartesian.tilted ? Text.AlignRight
                                        : plot.labelStep === 1 ? Text.AlignHCenter : Text.AlignLeft
                                    text: point.modelData.label
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    color: root.exportMode ? "#222222" : "#A3AECF"
                                    font.pixelSize: 11
                                }
                                HoverHandler {
                                    id: pointHover
                                    onHoveredChanged: if (hovered)
                                        root.detail = point.modelData.label + " : " + point.modelData.raw
                                }
                            }
                        }
                    }
                }
            }

            // ---------- Circulaire ----------
            RowLayout {
                id: pie

                anchors.fill: parent
                visible: root.chart.ok && root.chartType === "pie"
                spacing: 16

                readonly property var slices: {
                    if (!visible)
                        return []
                    let start = -90
                    return root.chart.points.map(function (p, i) {
                        const sweep = 360 * p.value / root.chart.total
                        const slice = { label: p.label, raw: p.raw, start: start, sweep: sweep,
                                        color: root.colors[i % root.colors.length],
                                        percent: 100 * p.value / root.chart.total }
                        start += sweep
                        return slice
                    })
                }

                Item {
                    id: disc

                    Layout.preferredWidth: Math.min(area.height, area.width * 0.5)
                    Layout.preferredHeight: Layout.preferredWidth
                    readonly property real radius: width / 2 - 4

                    Repeater {
                        model: pie.slices
                        delegate: Shape {
                            required property var modelData
                            anchors.fill: parent
                            preferredRendererType: Shape.CurveRenderer

                            ShapePath {
                                fillColor: modelData.color
                                strokeColor: root.exportMode ? "#FFFFFF" : "#131B34"
                                strokeWidth: 1.5
                                startX: disc.width / 2
                                startY: disc.height / 2
                                PathAngleArc {
                                    moveToStart: false
                                    centerX: disc.width / 2
                                    centerY: disc.height / 2
                                    radiusX: disc.radius
                                    radiusY: disc.radius
                                    startAngle: modelData.start
                                    sweepAngle: modelData.sweep
                                }
                                PathLine { x: disc.width / 2; y: disc.height / 2 }
                            }
                        }
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4

                    Repeater {
                        model: pie.slices
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 8

                            Rectangle { width: 10; height: 10; radius: 3; color: modelData.color }
                            Label {
                                Layout.fillWidth: true
                                text: modelData.label
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                color: root.exportMode ? "#111111" : "#EAEEFB"
                                font.pixelSize: 12
                            }
                            Label {
                                text: modelData.raw + "  (" + root.format(
                                          Math.round(modelData.percent * 10) / 10) + " %)"
                                textFormat: Text.PlainText
                                color: root.exportMode ? "#333333" : "#A3AECF"
                                font.pixelSize: 12
                            }
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: qsTr("Proportions calculées sur les %1 lignes du résultat.")
                              .arg(pie.slices.length)
                        color: root.exportMode ? "#555555" : "#6F7B9E"
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }

        Label {
            Layout.fillWidth: true
            visible: !root.exportMode && root.chart.ok && root.chartType !== "pie"
            text: root.detail !== "" ? root.detail : qsTr("Survolez un point pour lire sa valeur exacte.")
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: "#6F7B9E"
            font.pixelSize: 12
        }
    }
}

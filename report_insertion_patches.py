# Modifications des fichiers existants : (marqueur, [(ancien, nouveau)])
PATCHES = {}

PATCHES["backend/ai/assistant_bridge.py"] = ("report_snapshot", [
("from __future__ import annotations\n\nimport logging\n",
 "from __future__ import annotations\n\nimport copy\nimport logging\n"),
('''        self._conversation_id = ""
        self._notice = ""
''', '''        self._conversation_id = ""
        self._notice = ""
        self._exchange: dict[str, Any] | None = None
'''),
('''    providerState = Property(str, _state''', '''    hasExchange = Property(bool, lambda s: s._exchange is not None, notify=conversationChanged)

    def report_snapshot(self) -> dict[str, Any] | None:
        """Copie du dernier échange réussi, pour l'éditeur de rapports."""
        return copy.deepcopy(self._exchange)

    def _remember_exchange(self, question: str, answer: str, sql: str,
                           result: dict | None, executed: str, explains: bool) -> None:
        self._exchange = {
            "question": question, "answer": answer, "sql": sql,
            "result": copy.deepcopy(result), "executedAt": executed,
            "connectionName": self._connection_names().get(self._connection_id, ""),
            "explainsData": explains,
        }

    providerState = Property(str, _state'''),
('''                         sql=outcome.sql, error=outcome.error, summary=result)
''', '''                         sql=outcome.sql, error=outcome.error, summary=result)
            if kind == "answer":
                self._remember_exchange(
                    question, outcome.message, outcome.sql, result,
                    datetime.now().strftime("%d/%m/%Y %H:%M"),
                    bool(outcome.stored_message) and outcome.stored_message != outcome.message)
'''),
('''        self._notice = notice
        self._notify()
''', '''        self._notice = notice
        # Conversation restaurée : texte seulement, les lignes n'existent plus.
        asked = ""
        for message in data["messages"]:
            if message["role"] == "user":
                asked = message["content"]
            elif message["kind"] == "answer":
                self._remember_exchange(asked, message["content"], message["sql"], None,
                                        self._local(message["createdAt"]), False)
        self._notify()
'''),
])

PATCHES["backend/reports/report_bridge.py"] = ("insertIntoReport", [
('''import logging
import os
''', '''import copy
import logging
import os
'''),
('''from PySide6.QtGui import QImage
''', '''from PySide6.QtGui import QImage, QTextDocument
'''),
('''from backend.reports.image_loader import ImageError, load_image
''', '''from backend.reports.image_loader import ImageError, encode_png, load_image
'''),
('''from backend.reports.page_renderer import RenderError, render_pdf
''', '''from backend.reports.page_renderer import RenderError, render_pdf
from backend.reports.report_insertion import ROW_LIMITS, insert_exchange, sensitive_columns
'''),
('''        self._preview_pages = 0
''', '''        self._preview_pages = 0
        self._source = lambda: None            # fournit le dernier échange
        self._captured: dict[str, Any] | None = None
        self._cursors: dict[str, int] = {}     # dernier curseur par rapport
        self._undo_insert: tuple[str, str, str] | None = None
'''),
('''    def shutdown(self) -> None:
''', '''    # ------------------------------------------------------------------
    # Insertion des résultats de l'assistant
    # ------------------------------------------------------------------
    def set_source(self, source: Any) -> None:
        self._source = source

    @Slot(int)
    def rememberCursor(self, position: int) -> None:
        if self._current:
            self._cursors[self._current] = position

    @Slot(result="QVariantMap")
    def captureForReport(self) -> dict[str, Any]:
        """Fige le dernier échange ; les lignes restent côté Python."""
        self._captured = self._source()
        snapshot = self._captured
        if not snapshot:
            return {"available": False}
        result = snapshot.get("result") or {}
        columns = list(result.get("columns") or [])
        rows = result.get("rows") or []
        return {
            "available": True,
            "question": snapshot["question"],
            "answer": snapshot["answer"],
            "explainsData": bool(snapshot.get("explainsData")),
            "executedAt": snapshot.get("executedAt", ""),
            "connectionName": snapshot.get("connectionName", ""),
            "hasTable": bool(columns and rows),
            "columns": columns,
            "rowCount": len(rows),
            "truncated": bool(result.get("truncated")),
            "sensitive": sensitive_columns(columns, rows),
        }

    @Slot(str, str, bool, int, bool, "QVariant", str, bool, result="QVariantMap")
    def insertIntoReport(self, report_id: str, new_title: str, table: bool, row_limit: int,
                         analysis: bool, chart_image: Any, chart_caption: str,
                         confirmed: bool) -> dict[str, Any]:
        """report_id vide : nouveau rapport. Retourne { ok, message, title }."""
        def refuse(message: str) -> dict[str, Any]:
            return {"ok": False, "message": message, "title": ""}

        snapshot = self._captured
        if not snapshot:
            return refuse("Aucun échange à insérer.")
        result = snapshot.get("result") or {}
        image = chart_image if isinstance(chart_image, QImage) and not chart_image.isNull() \\
            else None
        if chart_image is not None and image is None:
            return refuse("La capture du graphique a échoué.")
        if table and not (result.get("columns") and result.get("rows")):
            return refuse("Aucun tableau n'est disponible.")
        if image is not None and not result.get("rows"):
            return refuse("Aucun graphique n'est disponible.")
        if not (table or analysis or image is not None):
            return refuse("Sélectionnez au moins un élément.")
        if row_limit not in ROW_LIMITS:
            return refuse("Limite de lignes non prise en charge.")
        if not confirmed and sensitive_columns(list(result.get("columns") or []),
                                               result.get("rows") or []):
            return refuse("Confirmez l'insertion de données potentiellement sensibles.")
        if not self._available or not self.saveNow():
            return refuse("Le rapport en cours ne peut pas être enregistré.")

        created = ""
        try:
            if not report_id:
                created = report_id = self._repository.create(new_title or "Nouveau rapport")
            report = self._repository.get(report_id)
            if report is None:
                return refuse("Ce rapport n'existe plus.")
            previous = report["content"]

            chart = None
            if image is not None:
                data = encode_png(image)
                asset = self._repository.add_asset(report_id, "graphique.png", "image/png", data)
                chart = {"name": "asset:" + asset, "image": image,
                         "caption": chart_caption or "Graphique des résultats"}

            images = {}
            for asset_id, data in self._repository.get_assets(report_id).items():
                images["asset:" + asset_id] = QImage.fromData(data)
            page = normalize(self._repository.get_settings(report_id))

            # Document de travail indépendant de toute page affichée.
            worker = DocumentController()
            document = QTextDocument(worker)
            worker.attach(document)
            worker.load(previous, images)
            position = self._cursors.get(report_id, document.characterCount() - 1)
            end = insert_exchange(
                document, position, snapshot, table=table, row_limit=row_limit,
                analysis=analysis, chart=chart, content_width=content_width_px(page))
            content = worker.html()
            worker.detach()

            self._repository.update(report_id, report["title"], content)
            self._reports = self._repository.list_reports()
        except (ReportError, ImageError, OSError) as exc:
            if created:
                try:
                    self._repository.delete(created)
                except ReportError:
                    pass
            return refuse(str(exc))

        self._cursors[report_id] = end
        self._undo_insert = (report_id, previous, content)
        title = report["title"]
        self._current = ""  # force le rechargement du document modifié
        self._show(report_id, title, content)
        self.reportsChanged.emit()
        return {"ok": True, "message": "Éléments insérés et enregistrés.", "title": title}

    @Slot(result=bool)
    def undoInsertion(self) -> bool:
        """Possible tant que le rapport n'a pas été modifié depuis."""
        if not self._undo_insert or not self.saveNow():
            return False
        report_id, previous, inserted = self._undo_insert
        try:
            report = self._repository.get(report_id)
            if report is None or report["content"] != inserted:
                return False
            self._repository.update(report_id, report["title"], previous)
            self._reports = self._repository.list_reports()
        except ReportError as exc:
            self._fail(str(exc))
            return False
        self._undo_insert = None
        self._cursors.pop(report_id, None)
        self._current = ""
        self._show(report_id, report["title"], previous)
        self.reportsChanged.emit()
        return True

    def shutdown(self) -> None:
'''),
])

PATCHES["backend/reports/image_loader.py"] = ("def encode_png", [
('''def load_image(path''', '''def encode_png(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ImageError("L'image n'a pas pu être convertie.")
    return bytes(data)


def load_image(path'''),
])

PATCHES["frontend/components/ResultChart.qml"] = ("exportMode", [
('''    property string detail: ""
''', '''    property string detail: ""
    // Rendu pour le papier : sans commandes, couleurs sur fond blanc.
    property bool exportMode: false
'''),
('''        Flow {
            Layout.fillWidth: true
            spacing: 6
''', '''        Flow {
            visible: !root.exportMode
            Layout.fillWidth: true
            spacing: 6
'''),
('''        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            ChoiceField {''', '''        RowLayout {
            visible: !root.exportMode
            Layout.fillWidth: true
            spacing: 10

            ChoiceField {'''),
('''            model: root.chart.warnings
''', '''            model: root.exportMode ? [] : root.chart.warnings
'''),
('''                readonly property real plotHeight: Math.max(40, height - 36)
''', '''                readonly property real plotHeight: Math.max(40, height - (tilted ? 96 : 36))
                // Sur papier, rien ne défile : les étiquettes serrées sont inclinées.
                readonly property bool tilted: root.exportMode
                    && (width - axisWidth) / Math.max(1, points.length) < 60
'''),
('''                            color: "#6F7B9E"
                            font.pixelSize: 11
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            x: cartesian.axisWidth
                            width: parent.width - x
                            height: 1
                            color: "#222C4C"''', '''                            color: root.exportMode ? "#444444" : "#6F7B9E"
                            font.pixelSize: 11
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            x: cartesian.axisWidth
                            width: parent.width - x
                            height: 1
                            color: root.exportMode ? "#DDDDDD" : "#222C4C"'''),
('''                    clip: true
                    contentWidth: plot.width''', '''                    clip: !root.exportMode
                    contentWidth: plot.width'''),
('''                        readonly property real slot: Math.max(root.chartType === "bar" ? 44 : 10,
                                                              scroller.width / Math.max(1, count))
                        readonly property int labelStep: Math.max(1, Math.ceil(60 / slot))''', '''                        readonly property real slot: root.exportMode
                            ? scroller.width / Math.max(1, count)
                            : Math.max(root.chartType === "bar" ? 44 : 10,
                                       scroller.width / Math.max(1, count))
                        readonly property int labelStep:
                            Math.max(1, Math.ceil((cartesian.tilted ? 16 : 60) / slot))'''),
('''                                    color: "#EAEEFB"
                                }
                                Label {
                                    visible: root.chartType === "bar" && point.empty''', '''                                    color: root.exportMode ? "#1A237E" : "#EAEEFB"
                                }
                                Label {
                                    visible: root.chartType === "bar" && point.empty'''),
('''                                    color: "#6F7B9E"
                                    font.pixelSize: 10''', '''                                    color: root.exportMode ? "#444444" : "#6F7B9E"
                                    font.pixelSize: 10'''),
('''                                    width: plot.slot * plot.labelStep - 4
                                    x: 2
                                    horizontalAlignment: plot.labelStep === 1 ? Text.AlignHCenter
                                                                              : Text.AlignLeft''', '''                                    width: cartesian.tilted ? 100 : plot.slot * plot.labelStep - 4
                                    x: cartesian.tilted ? plot.slot / 2 - width : 2
                                    transformOrigin: Item.TopRight
                                    rotation: cartesian.tilted ? -45 : 0
                                    horizontalAlignment: cartesian.tilted ? Text.AlignRight
                                        : plot.labelStep === 1 ? Text.AlignHCenter : Text.AlignLeft'''),
('''                                    color: "#A3AECF"
                                    font.pixelSize: 11
                                }''', '''                                    color: root.exportMode ? "#222222" : "#A3AECF"
                                    font.pixelSize: 11
                                }'''),
('''                                strokeColor: "#131B34"''', '''                                strokeColor: root.exportMode ? "#FFFFFF" : "#131B34"'''),
('''                                color: "#EAEEFB"
                                font.pixelSize: 12''', '''                                color: root.exportMode ? "#111111" : "#EAEEFB"
                                font.pixelSize: 12'''),
('''                                color: "#A3AECF"
                                font.pixelSize: 12''', '''                                color: root.exportMode ? "#333333" : "#A3AECF"
                                font.pixelSize: 12'''),
('''                        color: "#6F7B9E"
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap''', '''                        color: root.exportMode ? "#555555" : "#6F7B9E"
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap'''),
('''            visible: root.chart.ok && root.chartType !== "pie"
            text: root.detail''', '''            visible: !root.exportMode && root.chart.ok && root.chartType !== "pie"
            text: root.detail'''),
])

PATCHES["frontend/pages/AssistantPage.qml"] = ("ReportInsertDialog", [
('''    property alias draft: input.text
''', '''    property alias draft: input.text

    // Insertion dans un rapport (`reports` : ReportBridge).
    property var reports: null
    property bool hasExchange: false
'''),
('''    component Panel: Rectangle {''', '''    ReportInsertDialog {
        id: insertDialog
        bridge: root.reports
    }

    component Panel: Rectangle {'''),
('''                                    label: qsTr("Graphique")
                                    onClicked: root.showChart = true
                                }
''', '''                                    label: qsTr("Graphique")
                                    onClicked: root.showChart = true
                                }
                                Item { Layout.fillWidth: true }
                                AppButton {
                                    compact: true
                                    label: qsTr("Ajouter au rapport")
                                    enabled: root.reports !== null && root.hasExchange
                                             && !root.processing
                                    onClicked: insertDialog.openFor(
                                        root.queryResult, resultChart.chartType,
                                        resultChart.xColumn, resultChart.yColumn, root.showChart)
                                }
'''),
('''                            RowLayout {
                                spacing: 6

                                AppButton {''', '''                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6

                                AppButton {'''),
('''                                ResultChart {
                                    anchors.fill: parent
''', '''                                ResultChart {
                                    id: resultChart
                                    anchors.fill: parent
'''),
])

PATCHES["frontend/pages/ReportsPage.qml"] = ("rememberCursor", [
('''                        onCursorPositionChanged: Qt.callLater(root.refresh)
''', '''                        onCursorPositionChanged: {
                            // Seule une position choisie par l'utilisateur est retenue.
                            if (activeFocus && root.bridge)
                                root.bridge.rememberCursor(cursorPosition)
                            Qt.callLater(root.refresh)
                        }
'''),
])

PATCHES["frontend/main.qml"] = ("reports: reportBridge", [
('''            restoredNotice: assistantBridge.restoredNotice
''', '''            restoredNotice: assistantBridge.restoredNotice
            reports: reportBridge
            hasExchange: assistantBridge.hasExchange
'''),
])

PATCHES["main.py"] = ("set_source", [
('''    reports = ReportBridge()
''', '''    reports = ReportBridge()
    reports.set_source(assistant.report_snapshot)
'''),
])

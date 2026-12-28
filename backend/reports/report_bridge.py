"""
AI Data Assistant - Pont QML de l'éditeur de rapports (« reportBridge »).

Enregistrement automatique : 2 s après la dernière modification, et au plus
tard toutes les 15 s en cas de saisie continue. Rien n'est écrit si le contenu
n'a pas changé. Un changement de rapport est refusé si l'enregistrement échoue.
"""

from __future__ import annotations

import copy
import logging
import os
import re
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtQuick import QQuickTextDocument  # enregistre le type pour PySide

from backend.reports.document_controller import DocumentController
from backend.reports.image_loader import ImageError, encode_png, load_image
from backend.reports.page_layout import content_width_px, normalize, page_size_px, px
from backend.reports.page_renderer import RenderError, render_pdf
from backend.reports.report_insertion import ROW_LIMITS, insert_exchange, sensitive_columns
from backend.reports.report_repository import ReportError, ReportRepository, clean_title

logger = logging.getLogger(__name__)

AUTOSAVE_DELAY_MS = 2_000
AUTOSAVE_MAX_SECONDS = 15


class ReportBridge(QObject):
    reportsChanged = Signal()
    currentChanged = Signal()
    statusChanged = Signal()
    contentLoaded = Signal()
    contentEdited = Signal()
    settingsChanged = Signal()

    def __init__(self, repository: ReportRepository | None = None,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._repository = repository or ReportRepository()
        self._controller = DocumentController(self)
        # La référence Python doit rester vivante, sinon le document est perdu.
        self._quick: QQuickTextDocument | None = None
        self._reports: list[dict[str, str]] = []
        self._current = ""
        self._title = ""
        self._content = ""            # contenu quand aucun éditeur n'est attaché
        self._saved = ("", "")
        self._dirty = False
        self._dirty_since = 0.0
        self._status = "saved"
        self._error = ""
        self._available = True
        self._page = normalize({})
        self._preview_dir = ""
        self._preview_count = 0
        self._preview_pages = 0
        self._source = lambda: None            # fournit le dernier échange
        self._captured: dict[str, Any] | None = None
        self._cursors: dict[str, int] = {}     # dernier curseur par rapport
        self._undo_insert: tuple[str, str, str] | None = None

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(AUTOSAVE_DELAY_MS)
        self._timer.timeout.connect(self.saveNow)

        try:
            self._repository.initialize()
            self._reports = self._repository.list_reports()
        except ReportError as exc:
            self._available = False
            self._fail(str(exc))

    # ------------------------------------------------------------------
    # Propriétés
    # ------------------------------------------------------------------
    @staticmethod
    def _local(iso: str) -> str:
        return datetime.fromisoformat(iso).astimezone().strftime("%d/%m/%Y %H:%M")

    def _report_list(self) -> list[dict[str, str]]:
        return [{"id": r["id"], "title": r["title"], "created": self._local(r["created_at"]),
                 "updated": self._local(r["updated_at"])} for r in self._reports]

    reports = Property("QVariantList", _report_list, notify=reportsChanged)
    currentId = Property(str, lambda s: s._current, notify=currentChanged)
    title = Property(str, lambda s: s._title, notify=currentChanged)
    status = Property(str, lambda s: s._status, notify=statusChanged)
    errorMessage = Property(str, lambda s: s._error, notify=statusChanged)

    pageSettings = Property("QVariantMap", lambda s: s._page, notify=settingsChanged)
    pageWidth = Property(float, lambda s: page_size_px(s._page)[0], notify=settingsChanged)
    marginLeft = Property(float, lambda s: px(s._page["margins"]["left"]),
                          notify=settingsChanged)
    marginRight = Property(float, lambda s: px(s._page["margins"]["right"]),
                           notify=settingsChanged)
    previewPages = Property(int, lambda s: s._preview_pages, notify=statusChanged)

    def _set_status(self, status: str, error: str = "") -> None:
        if (status, error) != (self._status, self._error):
            self._status, self._error = status, error
            self.statusChanged.emit()

    def _fail(self, message: str) -> None:
        self._set_status("error", message)

    # ------------------------------------------------------------------
    # Éditeur
    # ------------------------------------------------------------------
    @Slot(QObject)
    def attach(self, quick_document: QObject) -> None:
        self._quick = quick_document
        self._controller.attach(quick_document.textDocument())
        self._load_editor()
        self._controller.document.contentsChanged.connect(self._on_edited)
        self.contentLoaded.emit()

    @Slot()
    def detach(self) -> None:
        """La page va être détruite : le contenu est conservé puis enregistré."""
        if self._controller.document is None:
            return
        self._content = self._controller.html()
        try:
            self._controller.document.contentsChanged.disconnect(self._on_edited)
        except (RuntimeError, TypeError):
            pass
        self._controller.detach()
        self._quick = None
        self.saveNow()

    def _on_edited(self) -> None:
        if not self._controller.loading and self._current:
            self._mark_dirty()
            self.contentEdited.emit()

    def _mark_dirty(self) -> None:
        now = time.monotonic()
        if not self._dirty:
            self._dirty, self._dirty_since = True, now
        self._set_status("dirty", self._error)
        if now - self._dirty_since >= AUTOSAVE_MAX_SECONDS:
            QTimer.singleShot(0, self.saveNow)
        else:
            self._timer.start()

    @Slot(str)
    def setTitle(self, title: str) -> None:
        if self._current and title != self._title:
            self._title = title
            self._mark_dirty()

    @Slot(result=bool)
    def saveNow(self) -> bool:
        """Vrai s'il ne reste rien à enregistrer."""
        self._timer.stop()
        if not self._current or not self._dirty:
            return True
        if self._controller.document is not None:
            self._content = self._controller.html()
        snapshot = (clean_title(self._title), self._content)
        if snapshot != self._saved:
            try:
                self._repository.update(self._current, *snapshot)
                self._reports = self._repository.list_reports()
            except ReportError as exc:
                self._fail(str(exc))
                self._timer.start()  # nouvel essai ; le contenu reste en mémoire
                return False
            self._saved = snapshot
            self.reportsChanged.emit()
        self._dirty = False
        self._set_status("saved")
        return True

    # ------------------------------------------------------------------
    # Rapports
    # ------------------------------------------------------------------
    def _show(self, report_id: str, title: str, content: str) -> None:
        self._timer.stop()
        self._current, self._title, self._content = report_id, title, content
        self._saved = (title, content)
        self._dirty = False
        self._page = normalize({})
        if report_id:
            try:
                self._page = normalize(self._repository.get_settings(report_id))
                self._repository.delete_unused_assets(report_id, self._used_assets())
            except ReportError as exc:
                logger.warning("Réglages du rapport illisibles : %s", exc)
        self.settingsChanged.emit()
        if self._controller.document is not None:
            self._load_editor()
        self._set_status("saved")
        self.currentChanged.emit()
        self.contentLoaded.emit()

    @Slot(result=bool)
    def newReport(self) -> bool:
        if not self._available or not self.saveNow():
            return False
        try:
            report_id = self._repository.create("Nouveau rapport")
            self._reports = self._repository.list_reports()
        except ReportError as exc:
            self._fail(str(exc))
            return False
        self.reportsChanged.emit()
        self._show(report_id, "Nouveau rapport", "")
        return True

    @Slot(str, result=bool)
    def openReport(self, report_id: str) -> bool:
        if report_id == self._current:
            return True
        if not self.saveNow():
            return False
        try:
            report = self._repository.get(report_id)
        except ReportError as exc:
            self._fail(str(exc))
            return False
        if report is None:
            self._fail("Ce rapport n'existe plus.")
            return False
        self._show(report_id, report["title"], report["content"])
        return True

    @Slot(str)
    def deleteReport(self, report_id: str) -> None:
        if report_id != self._current and not self.saveNow():
            return
        try:
            self._repository.delete(report_id)
            self._reports = self._repository.list_reports()
        except ReportError as exc:
            self._fail(str(exc))
            return
        if report_id == self._current:
            self._show("", "", "")
        self.reportsChanged.emit()

    # ------------------------------------------------------------------
    # Mise en forme
    # ------------------------------------------------------------------
    @Slot(str, "QVariant", int, int, int)
    def format(self, action: str, value: Any, start: int, end: int, position: int) -> None:
        if self._controller.document is None or not self._current:
            return
        try:
            self._controller.apply(action, value, start, end, position)
        except ValueError as exc:
            self._set_status(self._status, str(exc))
            return
        self._set_status("dirty" if self._dirty else "saved")

    @Slot(int, result=bool)
    def handleReturn(self, position: int) -> bool:
        return bool(self._current) and self._controller.document is not None \
            and self._controller.handle_return(position)

    @Slot(int, int, int, result="QVariantMap")
    def formatState(self, start: int, end: int, position: int) -> dict[str, Any]:
        return self._controller.state(start, end, position)

    # ------------------------------------------------------------------
    # Images et mise en page
    # ------------------------------------------------------------------
    def _used_assets(self) -> set[str]:
        used = set(re.findall(r"asset:([0-9a-f]{32})", self._content))
        used.update(filter(None, (self._page["header"]["logo"],
                                  self._page["watermark"]["image"])))
        return used

    def _images(self) -> dict[str, QImage]:
        images = {}
        if self._current:
            for asset_id, data in self._repository.get_assets(self._current).items():
                image = QImage.fromData(data)
                if not image.isNull():
                    images["asset:" + asset_id] = image
        return images

    def _load_editor(self) -> None:
        self._controller.content_width = content_width_px(self._page)
        try:
            images = self._images()
        except ReportError as exc:
            images = {}
            self._fail(str(exc))
        self._controller.load(self._content, images)

    @staticmethod
    def _local_path(url: str) -> str:
        parsed = QUrl(url)
        return parsed.toLocalFile() if parsed.isLocalFile() else url

    def _store_image(self, url: str) -> tuple[str, QImage]:
        name, mime_type, data, image = load_image(self._local_path(url))
        return self._repository.add_asset(self._current, name, mime_type, data), image

    @Slot(str, int, result=bool)
    def insertImage(self, url: str, position: int) -> bool:
        if not self._current or self._controller.document is None:
            return False
        try:
            asset_id, image = self._store_image(url)
        except (ImageError, ReportError) as exc:
            self._set_status(self._status, str(exc))
            return False
        self._controller.register_image("asset:" + asset_id, image)
        self._controller.insert_image("asset:" + asset_id, position)
        return True

    @Slot("QVariantMap", result=bool)
    def setPageSettings(self, settings: dict[str, Any]) -> bool:
        if not self._current:
            return False
        page = normalize(settings)
        try:
            self._repository.save_settings(self._current, page)
            self._reports = self._repository.list_reports()
        except ReportError as exc:
            self._fail(str(exc))
            return False
        self._page = page
        self._controller.content_width = content_width_px(page)
        self.settingsChanged.emit()
        self.reportsChanged.emit()
        return True

    @Slot(str, str, result=bool)
    def setPageImage(self, kind: str, url: str) -> bool:
        """kind : « logo » ou « watermark »."""
        if not self._current or kind not in ("logo", "watermark"):
            return False
        try:
            asset_id, _ = self._store_image(url)
        except (ImageError, ReportError) as exc:
            self._set_status(self._status, str(exc))
            return False
        page = normalize(self._page)
        if kind == "logo":
            page["header"]["logo"] = asset_id
        else:
            page["watermark"].update(type="image", image=asset_id)
        return self.setPageSettings(page)

    # ------------------------------------------------------------------
    # Aperçu et export
    # ------------------------------------------------------------------
    def _render(self, path: str) -> int:
        if self._controller.document is not None:
            self._content = self._controller.html()
        return render_pdf(path, self._content, self._images(), self._page,
                          clean_title(self._title))

    @Slot(result=str)
    def preview(self) -> str:
        """URL d'un PDF temporaire, ou chaîne vide en cas d'échec."""
        if not self._current or not self.saveNow():
            return ""
        try:
            if not self._preview_dir:
                self._preview_dir = tempfile.mkdtemp(prefix="aida-apercu-")
            self._remove_previews()
            self._preview_count += 1
            path = Path(self._preview_dir) / f"apercu-{self._preview_count}.pdf"
            self._preview_pages = self._render(str(path))
        except (RenderError, ReportError, OSError) as exc:
            self._set_status(self._status, str(exc))
            return ""
        self._set_status("saved")
        self.statusChanged.emit()
        return QUrl.fromLocalFile(str(path)).toString()

    def _remove_previews(self) -> None:
        for file in Path(self._preview_dir).glob("*.pdf"):
            try:
                file.unlink()
            except OSError:  # encore ouvert par l'aperçu (Windows)
                pass

    @Slot(str, bool, result=str)
    def exportPdf(self, url: str, overwrite: bool) -> str:
        """Retourne « ok », « exists » ou « error »."""
        if not self._current or not self.saveNow():
            return "error"
        target = Path(self._local_path(url))
        if target.suffix.lower() != ".pdf":
            target = target.with_name(target.name + ".pdf")
        if target.exists() and not overwrite:
            return "exists"
        temporary = ""
        try:
            handle, temporary = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
            os.close(handle)
            self._render(temporary)
            if overwrite:
                os.replace(temporary, target)
            else:
                # « x » échoue si le fichier est apparu entre-temps.
                with open(target, "xb") as output, open(temporary, "rb") as source:
                    shutil.copyfileobj(source, output)
        except FileExistsError:
            return "exists"
        except (RenderError, ReportError, OSError) as exc:
            message = str(exc) if not isinstance(exc, OSError) else \
                "Impossible d'écrire ce fichier. Vérifiez qu'il n'est pas ouvert."
            self._set_status(self._status, message)
            return "error"
        finally:
            if temporary and os.path.exists(temporary):
                os.remove(temporary)
        self._set_status("saved")
        return "ok"

    # ------------------------------------------------------------------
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
        image = chart_image if isinstance(chart_image, QImage) and not chart_image.isNull() \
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
        if not self.saveNow():
            logger.error("Fermeture avec un rapport non enregistré.")
        if self._preview_dir:
            shutil.rmtree(self._preview_dir, ignore_errors=True)

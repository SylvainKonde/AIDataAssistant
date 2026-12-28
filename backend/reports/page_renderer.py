"""
AI Data Assistant - Rendu PDF paginé (page_renderer.py)

Un seul moteur pour l'aperçu et l'export : ce que montre l'aperçu est le PDF.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (
    QAbstractTextDocumentLayout, QColor, QFont, QFontMetricsF, QImage, QPageLayout,
    QPageSize, QPainter, QPalette, QPdfWriter, QPen, QTextCursor, QTextDocument,
)

from backend.reports.document_controller import BODY_FAMILY, BODY_SIZE
from backend.reports.page_layout import DPI, page_size_px, px

MAX_PAGES = 500


class RenderError(Exception):
    pass


def _fit_images(document: QTextDocument, images: Mapping[str, QImage],
                width: float, height: float) -> None:
    """Aucune image ne doit dépasser la zone imprimable."""
    fragments = []
    block = document.begin()
    while block.isValid():
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.charFormat().isImageFormat():
                fragments.append((fragment.position(), fragment.length(),
                                  fragment.charFormat().toImageFormat()))
            iterator += 1
        block = block.next()
    for position, length, fmt in fragments:
        image = images.get(fmt.name())
        if image is None:
            continue
        w = fmt.width() or image.width()
        h = fmt.height() or w * image.height() / image.width()
        ratio = min(1.0, width / w, height * 0.95 / h)
        if ratio < 1.0:
            fmt.setWidth(w * ratio)
            fmt.setHeight(h * ratio)
            cursor = QTextCursor(document)
            cursor.setPosition(position)
            cursor.setPosition(position + length, QTextCursor.KeepAnchor)
            cursor.setCharFormat(fmt)


def _watermark(painter: QPainter, mark: dict, images: Mapping[str, QImage],
               page: QSizeF, body: QRectF) -> None:
    image = images.get("asset:" + mark["image"]) if mark["type"] == "image" else None
    if not ((mark["type"] == "text" and mark["text"]) or image is not None):
        return
    painter.save()
    painter.setOpacity(mark["opacity"] / 100)
    y = {"top": body.top() + body.height() * 0.12,
         "bottom": body.bottom() - body.height() * 0.12}.get(mark["position"], page.height() / 2)
    painter.translate(page.width() / 2, y)
    if mark["position"] == "diagonal":
        painter.rotate(-math.degrees(math.atan2(page.height(), page.width())))
    if image is not None:
        w = body.width() * mark["scale"] / 100
        h = w * image.height() / image.width()
        if h > body.height() * 0.8:
            w, h = w * body.height() * 0.8 / h, body.height() * 0.8
        painter.drawImage(QRectF(-w / 2, -h / 2, w, h), image)
    else:
        font = QFont(BODY_FAMILY, mark["size"], QFont.Bold)
        painter.setFont(font)
        painter.setPen(QColor(mark["color"]))
        metrics = QFontMetricsF(font, painter.device())
        # Réduit le texte qui sortirait de la page.
        limit = math.hypot(page.width(), page.height()) * 0.8 \
            if mark["position"] == "diagonal" else body.width()
        length = metrics.horizontalAdvance(mark["text"])
        if length > limit:
            painter.scale(limit / length, limit / length)
        painter.drawText(QRectF(-length, -metrics.height() / 2, 2 * length, metrics.height()),
                         Qt.AlignCenter | Qt.TextDontClip, mark["text"])
    painter.restore()


def _line(painter: QPainter, text: str, rect: QRectF, size: int, bold: bool,
          align: Qt.AlignmentFlag) -> None:
    font = QFont(BODY_FAMILY, size, QFont.Bold if bold else QFont.Normal)
    painter.setFont(font)
    painter.setPen(QColor("#333333"))
    metrics = QFontMetricsF(font, painter.device())
    painter.drawText(rect, align | Qt.AlignVCenter,
                     metrics.elidedText(text, Qt.ElideRight, rect.width()))


def render_pdf(path: str | Path, html: str, images: Mapping[str, QImage],
               settings: dict, title: str) -> int:
    """Écrit le PDF et retourne le nombre de pages. `settings` doit être normalisé."""
    writer = QPdfWriter(str(path))
    writer.setResolution(DPI)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageOrientation(QPageLayout.Landscape if settings["orientation"] == "landscape"
                              else QPageLayout.Portrait)
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    writer.setTitle(title)
    writer.setCreator("AI Data Assistant")

    page = QSizeF(*page_size_px(settings))
    margins = {k: px(v) for k, v in settings["margins"].items()}
    header, footer = settings["header"], settings["footer"]
    logo = images.get("asset:" + header["logo"]) if header["logo"] else None
    has_header = bool(logo is not None or header["organisation"] or header["text"])
    header_height = px(max(header["logoHeight"] if logo is not None else 0, 11) + 5) \
        if has_header else 0
    footer_height = px(10) if footer["text"] or footer["pageNumbers"] else 0

    body = QRectF(margins["left"], margins["top"] + header_height,
                  page.width() - margins["left"] - margins["right"],
                  page.height() - margins["top"] - margins["bottom"]
                  - header_height - footer_height)
    if body.width() < 100 or body.height() < 100:
        raise RenderError("Les marges ne laissent pas assez de place au contenu.")

    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(QFont(BODY_FAMILY, BODY_SIZE))
    document.documentLayout().setPaintDevice(writer)
    for name, image in images.items():
        document.addResource(QTextDocument.ImageResource, QUrl(name), image)
    document.setHtml(html)
    document.setDocumentMargin(0)
    _fit_images(document, images, body.width(), body.height())
    document.setPageSize(body.size())
    pages = max(1, document.pageCount())
    if pages > MAX_PAGES:
        raise RenderError(f"Le rapport dépasse {MAX_PAGES} pages.")

    painter = QPainter()
    if not painter.begin(writer):
        raise RenderError("Impossible d'écrire le fichier PDF.")
    try:
        for index in range(pages):
            if index:
                writer.newPage()
            _watermark(painter, settings["watermark"], images, page, body)

            if has_header:
                top, x = margins["top"], margins["left"]
                if logo is not None:
                    h = px(header["logoHeight"])
                    w = min(h * logo.width() / logo.height(), body.width() * 0.4)
                    h = w * logo.height() / logo.width()
                    painter.drawImage(QRectF(x, top, w, h), logo)
                    x += w + px(4)
                width = margins["left"] + body.width() - x
                _line(painter, header["organisation"], QRectF(x, top, width, px(6)),
                      11, True, Qt.AlignRight)
                _line(painter, header["text"], QRectF(x, top + px(6), width, px(5)),
                      9, False, Qt.AlignRight)
                y = top + header_height - px(2.5)
                painter.setPen(QPen(QColor("#999999"), 0.8))
                painter.drawLine(int(body.left()), int(y), int(body.right()), int(y))

            if footer_height:
                top = body.bottom() + px(4)
                _line(painter, footer["text"],
                      QRectF(body.left(), top, body.width() * 0.75, px(6)), 9, False, Qt.AlignLeft)
                if footer["pageNumbers"]:
                    _line(painter, f"Page {index + 1} / {pages}",
                          QRectF(body.left() + body.width() * 0.75, top,
                                 body.width() * 0.25, px(6)), 9, False, Qt.AlignRight)

            painter.save()
            painter.translate(body.left(), body.top() - index * body.height())
            clip = QRectF(0, index * body.height(), body.width(), body.height())
            painter.setClipRect(clip)
            context = QAbstractTextDocumentLayout.PaintContext()
            context.clip = clip
            palette = context.palette
            palette.setColor(QPalette.Text, QColor("#111111"))
            context.palette = palette
            document.documentLayout().draw(painter, context)
            painter.restore()
    finally:
        painter.end()
    return pages

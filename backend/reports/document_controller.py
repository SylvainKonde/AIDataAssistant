"""
AI Data Assistant - Mise en forme d'un QTextDocument (document_controller.py)

Toutes les modifications passent par QTextCursor : elles rejoignent donc la
pile d'annulation du document, celle qu'utilise aussi l'éditeur QML.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextDocumentFragment,
    QTextFormat,
    QTextFrameFormat,
    QTextImageFormat,
    QTextLength,
    QTextListFormat,
    QTextTableFormat,
)

BODY_FAMILY = "Segoe UI"
BODY_SIZE = 11
_HEADING_SIZES = {0: BODY_SIZE, 1: 20, 2: 15}
_ALIGNMENTS = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter,
               "right": Qt.AlignRight, "justify": Qt.AlignJustify}
_LISTS = {"bullet": QTextListFormat.ListDisc, "number": QTextListFormat.ListDecimal}


class DocumentController(QObject):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.document: QTextDocument | None = None
        # Format choisi sans sélection : appliqué au prochain texte saisi.
        self._pending: QTextCharFormat | None = None
        self._pending_at = -1
        self.loading = False
        self.content_width = 642.0
        self._images: dict[str, QImage] = {}

    # ------------------------------------------------------------------
    # Cycle de vie
    # ------------------------------------------------------------------
    def attach(self, document: QTextDocument) -> None:
        self.document = document
        document.setDefaultFont(QFont(BODY_FAMILY, BODY_SIZE))
        document.contentsChange.connect(self._on_contents_change)

    def detach(self) -> None:
        if self.document is not None:
            try:
                self.document.contentsChange.disconnect(self._on_contents_change)
            except (RuntimeError, TypeError):
                pass
        self.document = None
        self._pending = None

    def load(self, html: str, images: dict[str, QImage] | None = None) -> None:
        """Remplace le contenu et vide l'historique d'annulation."""
        self.loading = True
        try:
            self._pending = None
            self.document.setUndoRedoEnabled(False)
            self.document.clear()
            self._images = {}
            for name, image in (images or {}).items():
                self.register_image(name, image)
            if html:
                self.document.setHtml(html)
            self.document.setUndoRedoEnabled(True)
        finally:
            self.loading = False

    def html(self) -> str:
        return self.document.toHtml() if self.document.characterCount() > 1 else ""

    # ------------------------------------------------------------------
    # Caractères
    # ------------------------------------------------------------------
    def _cursor(self, start: int, end: int) -> QTextCursor:
        last = self.document.characterCount() - 1
        cursor = QTextCursor(self.document)
        cursor.setPosition(max(0, min(start, last)))
        cursor.setPosition(max(0, min(end, last)), QTextCursor.KeepAnchor)
        return cursor

    def _format_at(self, start: int, end: int) -> QTextCharFormat:
        """Format du premier caractère sélectionné, sinon celui du curseur."""
        if self._pending is not None and start == end == self._pending_at:
            base = self._cursor(start, start).charFormat()
            base.merge(self._pending)
            return base
        position = start + 1 if end > start else start
        return self._cursor(position, position).charFormat()

    def _merge(self, fmt: QTextCharFormat, start: int, end: int, position: int) -> None:
        if start == end:
            text = self.document.toPlainText()
            inside = (0 < position < len(text)
                      and text[position - 1].isalnum() and text[position].isalnum())
            if not inside:
                if self._pending is None or self._pending_at != position:
                    self._pending, self._pending_at = QTextCharFormat(), position
                self._pending.merge(fmt)
                return
        cursor = self._cursor(start, end)
        if start == end:
            cursor = self._cursor(position, position)
            cursor.select(QTextCursor.WordUnderCursor)
        cursor.mergeCharFormat(fmt)

    def _on_contents_change(self, position: int, removed: int, added: int) -> None:
        if self.loading or self._pending is None:
            return
        fmt, at = self._pending, self._pending_at
        self._pending = None
        if position == at and added > removed:
            # Différé : le document ne doit pas être modifié pendant ce signal.
            QTimer.singleShot(0, self, lambda: self._apply_typed(fmt, at, added - removed))

    def _apply_typed(self, fmt: QTextCharFormat, start: int, length: int) -> None:
        if self.document is None:
            return
        cursor = self._cursor(start, start + length)
        cursor.joinPreviousEditBlock()
        cursor.mergeCharFormat(fmt)
        cursor.endEditBlock()

    # ------------------------------------------------------------------
    # Paragraphes, listes, tableaux
    # ------------------------------------------------------------------
    def _heading(self, level: int, start: int, end: int) -> None:
        cursor = self._cursor(start, end)
        first = self.document.findBlock(cursor.selectionStart())
        last = self.document.findBlock(cursor.selectionEnd())
        cursor.setPosition(first.position())
        cursor.setPosition(last.position() + last.length() - 1, QTextCursor.KeepAnchor)

        block = QTextBlockFormat()
        block.setHeadingLevel(level)
        block.setTopMargin(10 if level else 0)
        block.setBottomMargin(6 if level else 0)
        chars = QTextCharFormat()
        chars.setFontPointSize(_HEADING_SIZES[level])
        chars.setFontWeight(QFont.Bold if level else QFont.Normal)

        cursor.beginEditBlock()
        cursor.mergeBlockFormat(block)
        cursor.mergeCharFormat(chars)
        cursor.mergeBlockCharFormat(chars)
        cursor.endEditBlock()
        if first.length() == 1 and first == last:  # paragraphe vide
            self._pending, self._pending_at = chars, first.position()

    def _toggle_list(self, style: QTextListFormat.Style, start: int, end: int) -> None:
        cursor = self._cursor(start, end)
        first = self.document.findBlock(cursor.selectionStart())
        current = first.textList()
        cursor.beginEditBlock()
        if current is not None and current.format().style() == style:
            block = first
            while block.isValid() and block.position() <= cursor.selectionEnd():
                if block.textList() is not None:
                    self._leave_list(block.position())
                block = block.next()
        else:
            fmt = QTextListFormat()
            fmt.setStyle(style)
            cursor.createList(fmt)
        cursor.endEditBlock()

    def _leave_list(self, position: int) -> None:
        cursor = self._cursor(position, position)
        block = cursor.block()
        block.textList().remove(block)
        fmt = cursor.blockFormat()
        fmt.setIndent(0)
        cursor.setBlockFormat(fmt)

    def handle_return(self, position: int) -> bool:
        """Entrée après un titre, ou sur une puce vide. Vrai si traité."""
        cursor = self._cursor(position, position)
        block = cursor.block()
        if block.textList() is not None and block.length() == 1:
            self._leave_list(position)
            return True
        if block.blockFormat().headingLevel() and cursor.atBlockEnd():
            paragraph = QTextBlockFormat()
            chars = QTextCharFormat()
            chars.setFontPointSize(BODY_SIZE)
            chars.setFontWeight(QFont.Normal)
            cursor.insertBlock(paragraph, chars)
            self._pending, self._pending_at = chars, cursor.position()
            return True
        return False

    def _insert_table(self, rows: int, columns: int, position: int) -> None:
        cursor = self._cursor(position, position)
        if cursor.currentTable() is not None:
            raise ValueError("Un tableau ne peut pas être inséré dans un autre.")
        fmt = QTextTableFormat()
        fmt.setBorder(1)
        fmt.setBorderBrush(QBrush(QColor("#888888")))
        fmt.setBorderStyle(QTextFrameFormat.BorderStyle_Solid)
        fmt.setBorderCollapse(True)
        fmt.setCellPadding(5)
        fmt.setCellSpacing(0)
        fmt.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        fmt.setColumnWidthConstraints(
            [QTextLength(QTextLength.PercentageLength, 100 / columns)] * columns)
        cursor.beginEditBlock()
        # Après le paragraphe courant, pour ne jamais couper une phrase.
        cursor.movePosition(QTextCursor.EndOfBlock)
        if cursor.block().length() > 1:
            body = QTextCharFormat()
            body.setFontPointSize(BODY_SIZE)
            body.setFontWeight(QFont.Normal)
            cursor.insertBlock(QTextBlockFormat(), body)
        cursor.insertTable(max(1, min(rows, 50)), max(1, min(columns, 10)), fmt)
        cursor.endEditBlock()

    def _table_action(self, action: str, position: int) -> None:
        cursor = self._cursor(position, position)
        table = cursor.currentTable()
        if table is None:
            raise ValueError("Placez le curseur dans un tableau.")
        cell = table.cellAt(cursor)
        if action == "addRow":
            table.insertRows(cell.row() + 1, 1)
        elif action == "addColumn":
            table.insertColumns(cell.column() + 1, 1)
        elif action == "removeRow":
            table.removeRows(cell.row(), 1)
        elif action == "removeColumn":
            table.removeColumns(cell.column(), 1)

    # ------------------------------------------------------------------
    # Images
    # ------------------------------------------------------------------
    def register_image(self, name: str, image: QImage) -> None:
        self._images[name] = image
        self.document.addResource(QTextDocument.ImageResource, QUrl(name), image)

    def _image_format(self, name: str, width: float) -> QTextImageFormat:
        image = self._images[name]
        fmt = QTextImageFormat()
        fmt.setName(name)
        fmt.setWidth(round(width))
        fmt.setHeight(round(width * image.height() / image.width()))
        return fmt

    def insert_image(self, name: str, position: int) -> None:
        """Insère l'image dans son propre paragraphe."""
        cursor = self._cursor(position, position)
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.EndOfBlock)
        if cursor.block().length() > 1:
            body = QTextCharFormat()
            body.setFontPointSize(BODY_SIZE)
            body.setFontWeight(QFont.Normal)
            cursor.insertBlock(QTextBlockFormat(), body)
        limit = self.content_width
        if cursor.currentTable() is not None:
            limit /= cursor.currentTable().columns()
        cursor.insertImage(self._image_format(name, min(self._images[name].width(), limit)))
        cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
        cursor.endEditBlock()

    def _image_at(self, start: int, end: int, position: int) -> tuple[int, str]:
        """Image sélectionnée ou voisine du curseur : (position, nom) ou (-1, '')."""
        candidates = [start] if end - start == 1 else [position, position - 1]
        for index in candidates:
            if 0 <= index < self.document.characterCount() - 1:
                fmt = self._cursor(index + 1, index + 1).charFormat()
                if (fmt.isImageFormat() and self.document.characterAt(index) == "\ufffc"):
                    return index, fmt.toImageFormat().name()
        return -1, ""

    def _resize_image(self, percent: int, start: int, end: int, position: int) -> None:
        index, name = self._image_at(start, end, position)
        if name not in self._images:
            raise ValueError("Placez le curseur à côté d'une image.")
        cursor = self._cursor(index, index + 1)
        width = self.content_width * max(10, min(percent, 100)) / 100
        cursor.setCharFormat(self._image_format(name, width))

    # ------------------------------------------------------------------
    # Presse-papiers
    # ------------------------------------------------------------------
    def paste(self, start: int, end: int) -> None:
        """Collage sans images ni ressources externes."""
        mime = QGuiApplication.clipboard().mimeData()
        cursor = self._cursor(start, end)
        if mime.hasHtml():
            temporary = QTextDocument()
            temporary.setHtml(mime.html())
            self._strip_images(temporary, set(self._images))
            cursor.insertFragment(QTextDocumentFragment(temporary))
        elif mime.hasText():
            cursor.insertText(mime.text())

    @staticmethod
    def _strip_images(document: QTextDocument, keep: set[str]) -> None:
        """Ne conserve que les images déjà enregistrées dans ce rapport."""
        found = document.find("\ufffc")
        while not found.isNull():
            fmt = found.charFormat()
            if not (fmt.isImageFormat() and fmt.toImageFormat().name() in keep):
                found.removeSelectedText()
            found = document.find("\ufffc", found)
        # Les images de fond sont aussi des ressources externes.
        cursor = QTextCursor(document)
        cursor.select(QTextCursor.Document)
        clear = QTextCharFormat()
        clear.setProperty(QTextFormat.BackgroundImageUrl, "")
        cursor.mergeCharFormat(clear)

    # ------------------------------------------------------------------
    # Point d'entrée de la barre d'outils
    # ------------------------------------------------------------------
    def apply(self, action: str, value: Any, start: int, end: int, position: int) -> None:
        chars = QTextCharFormat()
        current = self._format_at(start, end)
        if action == "bold":
            chars.setFontWeight(QFont.Normal if current.fontWeight() >= QFont.Bold
                                else QFont.Bold)
        elif action == "italic":
            chars.setFontItalic(not current.fontItalic())
        elif action == "underline":
            chars.setFontUnderline(not current.fontUnderline())
        elif action == "color":
            chars.setForeground(QBrush(QColor(str(value))))
        elif action == "highlight":
            chars.setBackground(QBrush(QColor(str(value))) if value else QBrush(Qt.NoBrush))
        elif action == "family":
            chars.setFontFamilies([str(value)])
        elif action == "size":
            chars.setFontPointSize(max(6, min(float(value), 96)))
        elif action == "heading":
            return self._heading(int(value), start, end)
        elif action == "align":
            block = QTextBlockFormat()
            block.setAlignment(_ALIGNMENTS[str(value)])
            return self._cursor(start, end).mergeBlockFormat(block)
        elif action == "list":
            return self._toggle_list(_LISTS[str(value)], start, end)
        elif action == "table":
            rows, columns = str(value).split("x")
            return self._insert_table(int(rows), int(columns), position)
        elif action in ("addRow", "addColumn", "removeRow", "removeColumn"):
            return self._table_action(action, position)
        elif action == "imageSize":
            return self._resize_image(int(value), start, end, position)
        elif action == "paste":
            return self.paste(start, end)
        else:
            raise ValueError("Action inconnue.")
        self._merge(chars, start, end, position)

    def state(self, start: int, end: int, position: int) -> dict[str, Any]:
        """État affiché par la barre d'outils."""
        if self.document is None:
            return {}
        chars = self._format_at(start, end)
        cursor = self._cursor(position, position)
        alignment = cursor.blockFormat().alignment()
        align = next((name for name, flag in reversed(_ALIGNMENTS.items())
                      if alignment & flag), "left")
        current_list = cursor.currentList()
        families = chars.fontFamilies()
        return {
            "bold": chars.fontWeight() >= QFont.Bold,
            "italic": chars.fontItalic(),
            "underline": chars.fontUnderline(),
            "family": (families[0] if isinstance(families, list) and families else BODY_FAMILY),
            "size": int(chars.fontPointSize() or BODY_SIZE),
            "align": align,
            "heading": cursor.blockFormat().headingLevel(),
            "list": next((name for name, style in _LISTS.items() if current_list is not None
                          and current_list.format().style() == style), ""),
            "inTable": cursor.currentTable() is not None,
            "inImage": self._image_at(start, end, position)[0] >= 0,
        }

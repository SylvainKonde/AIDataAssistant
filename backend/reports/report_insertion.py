"""
AI Data Assistant - Insertion d'un échange de l'assistant dans un document.

Aucune requête SQL, aucun appel à l'IA : tout vient de l'instantané fourni.
Les données sont insérées en texte brut (jamais interprétées comme du HTML),
sans tri, agrégation ni suppression de colonnes.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor,
    QTextDocument, QTextFrameFormat, QTextImageFormat, QTextLength, QTextTableFormat,
)

ROW_LIMITS = (100, 250, 500)

_SENSITIVE_WORDS = frozenset("""
    nom noms prenom prenoms name firstname lastname surname email mail courriel
    telephone tel phone mobile adresse address salaire salary remuneration paie
    naissance birth birthdate matricule password passwd mdp iban rib ssn sexe
    genre nationalite
""".split())
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+|00)\d[\d .\-]{7,}\d|0\d(?:[ .\-]?\d{2}){4}")


def sensitive_columns(columns: list[str], rows: list[dict]) -> list[str]:
    """Colonnes à signaler, d'après leur nom ou leurs valeurs. Non exhaustif."""
    found = []
    for name in columns:
        split = re.sub(r"(?<=[a-zé])(?=[A-Z])", " ", name)
        plain = unicodedata.normalize("NFKD", split).encode("ascii", "ignore").decode().lower()
        words = set(re.findall(r"[a-z]+", plain))
        flagged = bool(words & _SENSITIVE_WORDS)
        if not flagged:
            flagged = any(
                isinstance(value := row.get(name), str)
                and (_EMAIL.fullmatch(value.strip()) or _PHONE.fullmatch(value.strip()))
                for row in rows)
        if flagged:
            found.append(name)
    return found


def display_value(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "vrai" if value else "faux"
    text = value if isinstance(value, str) else str(value)
    # Un retour à la ligne reste dans la cellule.
    return text.replace("\r\n", "\n").replace("\n", "\u2028").replace("\x00", "")


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?", value) is not None


def _chars(size: float = 11, bold: bool = False, italic: bool = False,
           color: str | None = None) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setFontPointSize(size)
    fmt.setFontWeight(QFont.Bold if bold else QFont.Normal)
    fmt.setFontItalic(italic)
    if color:
        fmt.setForeground(QBrush(QColor(color)))
    return fmt


class _Writer:
    """Ajoute des paragraphes à partir d'une position, en un seul bloc d'annulation."""

    def __init__(self, document: QTextDocument, position: int) -> None:
        last = document.characterCount() - 1
        self.cursor = QTextCursor(document)
        self.cursor.setPosition(max(0, min(position, last)))
        self.cursor.beginEditBlock()
        table = self.cursor.currentTable()
        if table is not None:  # jamais dans un tableau existant
            self.cursor.setPosition(table.lastPosition() + 1)
        else:
            self.cursor.movePosition(QTextCursor.EndOfBlock)
        self._empty = self.cursor.block().length() == 1 and self.cursor.block().textList() is None

    def paragraph(self, text: str, fmt: QTextCharFormat, level: int = 0) -> None:
        block = QTextBlockFormat()
        block.setHeadingLevel(level)
        block.setTopMargin(10 if level else 0)
        block.setBottomMargin(6 if level else 2)
        if self._empty:
            self.cursor.setBlockFormat(block)
            self.cursor.setBlockCharFormat(fmt)
            self._empty = False
        else:
            self.cursor.insertBlock(block, fmt)
        self.cursor.insertText(text.replace("\n", "\u2028"), fmt)

    def finish(self) -> int:
        """Ajoute un paragraphe libre pour continuer à écrire."""
        self.cursor.insertBlock(QTextBlockFormat(), _chars())
        position = self.cursor.position()
        self.cursor.endEditBlock()
        return position


def _exchange(writer: _Writer, snapshot: dict) -> None:
    writer.paragraph("Question posée et réponse de l'assistant", _chars(15, True), 2)
    writer.paragraph("Question : " + snapshot["question"], _chars(11, True))
    writer.paragraph(snapshot["answer"], _chars())
    details = []
    if snapshot.get("executedAt"):
        details.append(f"Exécutée le {snapshot['executedAt']}")
    if snapshot.get("connectionName"):
        details.append(f"Connexion : {snapshot['connectionName']}")
    if details:
        writer.paragraph(" — ".join(details), _chars(9, italic=True, color="#555555"))
    if not snapshot.get("explainsData"):
        writer.paragraph("Cette réponse présente la requête ; elle ne constitue pas une analyse "
                         "statistique des résultats.", _chars(9, italic=True, color="#555555"))


def _table(writer: _Writer, snapshot: dict, limit: int) -> None:
    result = snapshot["result"]
    columns, rows = result["columns"], result["rows"]
    kept = rows[:limit]
    writer.paragraph("Résultats de la requête SQL", _chars(15, True), 2)
    note = f"{len(kept)} ligne(s) insérée(s) sur {len(rows)} disponible(s)."
    if result.get("truncated"):
        note += " Résultat tronqué à la source : la base contient d'autres lignes."
    if result.get("cellsTruncated"):
        note += " Certaines valeurs longues sont coupées."
    writer.paragraph(note, _chars(9, italic=True, color="#555555"))

    fmt = QTextTableFormat()
    fmt.setHeaderRowCount(1)  # répété sur chaque page du PDF
    fmt.setBorder(0.8)
    fmt.setBorderBrush(QBrush(QColor("#999999")))
    fmt.setBorderStyle(QTextFrameFormat.BorderStyle_Solid)
    fmt.setBorderCollapse(True)
    fmt.setCellPadding(3)
    fmt.setCellSpacing(0)
    fmt.setWidth(QTextLength(QTextLength.PercentageLength, 100))
    size = 9 if len(columns) <= 8 else 7.5
    numeric = [all(_is_number(r.get(c)) for r in kept if r.get(c) is not None)
               and any(r.get(c) is not None for r in kept) for c in columns]
    table = writer.cursor.insertTable(len(kept) + 1, len(columns), fmt)

    def fill(row: int, column: int, text: str, chars: QTextCharFormat, right: bool) -> None:
        cell = table.cellAt(row, column)
        cursor = cell.firstCursorPosition()
        block = QTextBlockFormat()
        block.setAlignment(Qt.AlignRight if right else Qt.AlignLeft)
        cursor.setBlockFormat(block)
        cursor.insertText(text, chars)

    for index, name in enumerate(columns):
        fill(0, index, display_value(name), _chars(size, True), numeric[index])
        shade = table.cellAt(0, index).format().toTableCellFormat()
        shade.setBackground(QBrush(QColor("#E8EAF6")))
        table.cellAt(0, index).setFormat(shade)
    plain = _chars(size)
    missing = _chars(size, italic=True, color="#777777")
    for line, row in enumerate(kept, start=1):
        for index, name in enumerate(columns):
            value = row.get(name)
            fill(line, index, display_value(value), missing if value is None else plain,
                 numeric[index])
    writer.cursor.setPosition(table.lastPosition() + 1)
    writer._empty = True  # Qt laisse un paragraphe vide après un tableau


def _chart(writer: _Writer, chart: dict, content_width: float) -> None:
    writer.paragraph("Graphique", _chars(15, True), 2)
    writer.paragraph(chart["caption"], _chars(9, italic=True, color="#555555"))
    image = chart["image"]
    # Capturée en double résolution, affichée à demi-taille au plus.
    width = min(content_width, image.width() / 2)
    fmt = QTextImageFormat()
    fmt.setName(chart["name"])
    fmt.setWidth(round(width))
    fmt.setHeight(round(width * image.height() / image.width()))
    writer.paragraph("", _chars())
    writer.cursor.insertImage(fmt)


def insert_exchange(document: QTextDocument, position: int, snapshot: dict, *,
                    table: bool, row_limit: int, analysis: bool,
                    chart: dict | None, content_width: float) -> int:
    """Insère les éléments choisis et retourne la position qui les suit."""
    writer = _Writer(document, position)
    try:
        if analysis:
            _exchange(writer, snapshot)
        if table:
            _table(writer, snapshot, row_limit)
        if chart:
            _chart(writer, chart, content_width)
    finally:
        end = writer.finish()
    return end

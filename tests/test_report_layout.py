"""
Mise en page, images, PDF et export. Processus séparé : Qt exige une
QGuiApplication. Les fichiers sont créés dans un dossier temporaire.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
import re, sqlite3, sys
from pathlib import Path
from PySide6.QtCore import QSize, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QTextCursor, QTextDocument
from PySide6.QtPdf import QPdfDocument
from backend.reports.page_layout import DEFAULTS, content_width_px, normalize
from backend.reports.report_bridge import ReportBridge
from backend.reports.report_repository import ReportRepository

app = QGuiApplication([])
folder = Path(sys.argv[1])
db = folder / "r.db"

# Réglages : valeurs hors limites et types inattendus.
page = normalize({"margins": {"top": 500, "left": "x"}, "orientation": "autre",
                  "watermark": {"color": "rouge", "opacity": -4}})
assert page["margins"]["top"] == 60 and page["margins"]["left"] == 20
assert page["orientation"] == "portrait" and page["watermark"]["color"] == "#808080"
assert page["watermark"]["opacity"] == 3 and normalize(None) == DEFAULTS

# Base de l'étape 1 (sans report_settings) : l'ancien rapport doit s'ouvrir.
with sqlite3.connect(db) as old:
    old.execute("CREATE TABLE reports (id TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL, "
                "content TEXT NOT NULL, content_format TEXT NOT NULL, "
                "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
    old.execute("INSERT INTO reports VALUES ('ancien','Ancien','<p>Texte ancien</p>',"
                "'qt-html-1','2026-12-01T10:00:00+00:00','2026-12-01T10:00:00+00:00')")
old.close()

def make():
    bridge = ReportBridge(ReportRepository(db))
    bridge._controller.attach(QTextDocument(bridge))   # tient lieu de l'éditeur
    bridge._controller.document.contentsChanged.connect(bridge._on_edited)
    return bridge

def picture(name, color, w, h):
    image = QImage(w, h, QImage.Format_RGB32)
    image.fill(QColor(color))
    path = folder / name
    assert image.save(str(path))
    return QUrl.fromLocalFile(str(path)).toString()

def read(path):
    pdf = QPdfDocument(None)
    pdf.load(str(path))
    return pdf

def count(pdf, page_index, color):
    size = pdf.pagePointSize(page_index).toSize()
    image = pdf.render(page_index, size)
    target = QColor(color)
    found = 0
    for x in range(0, image.width(), 2):
        for y in range(0, image.height(), 2):
            c = image.pixelColor(x, y)
            if c.alpha() > 200 and abs(c.red() - target.red()) < 40 \
                    and abs(c.green() - target.green()) < 40 and abs(c.blue() - target.blue()) < 40:
                found += 1
    return found

bridge = make()
assert bridge.openReport("ancien")
assert "Texte ancien" in bridge._controller.document.toPlainText()
assert bridge.property("pageSettings") == DEFAULTS

document = bridge._controller.document
cursor = QTextCursor(document)
cursor.movePosition(QTextCursor.End)
for i in range(140):
    cursor.insertBlock()
    cursor.insertText(f"Paragraphe numéro {i}")
end = document.characterCount() - 1
assert bridge.insertImage(picture("photo.png", "#ff0000", 1500, 600), end)
assert not bridge.insertImage(QUrl.fromLocalFile(str(db)).toString(), 0), "format refusé"
assert bridge.setPageImage("logo", picture("logo.png", "#00aa00", 200, 100))
settings = dict(bridge.property("pageSettings"))
settings["header"].update(organisation="Organisation Test", text="En-tête")
settings["footer"].update(text="Pied de page")
settings["watermark"].update(type="text", text="CONFIDENTIEL", color="#1565c0", opacity=100)
assert bridge.setPageSettings(settings)

url = bridge.preview()
assert url, bridge.property("errorMessage")
pdf = read(QUrl(url).toLocalFile())
pages = pdf.pageCount()
assert pages >= 3 and pages == bridge.property("previewPages"), pages
first, last = pdf.getAllText(0).text(), pdf.getAllText(pages - 1).text()
assert "Organisation Test" in first and "Organisation Test" in last
assert f"Page 1 / {pages}" in first and f"Page {pages} / {pages}" in last
assert "Pied de page" in last and "CONFIDENTIEL" in first and "CONFIDENTIEL" in last
assert count(pdf, 0, "#00aa00") > 100 and count(pdf, pages - 1, "#00aa00") > 100, "logo"
assert count(pdf, pages - 1, "#ff0000") > 1000, "image du document"
assert count(pdf, 0, "#1565c0") > 100, "filigrane"
# Aucun paragraphe perdu. Qt écrit, masquée, la première ligne d'une page sur la
# précédente : seul ce doublon entre deux pages consécutives est toléré.
texts = [pdf.getAllText(i).text() for i in range(pages)]
found = {}
for index, content in enumerate(texts):
    for number in re.findall(r"Paragraphe num.ro (\d+)", content):
        found.setdefault(int(number), []).append(index)
assert sorted(found) == list(range(140)), "paragraphes perdus"
for where in found.values():
    assert len(where) == 1 or (len(where) == 2 and where[1] == where[0] + 1), where

# Paysage et filigrane image.
assert bridge.setPageImage("watermark", picture("mark.png", "#ff00ff", 400, 200))
settings = dict(bridge.property("pageSettings"))
settings["orientation"] = "landscape"
settings["watermark"].update(opacity=100, position="bottom")
assert bridge.setPageSettings(settings)
target = folder / "export.pdf"
assert bridge.exportPdf(QUrl.fromLocalFile(str(target)).toString(), False) == "ok"
pdf = read(target)
size = pdf.pagePointSize(0)
assert size.width() > size.height() and abs(size.width() - 842) < 2
assert count(pdf, 0, "#ff00ff") > 100, "filigrane image"

# Pas d'écrasement silencieux.
target.write_bytes(b"autre fichier")
assert bridge.exportPdf(str(target), False) == "exists"
assert target.read_bytes() == b"autre fichier"
assert bridge.exportPdf(str(target), True) == "ok" and target.read_bytes()[:4] == b"%PDF"
assert bridge.exportPdf(str(folder / "absent" / "x.pdf"), False) == "error"
assert not list(folder.glob("tmp*.pdf"))
bridge.shutdown()

# Redémarrage : images, logo, filigrane et réglages présents.
again = make()
assert again.openReport("ancien")
assert again.property("pageSettings")["orientation"] == "landscape"
assert len(again._images()) == 3
assert "asset:" in again._controller.document.toHtml()
target = folder / "apres.pdf"
assert again.exportPdf(str(target), False) == "ok"
pdf = read(target)
assert count(pdf, pdf.pageCount() - 1, "#ff0000") > 1000
again.deleteReport("ancien")
with sqlite3.connect(db) as check:
    assert check.execute("SELECT COUNT(*) FROM report_assets").fetchone()[0] == 0
    assert check.execute("SELECT COUNT(*) FROM report_settings").fetchone()[0] == 0
check.close()
again.shutdown()
print("OK")
"""


class ReportLayoutTest(unittest.TestCase):
    def test_layout_images_and_pdf(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            run = subprocess.run(
                [sys.executable, "-c", SCRIPT, folder], cwd=ROOT, capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=120,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONUTF8": "1"})
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()

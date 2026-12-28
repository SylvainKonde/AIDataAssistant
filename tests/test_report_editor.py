"""
Charge la vraie page Rapports (composants du projet) sur une base temporaire.
Processus séparé : QML exige une QGuiApplication.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
import sys, time
from pathlib import Path
from PySide6.QtCore import QMimeData, QObject, Qt, QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtQml import QQmlApplicationEngine
from backend.reports.report_bridge import ReportBridge
from backend.reports.report_repository import ReportRepository

root_dir, db = Path(sys.argv[1]), sys.argv[2]
messages = []
qInstallMessageHandler(lambda t, c, m: messages.append(m))
app = QGuiApplication([])

def pump(seconds=0.1):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)

keep = []

def load(bridge):
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("reportBridge", bridge)
    pages = (root_dir / "frontend" / "pages").as_uri()
    engine.loadData(f'''import QtQuick
import "{pages}"
Window {{ width: 1100; height: 750; visible: true
    Loader {{ objectName: "loader"; anchors.fill: parent
             sourceComponent: Component {{ ReportsPage {{ bridge: reportBridge }} }} }} }}'''.encode())
    roots = engine.rootObjects()
    assert roots, messages
    pump()
    window = roots[0]
    loader = window.findChild(QObject, "loader")
    page = loader.property("item")
    keep.extend([roots, window, loader, page])
    editor = page.findChild(QObject, "reportEditor")
    assert editor is not None, messages
    return engine, window, loader, editor

bridge = ReportBridge(ReportRepository(db))
engine, window, loader, editor = load(bridge)

def key(text, code=Qt.Key_A):
    for kind in (QKeyEvent.KeyPress, QKeyEvent.KeyRelease):
        app.sendEvent(window, QKeyEvent(kind, code, Qt.NoModifier, text))
    pump(0.03)

def document():
    return bridge._controller.document

def plain():
    return document().toPlainText()

def fmt(action, value="", start=None, end=None):
    position = editor.property("cursorPosition")
    start = position if start is None else start
    end = position if end is None else end
    bridge.format(action, value, start, end, position)
    pump()

assert bridge.newReport()
first = bridge.property("currentId")
editor.forceActiveFocus()
window.requestActivate()
pump()

fmt("bold")                       # format choisi avant de saisir
for letter in "abc":
    key(letter)
assert plain() == "abc", plain()
assert "font-weight:700" in document().toHtml(), "gras à la saisie"
fmt("color", "#c62828", 0, 3)
assert "#c62828" in document().toHtml()
editor.undo(); pump()
assert "#c62828" not in document().toHtml() and plain() == "abc"
editor.redo(); pump()
assert "#c62828" in document().toHtml()

# Titre, Entrée, puis paragraphe normal.
fmt("heading", 1, 0, 3)
editor.setProperty("cursorPosition", 3)
key("\r", Qt.Key_Return)
key("x")
assert document().findBlockByNumber(0).blockFormat().headingLevel() == 1
assert document().findBlockByNumber(1).blockFormat().headingLevel() == 0

# Liste, puis Entrée sur une puce vide pour en sortir.
fmt("list", "bullet")
assert document().findBlockByNumber(1).textList() is not None
key("\r", Qt.Key_Return)
key("\r", Qt.Key_Return)
assert document().lastBlock().textList() is None

before_table = plain().split("\n")[0]
editor.setProperty("cursorPosition", 1)
fmt("table", "2x3")
assert document().firstBlock().text() == before_table, "le tableau ne doit pas couper le texte"
assert bridge.formatState(*[editor.property("cursorPosition")] * 3)["inTable"] or "<table" in document().toHtml()
assert "<table" in document().toHtml()

# Collage : le texte passe, les images et ressources externes non.
data = QMimeData()
data.setHtml('<p>collé<img src="http://exemple.invalid/x.png"></p>')
QGuiApplication.clipboard().setMimeData(data)
editor.setProperty("cursorPosition", editor.property("length"))
fmt("paste")
assert "collé" in plain() and "<img" not in document().toHtml()

# Enregistrement automatique.
pump(2.6)
assert bridge.property("status") == "saved", bridge.property("status")
assert "collé" in ReportRepository(db).get(first)["content"]

# Changement de rapport : rien n'est perdu et l'annulation ne traverse pas.
key("Z")
assert bridge.newReport()
second = bridge.property("currentId")
assert plain() == "" and not editor.property("canUndo")
assert "Z" in ReportRepository(db).get(first)["content"]
editor.undo(); pump()
assert plain() == ""
assert bridge.openReport(first) and "abc" in plain() and "Z" in plain()

# Quitter la page juste après une saisie, puis y revenir.
editor.setProperty("cursorPosition", 0)
editor.forceActiveFocus()
key("Q")
bridge.setTitle("Mon titre")
loader.setProperty("active", False); pump(0.3)
stored = ReportRepository(db).get(first)
assert stored["title"] == "Mon titre" and "Q" in stored["content"]
loader.setProperty("active", True); pump(0.3)
assert bridge.property("currentId") == first and "Q" in bridge._controller.document.toPlainText()
bridge.shutdown()

# Redémarrage de l'application.
again = ReportBridge(ReportRepository(db))
assert {r["id"] for r in again.property("reports")} == {first, second}
engine2, window, loader, editor = load(again)
bridge = again
assert bridge.openReport(first)
pump()
html = document().toHtml()
assert "Q" in plain() and "<table" in html and "#c62828" in html
bridge.deleteReport(first); pump()
assert bridge.property("currentId") == "" and len(bridge.property("reports")) == 1
errors = [m for m in messages if "Error" in m or "non-existent" in m]
assert not errors, errors
print("OK")
"""


class ReportEditorTest(unittest.TestCase):
    def test_editor_end_to_end(self):
        with tempfile.TemporaryDirectory() as folder:
            run = subprocess.run(
                [sys.executable, "-c", SCRIPT, str(ROOT), str(Path(folder) / "r.db")],
                cwd=ROOT, capture_output=True, text=True, timeout=90,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONUTF8": "1"})
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()

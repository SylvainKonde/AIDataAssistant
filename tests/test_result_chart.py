"""
Charge ResultChart.qml avec les composants réels du projet et vérifie la
conservation des axes. Processus séparé : QML exige une QGuiApplication.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
import sys
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine

app = QGuiApplication([])
engine = QQmlEngine()
component = QQmlComponent(engine, QUrl.fromLocalFile(sys.argv[1]))
chart = component.create()
assert chart is not None, component.errorString()
chart.setProperty("width", 500)
chart.setProperty("height", 400)

def show(columns, row):
    chart.setProperty("queryResult", {"success": True, "columns": columns,
                                      "rows": [dict(zip(columns, row))]})
    app.processEvents()
    return chart.property("xColumn"), chart.property("yColumn")

assert show(["nom", "a", "b"], ["x", 1, 2]) == ("nom", "a")
chart.setProperty("yColumn", "b")
assert show(["nom", "a", "b"], ["y", 3, 4]) == ("nom", "b")
chart.setProperty("queryResult", None)
assert show(["nom", "a", "b"], ["z", 5, 6]) == ("nom", "b")
assert show(["ville", "n"], ["k", 1]) == ("ville", "n")
for kind in ("bar", "line", "pie"):
    chart.setProperty("chartType", kind)
    app.processEvents()
print("OK")
"""


class ResultChartTest(unittest.TestCase):
    def test_load_and_keep_axes(self):
        qml = ROOT / "frontend" / "components" / "ResultChart.qml"
        run = subprocess.run(
            [sys.executable, "-c", SCRIPT, str(qml)], cwd=ROOT, capture_output=True,
            text=True, timeout=60, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("TypeError", run.stderr)
        self.assertNotIn("ReferenceError", run.stderr)


if __name__ == "__main__":
    unittest.main()

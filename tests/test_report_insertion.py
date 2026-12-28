"""
« Ajouter au rapport » : 15 cas, avec la vraie fenêtre QML, le vrai graphique
et les vrais ponts. L'assistant, la base interrogée et les clés sont simulés.

Détail cas par cas : définir AIDA_GUI_TESTS=1 puis
    python -m unittest tests.test_report_insertion -v
Sans cette variable, ces cas sont lancés dans un processus séparé (Qt l'exige).
"""

import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if os.environ.get("AIDA_GUI_TESTS") != "1":

    class ReportInsertionTest(unittest.TestCase):
        def test_all_cases(self):
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "tests.test_report_insertion", "-v"],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=240,
                env={**os.environ, "AIDA_GUI_TESTS": "1", "PYTHONUTF8": "1",
                     "QT_QPA_PLATFORM": "offscreen"})
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

else:
    from PySide6.QtCore import (QMetaObject, QObject, Signal, Q_ARG,
                                qInstallMessageHandler)
    from PySide6.QtGui import QColor, QGuiApplication, QTextDocument, QTextTable
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtQml import QQmlApplicationEngine

    from backend.ai.assistant_bridge import AssistantBridge
    from backend.ai.assistant_service import Outcome
    from backend.history.conversation_repository import ConversationRepository
    from backend.reports.report_bridge import ReportBridge
    from backend.reports.report_repository import ReportRepository

    MESSAGES = []
    qInstallMessageHandler(lambda t, c, m: MESSAGES.append(m))
    APP = QGuiApplication.instance() or QGuiApplication([])

    def pump(condition=None, seconds=0.15):
        end = time.time() + (8 if condition else seconds)
        while time.time() < end:
            APP.processEvents()
            if condition and condition():
                break
            time.sleep(0.005)

    class FakeDatabase(QObject):
        connectionInvalidated = Signal(str)
        connectionsChanged = Signal()

        def getConnections(self):
            return [{"id": "c1", "name": "École"}]

        def connection_config(self, cid):
            return {"id": "c1", "type": "sqlite"}

        def explore_structure(self, config):
            return {"schemas": []}

    class FakeService:
        def __init__(self):
            self.calls = 0
            self.rows = [{"classe": "A", "total": "12.00"}, {"classe": "B", "total": "30.00"},
                         {"classe": "C", "total": None}]
            self.columns = ["classe", "total"]
            self.truncated = False

        def answer(self, question, config, exploration, history, cancelled, on_sql):
            self.calls += 1
            result = {"success": True, "columns": self.columns, "rows": self.rows,
                      "rowCount": len(self.rows), "executionTime": 3,
                      "truncated": self.truncated, "cellsTruncated": False}
            return Outcome(message="Réponse <b>brute</b> de Gemini.", sql="SELECT 1",
                           result=result)

    class InsertionTest(unittest.TestCase):
        def setUp(self):
            folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
            self.addCleanup(folder.cleanup)
            self.folder = Path(folder.name)
            self.db = self.folder / "t.db"
            self.service = FakeService()
            providers = types.SimpleNamespace(
                provider=types.SimpleNamespace(is_available=lambda: True, label="Faux"),
                has_api_key=lambda: True, api_key=lambda: "cle-de-test-0000",
                model="m", send_results=False)
            self.assistant = AssistantBridge(
                FakeDatabase(), providers=providers, service=self.service,
                dictionary=types.SimpleNamespace(get_exploration=lambda c: {"schemas": []}),
                history=ConversationRepository(self.db))
            self.reports = self.make_reports()
            self.addCleanup(self.assistant.shutdown)
            self.engine = None

        def tearDown(self):
            if self.engine:
                self.window.setProperty("visible", False)
                self.engine.deleteLater()
                pump()
            errors = [m for m in MESSAGES if "Error" in m or "non-existent" in m]
            MESSAGES.clear()
            self.assertEqual(errors, [])

        # ---------------- outils ----------------
        def make_reports(self):
            bridge = ReportBridge(ReportRepository(self.db))
            bridge.set_source(self.assistant.report_snapshot)
            return bridge

        def ask(self, question="Total par classe ?"):
            self.assistant.selectConnection("c1")
            self.assertTrue(self.assistant.submitQuestion(question, "c1"))
            pump(lambda: not self.assistant.property("processing"))

        def dialog(self, kind="bar", shown=True):
            if not self.engine:
                self.engine = QQmlApplicationEngine()
                context = self.engine.rootContext()
                context.setContextProperty("reportBridge", self.reports)
                context.setContextProperty("assistantBridge", self.assistant)
                components = (ROOT / "frontend" / "components").as_uri()
                self.engine.loadData(f'''import QtQuick
import "{components}"
Window {{ width: 1100; height: 760; visible: true
  function go(kind, shown) {{ dlg.openFor(assistantBridge.queryResult, kind, "classe", "total", shown) }}
  ReportInsertDialog {{ id: dlg; objectName: "dlg"; bridge: reportBridge }} }}'''.encode())
                roots = self.engine.rootObjects()
                self.assertTrue(roots, MESSAGES)
                self.window = roots[0]
                self.popup = self.window.findChild(QObject, "dlg")
            QMetaObject.invokeMethod(self.window, "go", Q_ARG("QVariant", kind),
                                     Q_ARG("QVariant", shown))
            pump()
            return self.popup

        def insert(self, table=False, chart=False, analysis=False, limit=100,
                   target="", confirmed=True, kind="bar"):
            popup = self.dialog(kind)
            for name, value in (("useTable", table), ("useChart", chart),
                                ("useAnalysis", analysis), ("rowLimit", limit),
                                ("targetId", target)):
                popup.setProperty(name, value)
            QMetaObject.invokeMethod(popup, "next")
            pump(lambda: popup.property("step") == 1)
            popup.setProperty("confirmed", confirmed)
            QMetaObject.invokeMethod(popup, "confirm")
            pump()
            ok = popup.property("step") == 2
            QMetaObject.invokeMethod(popup, "close")
            pump()
            return ok

        def document(self, bridge=None, report_id=None):
            bridge = bridge or self.reports
            report_id = report_id or bridge.property("currentId")
            doc = QTextDocument()
            doc.setHtml(ReportRepository(self.db).get(report_id)["content"])
            return doc

        @staticmethod
        def tables(doc):
            return [f for f in doc.rootFrame().childFrames() if isinstance(f, QTextTable)]

        def images(self, doc):
            return doc.toHtml().count("<img ")

        def assets(self):
            repo = ReportRepository(self.db)
            return sum(len(repo.get_assets(r["id"])) for r in repo.list_reports())

        # ---------------- les 15 cas ----------------
        def test_01_table_only(self):
            self.ask()
            self.assertTrue(self.insert(table=True))
            doc = self.document()
            table = self.tables(doc)[0]
            self.assertEqual((table.rows(), table.columns()), (4, 2))
            self.assertEqual(table.format().toTableFormat().headerRowCount(), 1)
            cell = lambda r, c: table.cellAt(r, c).firstCursorPosition().block().text()
            self.assertEqual([cell(0, 0), cell(0, 1)], ["classe", "total"])
            self.assertEqual([cell(r, 1) for r in (1, 2, 3)], ["12.00", "30.00", "NULL"])
            self.assertNotIn("Question :", doc.toPlainText())
            self.assertEqual(self.images(doc), 0)
            self.assertEqual(self.service.calls, 1, "aucun nouvel appel")

        def test_02_chart_only(self):
            self.ask()
            self.assertTrue(self.insert(chart=True))
            doc = self.document()
            self.assertEqual((len(self.tables(doc)), self.images(doc), self.assets()), (0, 1, 1))
            data = next(iter(ReportRepository(self.db).get_assets(
                self.reports.property("currentId")).values()))
            from PySide6.QtGui import QImage
            image = QImage.fromData(data)
            self.assertGreaterEqual(image.width(), 1200)  # double résolution
            self.assertEqual(image.pixelColor(2, 2), QColor("#ffffff"))
            self.assertIn("Graphique en barres", doc.toPlainText())

        def test_03_question_and_answer_only(self):
            self.ask()
            self.assertTrue(self.insert(analysis=True))
            text = self.document().toPlainText()
            for expected in ("Total par classe ?", "Réponse <b>brute</b> de Gemini.",
                             "Connexion : École", "Exécutée le", "ne constitue pas une analyse"):
                self.assertIn(expected, text)
            self.assertEqual(len(self.tables(self.document())), 0)

        def test_04_all_three(self):
            self.ask()
            self.assertTrue(self.insert(table=True, chart=True, analysis=True))
            doc = self.document()
            self.assertEqual((len(self.tables(doc)), self.images(doc)), (1, 1))
            text = doc.toPlainText()
            self.assertLess(text.index("Question :"), text.index("Résultats de la requête SQL"))
            self.assertLess(text.index("Résultats de la requête SQL"), text.index("Graphique"))

        def test_05_no_sql_result(self):
            self.assertFalse(self.reports.captureForReport()["available"])
            popup = self.dialog()
            self.assertFalse(popup.property("chartAvailable"))
            self.assertFalse(popup.property("anySelected"))
            self.service.rows = []
            self.ask()
            popup = self.dialog()
            self.assertFalse(popup.property("useTable"))
            self.assertTrue(popup.property("useAnalysis"))

        def test_06_restored_conversation(self):
            self.ask()
            cid = self.assistant.property("currentConversationId")
            self.assistant.newConversation()
            self.assertFalse(self.assistant.property("hasExchange"))
            self.assistant.openConversation(cid)
            info = self.reports.captureForReport()
            self.assertTrue(info["available"])
            self.assertFalse(info["hasTable"])
            refused = self.reports.insertIntoReport("", "x", True, 100, False, None, "", True)
            self.assertFalse(refused["ok"])
            self.assertTrue(self.insert(analysis=True))

        def test_07_chart_unavailable(self):
            self.service.rows = [{"classe": str(i), "total": i} for i in range(40)]
            self.ask()
            popup = self.dialog()
            self.assertFalse(popup.property("chartAvailable"))
            self.assertFalse(popup.property("useChart"))
            self.assertTrue(popup.property("useTable"))

        def test_08_existing_report_at_cursor(self):
            self.ask()
            self.reports.newReport()
            rid = self.reports.property("currentId")
            self.reports._content = "<p>Avant</p><p>Après</p>"
            self.reports._dirty = True
            self.assertTrue(self.reports.saveNow())
            self.reports.rememberCursor(2)  # dans « Avant »
            self.assertTrue(self.insert(analysis=True, target=rid))
            text = self.document(report_id=rid).toPlainText()
            self.assertLess(text.index("Avant"), text.index("Question :"))
            self.assertLess(text.index("Question :"), text.index("Après"))

        def test_09_new_report_and_undo(self):
            self.ask()
            popup = self.dialog()
            popup.setProperty("targetId", "")
            self.assertTrue(self.insert(table=True))
            self.assertEqual(len(self.reports.property("reports")), 1)
            self.assertTrue(self.reports.undoInsertion())
            self.assertEqual(self.tables(self.document()), [])

        def test_10_previous_content_is_kept(self):
            self.ask()
            self.assertTrue(self.insert(analysis=True))
            rid = self.reports.property("currentId")
            self.ask("Deuxième question")
            self.assertTrue(self.insert(table=True, target=rid))
            text = self.document(report_id=rid).toPlainText()
            self.assertIn("Total par classe ?", text)
            self.assertNotIn("Deuxième question", text, "le rapport ne change pas tout seul")
            self.assertEqual(len(self.tables(self.document(report_id=rid))), 1)

        def test_11_persistence_after_restart(self):
            self.ask()
            self.assertTrue(self.insert(table=True, chart=True, analysis=True))
            rid = self.reports.property("currentId")
            self.reports.shutdown()
            again = self.make_reports()
            self.assertTrue(again.openReport(rid))
            doc = self.document(again, rid)
            self.assertEqual((len(self.tables(doc)), self.images(doc), self.assets()), (1, 1, 1))
            self.assertIn("Total par classe ?", doc.toPlainText())

        def test_12_row_limits(self):
            self.service.rows = [{"classe": f"c{i}", "total": i} for i in range(500)]
            self.service.truncated = True
            self.ask()
            for limit in (100, 250, 500):
                self.assertTrue(self.insert(table=True, limit=limit))
                doc = self.document()
                table = self.tables(doc)[0]
                self.assertEqual(table.rows(), limit + 1)
                last = table.cellAt(limit, 0).firstCursorPosition().block().text()
                self.assertEqual(last, f"c{limit - 1}")
                self.assertIn(f"{limit} ligne(s) insérée(s) sur 500", doc.toPlainText())
                self.assertIn("tronqué à la source", doc.toPlainText())

        def test_13_sensitive_data_needs_confirmation(self):
            self.service.columns = ["nom", "contact", "total"]
            self.service.rows = [{"nom": "Zed", "contact": "z@exemple.org", "total": 1}]
            self.ask()
            self.assertEqual(self.reports.captureForReport()["sensitive"], ["nom", "contact"])
            self.assertFalse(self.insert(table=True, confirmed=False))
            self.assertEqual(self.reports.property("reports"), [])
            self.assertTrue(self.insert(table=True, confirmed=True))
            doc = self.document()
            self.assertEqual(self.tables(doc)[0].columns(), 3)

        def test_14_no_duplicates_after_reopening(self):
            self.ask()
            self.assertTrue(self.insert(table=True, chart=True, analysis=True))
            rid = self.reports.property("currentId")
            content = ReportRepository(self.db).get(rid)["content"]
            for _ in range(3):
                again = self.make_reports()
                self.assertTrue(again.openReport(rid))
                again.shutdown()
            self.assertEqual(ReportRepository(self.db).get(rid)["content"], content)
            self.assertEqual(self.assets(), 1)

        def test_15_pdf_contains_table_and_chart(self):
            self.ask()
            self.assertTrue(self.insert(table=True, chart=True))
            target = self.folder / "r.pdf"
            self.assertEqual(self.reports.exportPdf(str(target), False), "ok")
            pdf = QPdfDocument(None)
            pdf.load(str(target))
            text = " ".join(pdf.getAllText(i).text() for i in range(pdf.pageCount()))
            self.assertIn("classe", text)
            self.assertIn("30.00", text)
            bars = 0
            for page in range(pdf.pageCount()):
                image = pdf.render(page, pdf.pagePointSize(page).toSize())
                for x in range(0, image.width(), 3):
                    for y in range(0, image.height(), 3):
                        c = image.pixelColor(x, y)
                        bars += (c.alpha() > 200 and abs(c.red() - 114) < 25
                                 and abs(c.green() - 128) < 25 and c.blue() > 230)
            self.assertGreater(bars, 100, "barres du graphique dans le PDF")


if __name__ == "__main__":
    unittest.main()

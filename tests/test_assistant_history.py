"""
Tests du pont : enregistrement, restauration, abandon des réponses périmées.
Gemini, la base interrogée et le coffre sont remplacés par des doublures.
"""

import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, Signal

from backend.ai.assistant_bridge import AssistantBridge
from backend.ai.assistant_service import Outcome
from backend.history.conversation_repository import ConversationRepository

APP = QCoreApplication.instance() or QCoreApplication([])


class FakeDatabase(QObject):
    connectionInvalidated = Signal(str)
    connectionsChanged = Signal()

    def __init__(self):
        super().__init__()
        self.ids = ["a", "b"]

    def getConnections(self):
        return [{"id": i, "name": i.upper()} for i in self.ids]

    def connection_config(self, cid):
        return {"id": cid, "type": "sqlite", "password": "motdepasse"} if cid in self.ids else None

    def explore_structure(self, config):
        return {"schemas": []}


class FakeService:
    def __init__(self):
        self.calls = []
        self.gate = threading.Event()
        self.gate.set()

    def answer(self, question, config, exploration, history, cancelled, on_sql):
        self.calls.append((question, list(history)))
        self.gate.wait(5)
        return Outcome(message="Réponse détaillée NOMPRIVE", stored_message="1 ligne.",
                       sql="SELECT 1", result={"success": True, "rowCount": 1,
                                              "rows": [{"n": "NOMPRIVE"}]})


class BridgeHistoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.database, self.service = FakeDatabase(), FakeService()
        self.bridge = self.make()

    def make(self):
        providers = types.SimpleNamespace(
            provider=types.SimpleNamespace(is_available=lambda: True, label="Faux"),
            has_api_key=lambda: True, api_key=lambda: "cle-de-test-0000",
            model="m", send_results=False)
        dictionary = types.SimpleNamespace(get_exploration=lambda cid: {"schemas": []})
        bridge = AssistantBridge(self.database, providers=providers, service=self.service,
                                 dictionary=dictionary,
                                 history=ConversationRepository(self.path))
        self.addCleanup(bridge.shutdown)
        return bridge

    def ask(self, question, cid="a", wait=True):
        self.bridge.selectConnection(cid)
        self.assertTrue(self.bridge.submitQuestion(question, cid))
        end = time.time() + 5
        while wait and self.bridge.property("processing") and time.time() < end:
            APP.processEvents()
            time.sleep(0.01)

    def test_restart_restores_without_running(self):
        self.ask("Première question")
        cid = self.bridge.property("currentConversationId")
        self.bridge = self.make()
        self.assertEqual(len(self.bridge.property("conversations")), 1)
        calls = len(self.service.calls)
        self.bridge.openConversation(cid)
        self.assertEqual(len(self.service.calls), calls)
        self.assertIsNone(self.bridge.property("queryResult"))
        self.assertEqual(self.bridge.property("generatedSql"), "SELECT 1")
        self.assertEqual(self.bridge.property("selectedConnectionId"), "a")
        self.assertIn("réexécutée", self.bridge.property("restoredNotice"))
        self.assertNotIn(b"NOMPRIVE", self.path.read_bytes())
        self.ask("Et ensuite ?")
        self.assertEqual(self.service.calls[-1][1],
                         [{"question": "Première question", "sql": "SELECT 1"}])

    def test_each_connection_has_its_own_conversation(self):
        self.ask("Sur A", "a")
        first = self.bridge.property("currentConversationId")
        self.ask("Sur B", "b")
        self.assertNotEqual(first, self.bridge.property("currentConversationId"))
        self.assertEqual(self.service.calls[-1][1], [])
        self.bridge.openConversation(first)
        self.assertEqual([m["content"] for m in self.bridge.property("messages")],
                         ["Sur A", "1 ligne."])

    def test_late_answer_is_ignored(self):
        self.service.gate.clear()
        self.ask("Lente", wait=False)
        cid = self.bridge.property("currentConversationId")
        self.bridge.newConversation()
        self.service.gate.set()
        time.sleep(0.2)
        APP.processEvents()
        self.assertEqual(self.bridge.property("messages"), [])
        self.bridge.openConversation(cid)
        self.assertEqual([m["role"] for m in self.bridge.property("messages")],
                         ["user", "error"])

    def test_delete_current_and_orphaned_connection(self):
        self.ask("Sur A")
        cid = self.bridge.property("currentConversationId")
        self.bridge.newConversation()
        self.database.ids = ["b"]
        self.bridge.openConversation(cid)
        self.assertIn("consultation seule", self.bridge.property("restoredNotice"))
        self.assertFalse(self.bridge.submitQuestion("x", "a"))
        self.bridge.deleteConversation(cid)
        self.assertEqual(self.bridge.property("conversations"), [])
        self.assertEqual(self.bridge.property("messages"), [])


if __name__ == "__main__":
    unittest.main()

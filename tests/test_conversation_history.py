"""Tests du dépôt des conversations (base SQLite temporaire)."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from backend.history.conversation_repository import ConversationError, ConversationRepository


class RepositoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.repo = ConversationRepository(self.path)
        self.repo.initialize()

    def test_create_record_reopen_and_restore(self):
        cid = self.repo.create("conn-a", "  Liste   des\nclasses  ")
        self.repo.add_message(cid, "user", "question", "Liste des classes")
        self.repo.add_message(cid, "assistant", "answer", "Trois classes.", sql="SELECT 1",
                              summary={"rowCount": 3, "rows": [{"nom": "PRIVE"}]})
        reopened = ConversationRepository(self.path)
        reopened.initialize()
        data = reopened.get(cid)
        self.assertEqual(data["title"], "Liste des classes")
        self.assertEqual(data["connectionId"], "conn-a")
        self.assertEqual([m["role"] for m in data["messages"]], ["user", "assistant"])
        self.assertEqual(data["messages"][1]["sql"], "SELECT 1")
        self.assertEqual(data["messages"][1]["summary"], {"rowCount": 3})
        self.assertNotIn(b"PRIVE", self.path.read_bytes())

    def test_secrets_are_masked(self):
        key = "AIza" + "x" * 30
        cid = self.repo.create("conn-a", f"clé {key} mdp hunter22", secrets=("hunter22",))
        self.repo.add_message(cid, "user", "question", f"{key} hunter22", secrets=("hunter22",))
        raw = self.path.read_bytes()
        self.assertNotIn(key.encode(), raw)
        self.assertNotIn(b"hunter22", raw)

    def test_delete_cascades_and_rename(self):
        cid = self.repo.create("conn-a", "Question")
        self.repo.add_message(cid, "user", "question", "Question")
        self.assertTrue(self.repo.rename(cid, "Nouveau titre"))
        self.assertEqual(self.repo.get(cid)["title"], "Nouveau titre")
        self.assertTrue(self.repo.delete(cid))
        self.assertIsNone(self.repo.get(cid))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai_messages").fetchone()[0], 0)
        with self.assertRaises(ConversationError):
            self.repo.add_message(cid, "user", "question", "après suppression")

    def test_connections_are_isolated(self):
        a, b = self.repo.create("conn-a", "A"), self.repo.create("conn-b", "B")
        self.repo.add_message(a, "user", "question", "seulement A")
        self.assertEqual(self.repo.get(b)["messages"], [])
        self.assertEqual({c["id"]: c["connectionId"] for c in self.repo.list_conversations()},
                         {a: "conn-a", b: "conn-b"})

    def test_existing_tables_are_preserved(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE saved_connections (id TEXT)")
            db.execute("INSERT INTO saved_connections VALUES ('garde')")
        self.repo.initialize()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT id FROM saved_connections").fetchall(),
                             [("garde",)])


if __name__ == "__main__":
    unittest.main()

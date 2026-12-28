"""Tests du dépôt des rapports (base SQLite temporaire)."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from backend.reports.report_repository import ReportError, ReportRepository


class ReportRepositoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.repo = ReportRepository(self.path)
        self.repo.initialize()

    def test_create_update_reopen_delete(self):
        rid = self.repo.create("  Bilan   annuel ")
        created = self.repo.get(rid)["created_at"]
        self.repo.update(rid, "", "<p>contenu</p>")
        other = ReportRepository(self.path)
        other.initialize()
        report = other.get(rid)
        self.assertEqual((report["title"], report["content"]), ("Sans titre", "<p>contenu</p>"))
        self.assertEqual(report["created_at"], created)
        self.assertGreater(report["updated_at"], created)
        self.assertNotIn("content", other.list_reports()[0])
        self.assertTrue(other.delete(rid))
        with self.assertRaises(ReportError):
            other.update(rid, "x", "y")

    def test_other_tables_are_preserved(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE saved_connections (id TEXT)")
            db.execute("INSERT INTO saved_connections VALUES ('garde')")
        self.repo.initialize()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT * FROM saved_connections").fetchall(), [("garde",)])


if __name__ == "__main__":
    unittest.main()

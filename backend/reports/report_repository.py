"""
AI Data Assistant - Dépôt des rapports (backend/reports/report_repository.py)

Tables de data/ai_data_assistant.db : reports, report_assets (images) et
report_settings (mise en page). La base n'est pas chiffrée.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "ai_data_assistant.db"
CONTENT_FORMAT = "qt-html-1"
SQLITE_TIMEOUT = 2

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS reports (
        id             TEXT PRIMARY KEY NOT NULL,
        title          TEXT NOT NULL,
        content        TEXT NOT NULL,
        content_format TEXT NOT NULL,
        created_at     TEXT NOT NULL,
        updated_at     TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS report_assets (
        id        TEXT PRIMARY KEY NOT NULL,
        report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
        name      TEXT NOT NULL,
        mime_type TEXT NOT NULL,
        data      BLOB NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS report_settings (
        report_id TEXT PRIMARY KEY NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
        settings  TEXT NOT NULL
    )""",
)


class ReportError(Exception):
    """Erreur contrôlée du dépôt des rapports."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def clean_title(title: str) -> str:
    return " ".join(str(title).split())[:120] or "Sans titre"


class ReportRepository:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self._db_path, timeout=SQLITE_TIMEOUT)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                with db:  # transaction : commit ou rollback
                    yield db
        except sqlite3.Error as exc:
            logger.error("Accès aux rapports impossible : %s", type(exc).__name__)
            raise ReportError("La base des rapports est indisponible.") from None

    def initialize(self) -> None:
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise ReportError("Le dossier des rapports est inaccessible.") from None
        with self._connect() as db:
            for statement in _SCHEMA:
                db.execute(statement)

    def create(self, title: str) -> str:
        report_id, now = uuid.uuid4().hex, _now()
        with self._connect() as db:
            db.execute("INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?)",
                       (report_id, clean_title(title), "", CONTENT_FORMAT, now, now))
        return report_id

    def list_reports(self) -> list[dict[str, str]]:
        """Liste sans les contenus, du plus récemment modifié au plus ancien."""
        with self._connect() as db:
            rows = db.execute("SELECT id, title, created_at, updated_at FROM reports "
                              "ORDER BY updated_at DESC, rowid DESC").fetchall()
        return [dict(row) for row in rows]

    def get(self, report_id: str) -> dict[str, str] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        return dict(row) if row else None

    def update(self, report_id: str, title: str, content: str) -> None:
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE reports SET title = ?, content = ?, content_format = ?, "
                "updated_at = ? WHERE id = ?",
                (clean_title(title), content, CONTENT_FORMAT, _now(), report_id))
            if cursor.rowcount != 1:
                raise ReportError("Ce rapport n'existe plus.")

    def delete(self, report_id: str) -> bool:
        with self._connect() as db:
            return db.execute("DELETE FROM reports WHERE id = ?", (report_id,)).rowcount == 1

    # ------------------------------------------------------------------
    # Images
    # ------------------------------------------------------------------
    def add_asset(self, report_id: str, name: str, mime_type: str, data: bytes) -> str:
        asset_id = uuid.uuid4().hex
        with self._connect() as db:
            db.execute("INSERT INTO report_assets VALUES (?, ?, ?, ?, ?)",
                       (asset_id, report_id, name, mime_type, data))
        return asset_id

    def get_assets(self, report_id: str) -> dict[str, bytes]:
        with self._connect() as db:
            rows = db.execute("SELECT id, data FROM report_assets WHERE report_id = ?",
                              (report_id,)).fetchall()
        return {row["id"]: row["data"] for row in rows}

    def delete_unused_assets(self, report_id: str, keep: set[str]) -> int:
        unused = [(i,) for i in self.get_assets(report_id) if i not in keep]
        with self._connect() as db:
            db.executemany("DELETE FROM report_assets WHERE id = ?", unused)
        return len(unused)

    # ------------------------------------------------------------------
    # Mise en page
    # ------------------------------------------------------------------
    def get_settings(self, report_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT settings FROM report_settings WHERE report_id = ?",
                             (report_id,)).fetchone()
        try:
            return json.loads(row["settings"]) if row else {}
        except ValueError:
            return {}

    def save_settings(self, report_id: str, settings: dict) -> None:
        with self._connect() as db:
            db.execute("INSERT INTO report_settings VALUES (?, ?) ON CONFLICT(report_id) "
                       "DO UPDATE SET settings = excluded.settings",
                       (report_id, json.dumps(settings, ensure_ascii=False)))
            db.execute("UPDATE reports SET updated_at = ? WHERE id = ?", (_now(), report_id))

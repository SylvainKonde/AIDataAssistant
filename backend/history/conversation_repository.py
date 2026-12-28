"""
AI Data Assistant - Dépôt des conversations (backend/history/conversation_repository.py)

Tables ajoutées à la base interne data/ai_data_assistant.db :
ai_conversations et ai_messages. Les tables existantes ne sont pas touchées.

Ne sont JAMAIS enregistrés : les lignes de résultats, les mots de passe de
connexion et les clés API (masqués s'ils apparaissent dans un texte).
La base n'est pas chiffrée : questions et SQL y sont lisibles.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import uuid
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

__all__ = ["ConversationRepository", "ConversationError"]

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "ai_data_assistant.db"
# Court : les écritures se font depuis le thread de l'interface.
SQLITE_TIMEOUT = 2
MAX_TITLE = 60
_API_KEY = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|sk-[0-9A-Za-z_\-]{20,}|gsk_[0-9A-Za-z]{20,}")
# Seules ces informations de synthèse sont conservées à propos d'un résultat.
_SUMMARY_KEYS = ("rowCount", "executionTime", "truncated", "columns")

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS ai_conversations (
        id            TEXT PRIMARY KEY NOT NULL,
        title         TEXT NOT NULL,
        connection_id TEXT NOT NULL,
        created_at    TEXT NOT NULL,
        updated_at    TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS ai_messages (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id TEXT NOT NULL
                        REFERENCES ai_conversations(id) ON DELETE CASCADE,
        role            TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'error')),
        kind            TEXT NOT NULL,
        content         TEXT NOT NULL,
        sql_text        TEXT,
        error           TEXT,
        summary         TEXT,
        created_at      TEXT NOT NULL
    )""",
    """CREATE INDEX IF NOT EXISTS idx_ai_messages_conversation
       ON ai_messages(conversation_id, id)""",
)


class ConversationError(Exception):
    """Erreur contrôlée de l'historique."""


def make_title(question: str) -> str:
    title = " ".join(question.split())
    return title if len(title) <= MAX_TITLE else title[:MAX_TITLE - 1].rstrip() + "…"


def _scrub(text: str, secrets: Sequence[str]) -> str:
    for secret in secrets:
        if secret and len(secret) >= 4:
            text = text.replace(secret, "***")
    return _API_KEY.sub("***", text)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


class ConversationRepository:
    """Chaque opération ouvre puis ferme sa propre connexion SQLite."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self._db_path, timeout=SQLITE_TIMEOUT)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                with db:  # commit, ou rollback en cas d'exception
                    yield db
        except sqlite3.Error as exc:
            logger.error("Accès à l'historique impossible : %s", type(exc).__name__)
            raise ConversationError("L'historique des conversations est indisponible.") from None

    def initialize(self) -> None:
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise ConversationError("Le dossier de l'historique est inaccessible.") from None
        with self._connect() as db:
            for statement in _SCHEMA:
                db.execute(statement)

    def create(self, connection_id: str, question: str,
               secrets: Sequence[str] = ()) -> str:
        if not connection_id or not question.strip():
            raise ConversationError("Connexion ou question manquante.")
        conversation_id, now = uuid.uuid4().hex, _now()
        with self._connect() as db:
            db.execute("INSERT INTO ai_conversations VALUES (?, ?, ?, ?, ?)",
                       (conversation_id, make_title(_scrub(question, secrets)),
                        connection_id, now, now))
        return conversation_id

    def add_message(self, conversation_id: str, role: str, kind: str, content: str,
                    sql: str = "", error: str = "", summary: dict[str, Any] | None = None,
                    secrets: Sequence[str] = ()) -> None:
        kept = {k: summary[k] for k in _SUMMARY_KEYS if k in summary} if summary else None
        now = _now()
        with self._connect() as db:
            db.execute(
                "INSERT INTO ai_messages (conversation_id, role, kind, content, sql_text,"
                " error, summary, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (conversation_id, role, kind, _scrub(content, secrets),
                 _scrub(sql, secrets) or None, _scrub(error, secrets) or None,
                 json.dumps(kept, ensure_ascii=False) if kept else None, now))
            db.execute("UPDATE ai_conversations SET updated_at = ? WHERE id = ?",
                       (now, conversation_id))

    def list_conversations(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM ai_conversations "
                              "ORDER BY updated_at DESC, rowid DESC").fetchall()
        return [self._conversation(row) for row in rows]

    def get(self, conversation_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM ai_conversations WHERE id = ?",
                             (conversation_id,)).fetchone()
            if row is None:
                return None
            messages = db.execute("SELECT * FROM ai_messages WHERE conversation_id = ? "
                                  "ORDER BY id", (conversation_id,)).fetchall()
        result = self._conversation(row)
        result["messages"] = [
            {"role": m["role"], "kind": m["kind"], "content": m["content"],
             "sql": m["sql_text"] or "", "error": m["error"] or "",
             "summary": json.loads(m["summary"]) if m["summary"] else None,
             "createdAt": m["created_at"]}
            for m in messages
        ]
        return result

    def rename(self, conversation_id: str, title: str) -> bool:
        title = make_title(_scrub(title, ()))
        if not title:
            return False
        with self._connect() as db:
            return db.execute("UPDATE ai_conversations SET title = ? WHERE id = ?",
                              (title, conversation_id)).rowcount == 1

    def delete(self, conversation_id: str) -> bool:
        with self._connect() as db:
            return db.execute("DELETE FROM ai_conversations WHERE id = ?",
                              (conversation_id,)).rowcount == 1

    @staticmethod
    def _conversation(row: sqlite3.Row) -> dict[str, Any]:
        return {"id": row["id"], "title": row["title"], "connectionId": row["connection_id"],
                "createdAt": row["created_at"], "updatedAt": row["updated_at"]}

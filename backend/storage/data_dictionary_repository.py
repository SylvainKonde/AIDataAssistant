"""
AI Data Assistant - Dépôt du dictionnaire de données.

Rôle :
    - stocker les métadonnées des bases externes (tables, vues, colonnes,
      relations) dans la base SQLite interne data/ai_data_assistant.db ;
    - synchroniser ces métadonnées de façon transactionnelle ;
    - conserver les descriptions métier.

Synchronisation : la dernière exploration fait foi. Les objets et colonnes
absents sont supprimés (avec leurs descriptions). Les relations sont
remplacées. Une exploration entièrement vide est refusée si le dictionnaire
contient déjà des objets.
"""

from __future__ import annotations

import logging
import sqlite3

from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

__all__ = [
    "DataDictionaryRepository",
    "DataDictionaryError",
]

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_NAME = "ai_data_assistant.db"

SQLITE_TIMEOUT = 10


class DataDictionaryError(Exception):
    """Erreur contrôlée du dépôt du dictionnaire de données."""


_CREATE_OBJECTS_TABLE = """
CREATE TABLE IF NOT EXISTS dictionary_objects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    connection_id   TEXT NOT NULL,
    schema_name     TEXT NOT NULL,
    object_name     TEXT NOT NULL,
    object_type     TEXT NOT NULL
                    CHECK (object_type IN ('table', 'view')),
    description     TEXT,
    synced_at       TEXT NOT NULL,

    UNIQUE (connection_id, schema_name, object_name, object_type)
)
"""

_CREATE_COLUMNS_TABLE = """
CREATE TABLE IF NOT EXISTS dictionary_columns (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    object_id       INTEGER NOT NULL,
    ordinal_position INTEGER NOT NULL,
    column_name     TEXT NOT NULL,
    data_type       TEXT NOT NULL,
    nullable        INTEGER NOT NULL DEFAULT 1,
    default_value   TEXT,
    is_primary_key  INTEGER NOT NULL DEFAULT 0,
    description     TEXT,

    UNIQUE (object_id, column_name),

    FOREIGN KEY (object_id)
        REFERENCES dictionary_objects(id)
        ON DELETE CASCADE
)
"""

_CREATE_FOREIGN_KEYS_TABLE = """
CREATE TABLE IF NOT EXISTS dictionary_foreign_keys (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    object_id           INTEGER NOT NULL,
    constraint_name     TEXT,
    ordinal_position    INTEGER NOT NULL,
    column_name         TEXT NOT NULL,
    referenced_schema   TEXT,
    referenced_table    TEXT NOT NULL,
    referenced_column   TEXT NOT NULL,

    FOREIGN KEY (object_id)
        REFERENCES dictionary_objects(id)
        ON DELETE CASCADE
)
"""

_CREATE_INDEXES = (
    """CREATE INDEX IF NOT EXISTS idx_dictionary_objects_connection
       ON dictionary_objects(connection_id)""",
    """CREATE INDEX IF NOT EXISTS idx_dictionary_columns_object
       ON dictionary_columns(object_id)""",
    """CREATE INDEX IF NOT EXISTS idx_dictionary_foreign_keys_object
       ON dictionary_foreign_keys(object_id)""",
)


class DataDictionaryRepository:
    """Gestion permanente du dictionnaire. Chaque opération ouvre sa connexion SQLite."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = (
            Path(db_path)
            if db_path is not None
            else DEFAULT_DATA_DIR / DEFAULT_DB_NAME
        )

    @property
    def db_path(self) -> Path:
        """Chemin de la base SQLite interne."""
        return self._db_path

    def initialize(self) -> None:
        """Crée les tables si elles n'existent pas, sans toucher aux données."""
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)

            with self._connect() as db:
                db.execute(_CREATE_OBJECTS_TABLE)
                db.execute(_CREATE_COLUMNS_TABLE)
                db.execute(_CREATE_FOREIGN_KEYS_TABLE)
                for statement in _CREATE_INDEXES:
                    db.execute(statement)

            logger.info("Dépôt du dictionnaire initialisé.")

        except (OSError, sqlite3.Error) as exc:
            logger.error("Initialisation du dictionnaire impossible : %s",
                         type(exc).__name__)
            raise DataDictionaryError(
                "Initialisation du dictionnaire impossible."
            ) from None

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Connexion SQLite : commit en cas de succès, rollback sinon, toujours fermée."""
        with closing(sqlite3.connect(self._db_path, timeout=SQLITE_TIMEOUT)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat(timespec="seconds")

    # ------------------------------------------------------------------
    # Synchronisation
    # ------------------------------------------------------------------
    def save_exploration(self, exploration: dict) -> dict:
        """
        Synchronise le dictionnaire avec le résultat d'explore_database(),
        dans une transaction unique. Les descriptions métier sont conservées.
        """
        if not isinstance(exploration, dict):
            raise DataDictionaryError("Les données d'exploration sont invalides.")

        connection_id = exploration.get("connectionId")
        schemas = exploration.get("schemas")

        if not isinstance(connection_id, str) or not connection_id.strip():
            raise DataDictionaryError("L'identifiant de connexion est obligatoire.")
        if not isinstance(schemas, list):
            raise DataDictionaryError("La liste des schémas est invalide.")

        connection_id = connection_id.strip()
        now = self._now()
        seen_objects: set[int] = set()
        column_count = 0
        foreign_key_count = 0

        try:
            with self._connect() as db:
                # Verrou d'écriture dès le départ : lecture et écriture cohérentes.
                db.execute("BEGIN IMMEDIATE")

                existing = {
                    row["id"] for row in db.execute(
                        "SELECT id FROM dictionary_objects WHERE connection_id = ?",
                        (connection_id,),
                    )
                }

                for schema in schemas:
                    if not isinstance(schema, dict) or not isinstance(schema.get("name"), str):
                        raise DataDictionaryError("Un schéma contient des données invalides.")

                    for collection, object_type in (("tables", "table"), ("views", "view")):
                        objects = schema.get(collection, [])
                        if not isinstance(objects, list):
                            raise DataDictionaryError("Liste des objets invalide.")

                        for obj in objects:
                            object_id = self._upsert_object(
                                db, connection_id, schema["name"], object_type, obj, now
                            )
                            seen_objects.add(object_id)
                            column_count += self._sync_columns(db, object_id, obj["columns"])
                            foreign_key_count += self._replace_foreign_keys(
                                db, object_id,
                                obj.get("foreignKeys", []) if object_type == "table" else [],
                            )

                if existing and not seen_objects:
                    raise DataDictionaryError(
                        "L'exploration ne contient aucun objet : le dictionnaire "
                        "existant est conservé. Vérifiez les droits du compte."
                    )

                obsolete = existing - seen_objects
                db.executemany(
                    "DELETE FROM dictionary_objects WHERE id = ?",
                    [(object_id,) for object_id in obsolete],
                )

        except sqlite3.Error as exc:
            logger.error("Enregistrement de l'exploration impossible : %s",
                         type(exc).__name__)
            raise DataDictionaryError(
                "Enregistrement de l'exploration impossible."
            ) from None

        return {
            "connectionId": connection_id,
            "objectCount": len(seen_objects),
            "columnCount": column_count,
            "foreignKeyCount": foreign_key_count,
            "removedObjectCount": len(obsolete),
            "success": True,
        }

    @staticmethod
    def _upsert_object(db, connection_id, schema_name, object_type, obj, now) -> int:
        if (
            not isinstance(obj, dict)
            or not isinstance(obj.get("name"), str)
            or not obj["name"].strip()
            or not isinstance(obj.get("columns"), list)
        ):
            raise DataDictionaryError("Structure de table ou de vue invalide.")

        key = (connection_id, schema_name, obj["name"], object_type)
        db.execute(
            """
            INSERT INTO dictionary_objects
                (connection_id, schema_name, object_name, object_type, synced_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (connection_id, schema_name, object_name, object_type)
            DO UPDATE SET synced_at = excluded.synced_at
            """,
            (*key, now),
        )
        return db.execute(
            """
            SELECT id FROM dictionary_objects
            WHERE connection_id = ? AND schema_name = ?
              AND object_name = ? AND object_type = ?
            """,
            key,
        ).fetchone()["id"]

    @staticmethod
    def _sync_columns(db, object_id: int, columns: list) -> int:
        names: set[str] = set()

        for position, column in enumerate(columns, start=1):
            if not isinstance(column, dict) or not isinstance(column.get("name"), str):
                raise DataDictionaryError("Colonne invalide.")

            default = column.get("default")
            names.add(column["name"])
            db.execute(
                """
                INSERT INTO dictionary_columns
                    (object_id, ordinal_position, column_name, data_type,
                     nullable, default_value, is_primary_key)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (object_id, column_name)
                DO UPDATE SET
                    ordinal_position = excluded.ordinal_position,
                    data_type        = excluded.data_type,
                    nullable         = excluded.nullable,
                    default_value    = excluded.default_value,
                    is_primary_key   = excluded.is_primary_key
                """,
                (
                    object_id, position, column["name"],
                    str(column.get("type", "UNKNOWN")),
                    int(bool(column.get("nullable", True))),
                    None if default is None else str(default),
                    int(bool(column.get("primaryKey", False))),
                ),
            )

        stored = db.execute(
            "SELECT id, column_name FROM dictionary_columns WHERE object_id = ?",
            (object_id,),
        ).fetchall()
        db.executemany(
            "DELETE FROM dictionary_columns WHERE id = ?",
            [(row["id"],) for row in stored if row["column_name"] not in names],
        )
        return len(names)

    @staticmethod
    def _replace_foreign_keys(db, object_id: int, foreign_keys: list) -> int:
        if not isinstance(foreign_keys, list):
            raise DataDictionaryError("Liste des clés étrangères invalide.")

        db.execute("DELETE FROM dictionary_foreign_keys WHERE object_id = ?", (object_id,))
        count = 0

        for fk in foreign_keys:
            if not isinstance(fk, dict):
                raise DataDictionaryError("Clé étrangère invalide.")

            sources = fk.get("constrained_columns") or []
            targets = fk.get("referred_columns") or []
            if len(sources) != len(targets):
                raise DataDictionaryError("Relation entre colonnes incohérente.")

            for position, (source, target) in enumerate(zip(sources, targets), start=1):
                db.execute(
                    """
                    INSERT INTO dictionary_foreign_keys
                        (object_id, constraint_name, ordinal_position, column_name,
                         referenced_schema, referenced_table, referenced_column)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (object_id, fk.get("name"), position, source,
                     fk.get("referred_schema"), fk.get("referred_table"), target),
                )
                count += 1

        return count

    # ------------------------------------------------------------------
    # Descriptions métier
    # ------------------------------------------------------------------
    def update_table_description(
        self, connection_id: str, schema_name: str, object_name: str,
        object_type: str, description: str,
    ) -> None:
        """Enregistre la description d'une table ou d'une vue (vide = effacée)."""
        self._update_description(
            """
            UPDATE dictionary_objects SET description = ?
            WHERE connection_id = ? AND schema_name = ?
              AND object_name = ? AND object_type = ?
            """,
            (self._clean_description(description), connection_id,
             schema_name, object_name, object_type),
        )

    def update_column_description(
        self, connection_id: str, schema_name: str, object_name: str,
        object_type: str, column_name: str, description: str,
    ) -> None:
        """Enregistre la description d'une colonne (vide = effacée)."""
        self._update_description(
            """
            UPDATE dictionary_columns SET description = ?
            WHERE column_name = ? AND object_id = (
                SELECT id FROM dictionary_objects
                WHERE connection_id = ? AND schema_name = ?
                  AND object_name = ? AND object_type = ?
            )
            """,
            (self._clean_description(description), column_name, connection_id,
             schema_name, object_name, object_type),
        )

    @staticmethod
    def _clean_description(description: object) -> str | None:
        if not isinstance(description, str):
            raise DataDictionaryError("La description est invalide.")
        return description.strip() or None

    def _update_description(self, statement: str, values: tuple) -> None:
        try:
            with self._connect() as db:
                if db.execute(statement, values).rowcount != 1:
                    raise DataDictionaryError(
                        "Élément introuvable dans le dictionnaire. Actualisez la page."
                    )
        except sqlite3.Error as exc:
            logger.error("Enregistrement de la description impossible : %s",
                         type(exc).__name__)
            raise DataDictionaryError(
                "Enregistrement de la description impossible."
            ) from None

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------
    def get_exploration(self, connection_id: str) -> dict:
        """Retourne le dictionnaire complet d'une connexion."""
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise DataDictionaryError("L'identifiant de connexion est invalide.")

        connection_id = connection_id.strip()

        try:
            with self._connect() as db:
                objects = db.execute(
                    """
                    SELECT * FROM dictionary_objects
                    WHERE connection_id = ?
                    ORDER BY schema_name, object_type, object_name
                    """,
                    (connection_id,),
                ).fetchall()

                schemas: dict[str, dict] = {}

                for obj in objects:
                    schema_name = obj["schema_name"]
                    schema = schemas.setdefault(
                        schema_name, {"name": schema_name, "tables": [], "views": []}
                    )

                    columns = [
                        {
                            "name": row["column_name"],
                            "type": row["data_type"],
                            "nullable": bool(row["nullable"]),
                            "default": row["default_value"],
                            "primaryKey": bool(row["is_primary_key"]),
                            "description": row["description"],
                        }
                        for row in db.execute(
                            "SELECT * FROM dictionary_columns WHERE object_id = ? "
                            "ORDER BY ordinal_position",
                            (obj["id"],),
                        )
                    ]

                    info = {
                        "name": obj["object_name"],
                        "schema": schema_name,
                        "type": obj["object_type"],
                        "description": obj["description"],
                        "syncedAt": obj["synced_at"],
                        "columns": columns,
                    }

                    if obj["object_type"] == "table":
                        info["foreignKeys"] = [
                            {
                                "name": row["constraint_name"],
                                "column": row["column_name"],
                                "referred_schema": row["referenced_schema"],
                                "referred_table": row["referenced_table"],
                                "referred_column": row["referenced_column"],
                            }
                            for row in db.execute(
                                "SELECT * FROM dictionary_foreign_keys WHERE object_id = ? "
                                "ORDER BY constraint_name, ordinal_position",
                                (obj["id"],),
                            )
                        ]
                        info["primaryKeys"] = [
                            c["name"] for c in columns if c["primaryKey"]
                        ]
                        schema["tables"].append(info)
                    else:
                        schema["views"].append(info)

        except sqlite3.Error as exc:
            logger.error("Lecture du dictionnaire impossible : %s", type(exc).__name__)
            raise DataDictionaryError("Lecture du dictionnaire impossible.") from None

        result = list(schemas.values())
        return {
            "connectionId": connection_id,
            "schemas": result,
            "tableCount": sum(len(s["tables"]) for s in result),
            "viewCount": sum(len(s["views"]) for s in result),
        }

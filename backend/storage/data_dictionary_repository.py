
"""
AI Data Assistant - Dépôt du dictionnaire de données.

Rôle :
    - stocker les métadonnées des bases externes ;
    - conserver les tables et les vues explorées ;
    - conserver les colonnes et leurs propriétés ;
    - conserver les relations entre les tables ;
    - permettre l'ajout de descriptions métier.

Les données sont stockées dans la base SQLite interne :
    data/ai_data_assistant.db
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

# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_NAME = "ai_data_assistant.db"

SQLITE_TIMEOUT = 10


# ----------------------------------------------------------------------
# Exceptions
# ----------------------------------------------------------------------

class DataDictionaryError(Exception):
    """Erreur contrôlée du dépôt du dictionnaire de données."""


# ----------------------------------------------------------------------
# Structure SQLite
# ----------------------------------------------------------------------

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

    UNIQUE (
        connection_id,
        schema_name,
        object_name,
        object_type
    )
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
    """
    CREATE INDEX IF NOT EXISTS idx_dictionary_objects_connection
    ON dictionary_objects(connection_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_dictionary_columns_object
    ON dictionary_columns(object_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_dictionary_foreign_keys_object
    ON dictionary_foreign_keys(object_id)
    """,
)


# ======================================================================
# Dépôt
# ======================================================================

class DataDictionaryRepository:
    """
    Gestion permanente du dictionnaire de données.

    Chaque opération ouvre sa propre connexion SQLite.
    """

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

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """
        Crée les tables du dictionnaire si elles n'existent pas.

        Ne supprime et ne modifie aucune donnée existante.
        """

        try:
            self._db_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with self._connect() as db:
                db.execute("PRAGMA foreign_keys = ON")

                db.execute(_CREATE_OBJECTS_TABLE)
                db.execute(_CREATE_COLUMNS_TABLE)
                db.execute(_CREATE_FOREIGN_KEYS_TABLE)

                for statement in _CREATE_INDEXES:
                    db.execute(statement)

            logger.info("Dépôt du dictionnaire initialisé.")

        except (OSError, sqlite3.Error) as exc:
            logger.error(
                "Initialisation du dictionnaire impossible : %s",
                type(exc).__name__,
            )
            raise DataDictionaryError(
                "Initialisation du dictionnaire impossible."
            ) from None

    # ------------------------------------------------------------------
    # Accès à SQLite
    # ------------------------------------------------------------------

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """
        Ouvre une connexion SQLite et garantit sa fermeture.
        Valide la transaction en cas de succès et l'annule en cas d'erreur.
        """

        with closing(
            sqlite3.connect(
                self._db_path,
                timeout=SQLITE_TIMEOUT,
            )
        ) as db:

            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")

            try:
                yield db
                db.commit()

            except BaseException:
                db.rollback()
                raise

    # ------------------------------------------------------------------
    # Méthode interne : date UTC
    # ------------------------------------------------------------------

    @staticmethod
    def _now() -> str:
        """Retourne la date et l'heure actuelles en UTC."""
        return datetime.now(UTC).isoformat(timespec="seconds")


    # ------------------------------------------------------------------
    # Enregistrement d'une exploration
    # ------------------------------------------------------------------

    def save_exploration(self, exploration: dict) -> dict:
        """
        Enregistre les métadonnées issues de explore_database().

        Les objets, colonnes et clés étrangères sont enregistrés
        dans une transaction unique.

        Les descriptions métier existantes sont conservées.
        """

        if not isinstance(exploration, dict):
            raise DataDictionaryError(
                "Les données d'exploration sont invalides."
            )

        connection_id = exploration.get("connectionId")
        schemas = exploration.get("schemas")

        if not isinstance(connection_id, str) or not connection_id.strip():
            raise DataDictionaryError(
                "L'identifiant de connexion est obligatoire."
            )

        if not isinstance(schemas, list):
            raise DataDictionaryError(
                "La liste des schémas est invalide."
            )

        connection_id = connection_id.strip()
        now = self._now()

        object_count = 0
        column_count = 0
        foreign_key_count = 0

        try:
            with self._connect() as db:

                for schema in schemas:

                    if not isinstance(schema, dict):
                        raise DataDictionaryError(
                            "Un schéma contient des données invalides."
                        )

                    schema_name = schema.get("name")

                    if not isinstance(schema_name, str):
                        raise DataDictionaryError(
                            "Nom de schéma invalide."
                        )

                    for collection_name, object_type in (
                        ("tables", "table"),
                        ("views", "view"),
                    ):

                        objects = schema.get(collection_name, [])

                        if not isinstance(objects, list):
                            raise DataDictionaryError(
                                "Liste des objets invalide."
                            )

                        for obj in objects:

                            if not isinstance(obj, dict):
                                raise DataDictionaryError(
                                    "Objet de base de données invalide."
                                )

                            object_name = obj.get("name")
                            columns = obj.get("columns", [])

                            if (
                                not isinstance(object_name, str)
                                or not object_name.strip()
                                or not isinstance(columns, list)
                            ):
                                raise DataDictionaryError(
                                    "Structure de table ou de vue invalide."
                                )

                            db.execute(
                                """
                                INSERT INTO dictionary_objects (
                                    connection_id,
                                    schema_name,
                                    object_name,
                                    object_type,
                                    synced_at
                                )
                                VALUES (?, ?, ?, ?, ?)

                                ON CONFLICT (
                                    connection_id,
                                    schema_name,
                                    object_name,
                                    object_type
                                )
                                DO UPDATE SET
                                    synced_at = excluded.synced_at
                                """,
                                (
                                    connection_id,
                                    schema_name,
                                    object_name,
                                    object_type,
                                    now,
                                ),
                            )

                            row = db.execute(
                                """
                                SELECT id
                                FROM dictionary_objects
                                WHERE connection_id = ?
                                  AND schema_name = ?
                                  AND object_name = ?
                                  AND object_type = ?
                                """,
                                (
                                    connection_id,
                                    schema_name,
                                    object_name,
                                    object_type,
                                ),
                            ).fetchone()

                            object_id = row["id"]
                            object_count += 1

                            for position, column in enumerate(columns, start=1):

                                if not isinstance(column, dict):
                                    raise DataDictionaryError(
                                        "Colonne invalide."
                                    )

                                column_name = column.get("name")

                                if not isinstance(column_name, str):
                                    raise DataDictionaryError(
                                        "Nom de colonne invalide."
                                    )

                                nullable = int(
                                    bool(column.get("nullable", True))
                                )

                                primary_key = int(
                                    bool(column.get("primaryKey", False))
                                )

                                default_value = column.get("default")

                                db.execute(
                                    """
                                    INSERT INTO dictionary_columns (
                                        object_id,
                                        ordinal_position,
                                        column_name,
                                        data_type,
                                        nullable,
                                        default_value,
                                        is_primary_key
                                    )
                                    VALUES (?, ?, ?, ?, ?, ?, ?)

                                    ON CONFLICT (object_id, column_name)
                                    DO UPDATE SET
                                        ordinal_position = excluded.ordinal_position,
                                        data_type = excluded.data_type,
                                        nullable = excluded.nullable,
                                        default_value = excluded.default_value,
                                        is_primary_key = excluded.is_primary_key
                                    """,
                                    (
                                        object_id,
                                        position,
                                        column_name,
                                        str(column.get("type", "UNKNOWN")),
                                        nullable,
                                        (
                                            str(default_value)
                                            if default_value is not None
                                            else None
                                        ),
                                        primary_key,
                                    ),
                                )

                                column_count += 1

                            # Les relations sont enregistrées pour les tables.
                            if object_type == "table":

                                foreign_keys = obj.get("foreignKeys", [])

                                if not isinstance(foreign_keys, list):
                                    raise DataDictionaryError(
                                        "Liste des clés étrangères invalide."
                                    )

                                for fk in foreign_keys:

                                    if not isinstance(fk, dict):
                                        raise DataDictionaryError(
                                            "Clé étrangère invalide."
                                        )

                                    constrained_columns = (
                                        fk.get("constrained_columns") or []
                                    )

                                    referred_columns = (
                                        fk.get("referred_columns") or []
                                    )

                                    if (
                                        len(constrained_columns)
                                        != len(referred_columns)
                                    ):
                                        raise DataDictionaryError(
                                            "Relation entre colonnes incohérente."
                                        )

                                    for position, (
                                        source_column,
                                        target_column,
                                    ) in enumerate(
                                        zip(
                                            constrained_columns,
                                            referred_columns,
                                        ),
                                        start=1,
                                    ):

                                        db.execute(
                                            """
                                            INSERT INTO dictionary_foreign_keys (
                                                object_id,
                                                constraint_name,
                                                ordinal_position,
                                                column_name,
                                                referenced_schema,
                                                referenced_table,
                                                referenced_column
                                            )
                                            VALUES (?, ?, ?, ?, ?, ?, ?)
                                            """,
                                            (
                                                object_id,
                                                fk.get("name"),
                                                position,
                                                source_column,
                                                fk.get("referred_schema"),
                                                fk.get("referred_table"),
                                                target_column,
                                            ),
                                        )

                                        foreign_key_count += 1

                return {
                    "connectionId": connection_id,
                    "objectCount": object_count,
                    "columnCount": column_count,
                    "foreignKeyCount": foreign_key_count,
                    "success": True,
                }

        except DataDictionaryError:
            raise

        except sqlite3.Error as exc:
            logger.error(
                "Enregistrement de l'exploration impossible : %s",
                type(exc).__name__,
            )

            raise DataDictionaryError(
                "Enregistrement de l'exploration impossible."
            ) from None


            # ------------------------------------------------------------------
            # Lecture du dictionnaire
            # ------------------------------------------------------------------

    def get_exploration(self, connection_id: str) -> dict:
        """
        Récupère le dictionnaire complet d'une connexion.

        Retourne les schémas, tables, vues, colonnes,
        clés primaires et clés étrangères.
        """

        if not isinstance(connection_id, str) or not connection_id.strip():
            raise DataDictionaryError(
                "L'identifiant de connexion est invalide."
            )

        connection_id = connection_id.strip()

        try:
            with self._connect() as db:

                objects = db.execute(
                    """
                    SELECT *
                    FROM dictionary_objects
                    WHERE connection_id = ?
                    ORDER BY schema_name, object_type, object_name
                    """,
                    (connection_id,),
                ).fetchall()

                schemas = {}

                for obj in objects:

                    schema_name = obj["schema_name"]

                    if schema_name not in schemas:
                        schemas[schema_name] = {
                            "name": schema_name,
                            "tables": [],
                            "views": [],
                        }

                    columns = db.execute(
                        """
                        SELECT *
                        FROM dictionary_columns
                        WHERE object_id = ?
                        ORDER BY ordinal_position
                        """,
                        (obj["id"],),
                    ).fetchall()

                    object_columns = [
                        {
                            "name": column["column_name"],
                            "type": column["data_type"],
                            "nullable": bool(column["nullable"]),
                            "default": column["default_value"],
                            "primaryKey": bool(column["is_primary_key"]),
                            "description": column["description"],
                        }
                        for column in columns
                    ]

                    object_info = {
                        "name": obj["object_name"],
                        "schema": schema_name,
                        "type": obj["object_type"],
                        "description": obj["description"],
                        "columns": object_columns,
                    }

                    if obj["object_type"] == "table":

                        foreign_keys = db.execute(
                            """
                            SELECT *
                            FROM dictionary_foreign_keys
                            WHERE object_id = ?
                            ORDER BY constraint_name, ordinal_position
                            """,
                            (obj["id"],),
                        ).fetchall()

                        object_info["foreignKeys"] = [
                            {
                                "name": fk["constraint_name"],
                                "column": fk["column_name"],
                                "referred_schema": fk["referenced_schema"],
                                "referred_table": fk["referenced_table"],
                                "referred_column": fk["referenced_column"],
                            }
                            for fk in foreign_keys
                        ]

                        object_info["primaryKeys"] = [
                            column["name"]
                            for column in object_columns
                            if column["primaryKey"]
                        ]

                    collection = (
                        "tables"
                        if obj["object_type"] == "table"
                        else "views"
                    )

                    schemas[schema_name][collection].append(object_info)

                result_schemas = list(schemas.values())

                return {
                    "connectionId": connection_id,
                    "schemas": result_schemas,
                    "tableCount": sum(
                        len(schema["tables"])
                        for schema in result_schemas
                    ),
                    "viewCount": sum(
                        len(schema["views"])
                        for schema in result_schemas
                    ),
                }

        except sqlite3.Error as exc:
            logger.error(
                "Lecture du dictionnaire impossible : %s",
                type(exc).__name__,
            )

            raise DataDictionaryError(
                "Lecture du dictionnaire impossible."
            ) from None

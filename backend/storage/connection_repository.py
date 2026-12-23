"""
AI Data Assistant - Dépôt des connexions (backend/storage/connection_repository.py)

Rôle :
    - stocker de façon permanente les connexions aux bases de données dans
      une base SQLite interne (data/ai_data_assistant.db) ;
    - fournir des opérations simples : initialiser, enregistrer, lire, supprimer.

Sécurité :
    - SEULES les informations non sensibles sont enregistrées (liste blanche) ;
    - les mots de passe, clés API, jetons et tout autre secret sont refusés
      ou ignorés, et ne sont jamais écrits sur le disque par ce module ;
    - toutes les requêtes SQL sont paramétrées (aucune concaténation de valeurs) ;
    - les messages d'erreur ne contiennent jamais les valeurs reçues.

Les secrets doivent être confiés à un coffre sécurisé (par exemple le
trousseau du système), géré par un autre module.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

__all__ = [
    "ConnectionRepository",
    "RepositoryError",
    "InvalidConnectionError",
    "SensitiveDataError",
]

logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# Emplacements par défaut
# ----------------------------------------------------------------------
# Racine du projet : ce fichier est dans <racine>/backend/storage/.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_NAME = "ai_data_assistant.db"

# Délai d'attente (secondes) si la base est verrouillée par un autre accès.
SQLITE_TIMEOUT = 10

# ----------------------------------------------------------------------
# Champs : correspondance entre le dictionnaire (côté application) et les
# colonnes de la table. Seuls ces champs peuvent être enregistrés.
# ----------------------------------------------------------------------
_FIELD_TO_COLUMN: dict[str, str] = {
    "id": "id",
    "name": "name",
    "mode": "mode",
    "type": "type",
    "host": "host",
    "port": "port",
    "database": "database_name",
    "username": "username",
    "filePath": "file_path",
}

# Champs facultatifs (peuvent être absents ou vides).
_OPTIONAL_FIELDS = ("host", "port", "database", "username", "filePath")

# Champs calculés ou purement visuels, fournis par l'interface : ignorés sans erreur.
_IGNORED_FIELDS = frozenset({
    "location", "status", "statusMessage", "hasPassword",
    "keepExistingPassword", "createdAt", "updatedAt",
})

# Fragments de noms de clés considérés comme sensibles : leur présence provoque un refus.
_SENSITIVE_KEY_PARTS = (
    "password", "passwd", "pwd", "secret", "token",
    "apikey", "api_key", "credential", "connectionstring", "connection_string",
)

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS saved_connections (
    id            TEXT PRIMARY KEY NOT NULL,
    name          TEXT NOT NULL,
    mode          TEXT NOT NULL,
    type          TEXT NOT NULL,
    host          TEXT,
    port          INTEGER,
    database_name TEXT,
    username      TEXT,
    file_path     TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
)
"""


# ======================================================================
# Exceptions contrôlées
# ======================================================================
class RepositoryError(Exception):
    """Erreur de base du module (accès à la base interne impossible, par exemple)."""


class InvalidConnectionError(RepositoryError):
    """La connexion fournie est incomplète ou incohérente."""


class SensitiveDataError(InvalidConnectionError):
    """La connexion contient un champ sensible (mot de passe, clé API...) : refusée."""


# ======================================================================
# Dépôt
# ======================================================================
class ConnectionRepository:
    """
    Dépôt permanent des connexions, basé sur sqlite3.

    Chaque opération ouvre sa propre connexion SQLite, puis la ferme : la
    classe peut donc être utilisée depuis plusieurs threads sans partage
    d'objet de connexion.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        """
        Prépare le dépôt. `db_path` est facultatif : par défaut, la base est
        data/ai_data_assistant.db à la racine du projet.
        Appelez ensuite initialize() pour créer le dossier et la table.
        """
        self._db_path = Path(db_path) if db_path is not None else DEFAULT_DATA_DIR / DEFAULT_DB_NAME

    @property
    def db_path(self) -> Path:
        """Chemin du fichier de base interne."""
        return self._db_path

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------
    def initialize(self) -> None:
        """Crée le dossier data/ et la base si besoin, puis la table saved_connections."""
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as connection:
                connection.execute(_CREATE_TABLE_SQL)
        except (OSError, sqlite3.Error) as exc:
            raise self._wrap("Initialisation de la base interne impossible", exc) from exc

    # ------------------------------------------------------------------
    # Enregistrement
    # ------------------------------------------------------------------
    def save(self, connection: Mapping[str, Any]) -> dict[str, Any]:
        """
        Enregistre une nouvelle connexion ou actualise une connexion existante
        (même identifiant). Retourne l'enregistrement tel qu'il est stocké.

        Lève SensitiveDataError si un champ sensible est présent, et
        InvalidConnectionError si la connexion est incomplète.
        """
        values = self._validate(connection)
        now = self._now()

        try:
            with self._connect() as db:
                # created_at n'est écrit qu'à l'insertion : l'UPDATE du upsert ne le touche pas.
                db.execute(
                    """
                    INSERT INTO saved_connections
                        (id, name, mode, type, host, port, database_name,
                         username, file_path, created_at, updated_at)
                    VALUES
                        (:id, :name, :mode, :type, :host, :port, :database_name,
                         :username, :file_path, :now, :now)
                    ON CONFLICT(id) DO UPDATE SET
                        name          = excluded.name,
                        mode          = excluded.mode,
                        type          = excluded.type,
                        host          = excluded.host,
                        port          = excluded.port,
                        database_name = excluded.database_name,
                        username      = excluded.username,
                        file_path     = excluded.file_path,
                        updated_at    = excluded.updated_at
                    """,
                    {**values, "now": now},
                )
                row = db.execute(
                    "SELECT * FROM saved_connections WHERE id = ?", (values["id"],)
                ).fetchone()
        except sqlite3.Error as exc:
            raise self._wrap("Enregistrement de la connexion impossible", exc) from exc

        return self._row_to_dict(row)

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------
    def get_all(self) -> list[dict[str, Any]]:
        """Retourne toutes les connexions, de la plus ancienne à la plus récente."""
        try:
            with self._connect() as db:
                rows = db.execute(
                    "SELECT * FROM saved_connections ORDER BY created_at, name"
                ).fetchall()
        except sqlite3.Error as exc:
            raise self._wrap("Lecture des connexions impossible", exc) from exc
        return [self._row_to_dict(row) for row in rows]

    def get_by_id(self, connection_id: str) -> dict[str, Any] | None:
        """Retourne la connexion correspondant à l'identifiant, ou None si elle n'existe pas."""
        clean_id = self._clean_id(connection_id)
        try:
            with self._connect() as db:
                row = db.execute(
                    "SELECT * FROM saved_connections WHERE id = ?", (clean_id,)
                ).fetchone()
        except sqlite3.Error as exc:
            raise self._wrap("Lecture de la connexion impossible", exc) from exc
        return self._row_to_dict(row) if row is not None else None

    # ------------------------------------------------------------------
    # Suppression
    # ------------------------------------------------------------------
    def delete(self, connection_id: str) -> bool:
        """Supprime une connexion. Retourne True si elle existait, False sinon."""
        clean_id = self._clean_id(connection_id)
        try:
            with self._connect() as db:
                cursor = db.execute("DELETE FROM saved_connections WHERE id = ?", (clean_id,))
                return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise self._wrap("Suppression de la connexion impossible", exc) from exc

    # ------------------------------------------------------------------
    # Méthodes internes : accès à la base
    # ------------------------------------------------------------------
    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """
        Ouvre une connexion SQLite, valide la transaction en cas de succès,
        l'annule en cas d'erreur, puis ferme toujours la connexion.
        (Le « with » natif de sqlite3 ne ferme pas la connexion.)
        """
        with closing(sqlite3.connect(self._db_path, timeout=SQLITE_TIMEOUT)) as db:
            db.row_factory = sqlite3.Row
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _wrap(message: str, exc: Exception) -> RepositoryError:
        """
        Crée une erreur contrôlée. Seul le type de l'erreur d'origine est
        journalisé : le détail pourrait contenir des valeurs saisies.
        """
        logger.error("%s : %s", message, type(exc).__name__)
        return RepositoryError(f"{message}.")

    # ------------------------------------------------------------------
    # Méthodes internes : validation
    # ------------------------------------------------------------------
    @staticmethod
    def _now() -> str:
        """Date et heure actuelles (UTC), au format ISO 8601."""
        return datetime.now(UTC).isoformat(timespec="seconds")

    @staticmethod
    def _clean_id(connection_id: object) -> str:
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise InvalidConnectionError("L'identifiant de la connexion est invalide.")
        return connection_id.strip()

    @staticmethod
    def _assert_no_sensitive_data(connection: Mapping[str, Any]) -> None:
        """Refuse la connexion si une clé évoque un secret. Seule la clé est citée, jamais la valeur."""
        for key in connection:
            normalized = str(key).lower().replace("-", "").replace(" ", "")
            if any(part.replace("_", "") in normalized.replace("_", "")
                   for part in _SENSITIVE_KEY_PARTS):
                raise SensitiveDataError(
                    f"Le champ « {key} » est sensible et ne peut pas être enregistré "
                    "dans la base interne. Conservez-le dans un coffre sécurisé."
                )

    @classmethod
    def _validate(cls, connection: Mapping[str, Any]) -> dict[str, Any]:
        """
        Vérifie la connexion et retourne les valeurs prêtes à être écrites,
        sous forme de paramètres nommés (clés = noms de colonnes).
        """
        if not isinstance(connection, Mapping):
            raise InvalidConnectionError("La connexion doit être un dictionnaire.")

        # 1. Aucun secret, même vide.
        cls._assert_no_sensitive_data(connection)

        # 2. Liste blanche : tout champ inconnu est refusé, sauf les champs
        #    purement visuels envoyés par l'interface (ignorés).
        unknown = [k for k in connection if k not in _FIELD_TO_COLUMN and k not in _IGNORED_FIELDS]
        if unknown:
            raise InvalidConnectionError(
                "Champ(s) non autorisé(s) : " + ", ".join(sorted(str(k) for k in unknown)) + "."
            )

        # 3. Champs obligatoires.
        connection_id = cls._clean_id(connection.get("id"))
        name = cls._required_text(connection, "name", "Le nom de la connexion est obligatoire.")
        mode = cls._required_text(connection, "mode", "Le mode de connexion est obligatoire.").lower()
        db_type = cls._required_text(connection, "type", "Le type de connexion est obligatoire.").lower()

        # 4. Champs facultatifs.
        optional = {field: cls._optional_value(connection, field) for field in _OPTIONAL_FIELDS}

        return {
            "id": connection_id,
            "name": name,
            "mode": mode,
            "type": db_type,
            "host": optional["host"],
            "port": cls._parse_port(optional["port"]),
            "database_name": optional["database"],
            "username": optional["username"],
            "file_path": optional["filePath"],
        }

    @staticmethod
    def _required_text(connection: Mapping[str, Any], key: str, error: str) -> str:
        value = connection.get(key)
        if not isinstance(value, str) or not value.strip():
            raise InvalidConnectionError(error)
        return value.strip()

    @staticmethod
    def _optional_value(connection: Mapping[str, Any], key: str) -> Any:
        """Valeur facultative : texte nettoyé, ou None si absente ou vide."""
        value = connection.get(key)
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @staticmethod
    def _parse_port(value: Any) -> int | None:
        """Port validé (1 à 65535) ou None s'il est absent."""
        if value is None:
            return None
        if isinstance(value, bool):
            raise InvalidConnectionError("Le port est invalide.")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise InvalidConnectionError("Le port doit être un nombre entier.") from None
        if not number.is_integer() or not 1 <= number <= 65535:
            raise InvalidConnectionError("Le port doit être un entier entre 1 et 65535.")
        return int(number)

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        """
        Convertit une ligne en dictionnaire, avec les noms de champs de
        l'application (database, filePath, createdAt...), compatibles avec
        la configuration manipulée par le reste du projet.
        """
        return {
            "id": row["id"],
            "name": row["name"],
            "mode": row["mode"],
            "type": row["type"],
            "host": row["host"],
            "port": row["port"],
            "database": row["database_name"],
            "username": row["username"],
            "filePath": row["file_path"],
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
        }

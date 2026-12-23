
"""
AI Data Assistant - Gestionnaire de connexions
Fichier : backend/database/connection_manager.py

Gestion des connexions natives PostgreSQL, MySQL, SQL Server et SQLite.
Compatible avec SQLAlchemy 2.x.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote, quote_plus

from sqlalchemy import create_engine, text, inspect as sqlalchemy_inspect
from sqlalchemy.engine import URL, Engine
from sqlalchemy.pool import NullPool

__all__ = [
    "ConnectionManager",
    "ConnectionTestResult",
    "ConnectionManagerError",
    "UnsupportedDatabaseError",
    "InvalidConfigurationError",
    "DriverNotInstalledError",
]

logger = logging.getLogger(__name__)

TEST_QUERY = "SELECT 1"
DEFAULT_CONNECT_TIMEOUT = 10
DEFAULT_SQLSERVER_ODBC_DRIVER = "ODBC Driver 18 for SQL Server"
MAX_DETAIL_LENGTH = 300
SQLITE_HEADER = b"SQLite format 3\x00"


# ======================================================================
# Exceptions
# ======================================================================

class ConnectionManagerError(Exception):
    code = "connection_error"

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        if code is not None:
            self.code = code


class UnsupportedDatabaseError(ConnectionManagerError):
    code = "unsupported_type"


class InvalidConfigurationError(ConnectionManagerError):
    code = "invalid_config"


class DriverNotInstalledError(ConnectionManagerError):
    code = "driver_missing"


# ======================================================================
# Résultat du test
# ======================================================================

@dataclass(frozen=True)
class ConnectionTestResult:
    success: bool
    message: str
    error_code: str | None = None
    technical_detail: str | None = None
    duration_ms: int = 0
    connection_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "connectionId": self.connection_id,
            "success": self.success,
            "status": "connected" if self.success else "error",
            "message": self.message,
            "errorCode": self.error_code,
            "technicalDetail": self.technical_detail,
            "durationMs": self.duration_ms,
        }


# ======================================================================
# Profils des bases de données
# ======================================================================

@dataclass(frozen=True)
class DatabaseProfile:
    key: str
    label: str
    drivername: str
    driver_package: str = ""
    default_port: int | None = None
    file_based: bool = False
    timeout_arg: str = ""
    default_query: Mapping[str, str] = field(default_factory=dict)


_PROFILES: dict[str, DatabaseProfile] = {
    "postgresql": DatabaseProfile(
        key="postgresql",
        label="PostgreSQL",
        drivername="postgresql+psycopg2",
        driver_package="psycopg2-binary",
        default_port=5432,
        timeout_arg="connect_timeout",
    ),
    "mysql": DatabaseProfile(
        key="mysql",
        label="MySQL",
        drivername="mysql+pymysql",
        driver_package="PyMySQL",
        default_port=3306,
        timeout_arg="connect_timeout",
        default_query={"charset": "utf8mb4"},
    ),
    "sqlserver": DatabaseProfile(
        key="sqlserver",
        label="SQL Server",
        drivername="mssql+pyodbc",
        driver_package="pyodbc",
        default_port=1433,
        timeout_arg="timeout",
        default_query={"driver": DEFAULT_SQLSERVER_ODBC_DRIVER},
    ),
    "sqlite": DatabaseProfile(
        key="sqlite",
        label="SQLite",
        drivername="sqlite",
        file_based=True,
        timeout_arg="timeout",
    ),
}


# ======================================================================
# Fonctions utilitaires
# ======================================================================

def _sanitize(message: object, secrets: list[str]) -> str:
    cleaned = " ".join(str(message).split())

    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "***")

    if len(cleaned) > MAX_DETAIL_LENGTH:
        cleaned = cleaned[:MAX_DETAIL_LENGTH] + "…"

    return cleaned


def _secrets_from(config: object) -> list[str]:
    if not isinstance(config, Mapping):
        return []

    password = config.get("password")

    if password is None or password == "":
        return []

    password = str(password)

    return list({
        password,
        quote(password, safe=""),
        quote_plus(password),
    })


def _classify_error(detail: str) -> tuple[str, str]:
    m = detail.lower()

    def has(*parts: str) -> bool:
        return any(part in m for part in parts)

    if has("timeout", "timed out"):
        return "timeout", "Délai d'attente dépassé : le serveur ne répond pas."

    if has("can't open lib", "data source name not found"):
        return (
            "odbc_driver_missing",
            "Le pilote ODBC demandé n'est pas installé sur cette machine."
        )

    if has(
        "unable to open database file",
        "file is not a database",
        "readonly database",
    ):
        return (
            "file_error",
            "Le fichier est illisible ou n'est pas une base SQLite valide."
        )

    if has("unknown database", "cannot open database") or (
        "does not exist" in m and "database" in m
    ):
        return (
            "database_not_found",
            "Base de données introuvable ou inaccessible avec ce compte."
        )

    if has(
        "could not connect",
        "connection refused",
        "can't connect",
        "could not translate host",
        "name or service not known",
        "getaddrinfo",
        "unknown mysql server host",
        "could not open a connection",
        "no route to host",
        "network-related",
    ):
        return (
            "network",
            "Impossible de joindre le serveur. Vérifiez l'hôte, le port et l'accès réseau."
        )

    if has(
        "password authentication failed",
        "access denied",
        "login failed",
        "authentication failed",
        "pg_hba.conf",
    ):
        return (
            "authentication",
            "Authentification refusée. Vérifiez l'utilisateur et le mot de passe."
        )

    return "connection_failed", "La connexion a échoué."


# ======================================================================
# Gestionnaire de connexions
# ======================================================================

class ConnectionManager:

    def __init__(self, connect_timeout: int = DEFAULT_CONNECT_TIMEOUT):
        if (
            isinstance(connect_timeout, bool)
            or not isinstance(connect_timeout, int)
            or connect_timeout <= 0
        ):
            raise ValueError(
                "connect_timeout doit être un entier strictement positif."
            )

        self._connect_timeout = connect_timeout

    # ------------------------------------------------------------------
    # Types pris en charge
    # ------------------------------------------------------------------

    @staticmethod
    def supported_types() -> tuple[str, ...]:
        return tuple(_PROFILES)

    @staticmethod
    def is_supported_type(db_type: object) -> bool:
        return (
            isinstance(db_type, str)
            and db_type.strip().lower() in _PROFILES
        )

    # ------------------------------------------------------------------
    # Construction de l'URL
    # ------------------------------------------------------------------

    def build_url(self, config: Mapping[str, Any]) -> URL:
        profile = self._resolve_profile(config)

        if profile.file_based:
            return self._build_file_url(profile, config)

        host = self._get_str(config, "host")
        database = self._get_str(config, "database")

        if not host:
            raise InvalidConfigurationError("L'hôte du serveur est manquant.")

        if not database:
            raise InvalidConfigurationError(
                "Le nom de la base de données est manquant."
            )

        query = dict(profile.default_query)

        custom_driver = self._get_str(config, "driver")

        if custom_driver and "driver" in query:
            if any(ch in custom_driver for ch in ";{}"):
                raise InvalidConfigurationError(
                    "Le nom du pilote ODBC contient des caractères interdits."
                )

            query["driver"] = custom_driver

        return URL.create(
            drivername=profile.drivername,
            username=self._get_str(config, "username") or None,
            password=self._get_password(config),
            host=host,
            port=self._parse_port(config, profile),
            database=database,
            query=query,
        )

    # ------------------------------------------------------------------
    # Construction du moteur
    # ------------------------------------------------------------------

    def build_engine(
        self,
        config: Mapping[str, Any],
        *,
        pooled: bool = False,
    ) -> Engine:

        profile = self._resolve_profile(config)
        url = self.build_url(config)

        options: dict[str, Any] = {
            "connect_args": {
                profile.timeout_arg: self._connect_timeout
            },
            "echo": False,
        }

        if pooled:
            options["pool_pre_ping"] = True
        else:
            options["poolclass"] = NullPool

        try:
            return create_engine(url, **options)

        except ImportError as exc:
            raise DriverNotInstalledError(
                f"Le module Python « {profile.driver_package} » "
                f"est requis pour {profile.label}. "
                f"Installez-le avec : pip install {profile.driver_package}"
            ) from None

    # ------------------------------------------------------------------
    # Test de connexion
    # ------------------------------------------------------------------

    def test_connection(
        self,
        config: Mapping[str, Any],
    ) -> ConnectionTestResult:

        started = time.perf_counter()
        connection_id = self._safe_id(config)
        secrets = _secrets_from(config)
        engine: Engine | None = None

        def elapsed_ms() -> int:
            return int((time.perf_counter() - started) * 1000)

        try:
            engine = self.build_engine(config)

            with engine.connect() as connection:
                connection.execute(text(TEST_QUERY)).scalar_one()

            logger.info(
                "Test de connexion réussi : id=%s type=%s",
                connection_id,
                self._safe_type(config),
            )

            return ConnectionTestResult(
                success=True,
                message="Connexion réussie.",
                duration_ms=elapsed_ms(),
                connection_id=connection_id,
            )

        except ConnectionManagerError as exc:
            message = _sanitize(exc, secrets)

            logger.warning(
                "Test de connexion refusé : id=%s code=%s",
                connection_id,
                exc.code,
            )

            return ConnectionTestResult(
                success=False,
                message=message,
                error_code=exc.code,
                duration_ms=elapsed_ms(),
                connection_id=connection_id,
            )

        except Exception as exc:
            original = getattr(exc, "orig", None) or exc
            detail = _sanitize(original, secrets)

            code, message = _classify_error(detail)

            # Ne pas journaliser le détail technique brut.
            logger.warning(
                "Test de connexion échoué : id=%s code=%s",
                connection_id,
                code,
            )

            return ConnectionTestResult(
                success=False,
                message=message,
                error_code=code,
                technical_detail=detail,
                duration_ms=elapsed_ms(),
                connection_id=connection_id,
            )

        finally:
            if engine is not None:
                engine.dispose()


                # ------------------------------------------------------------------
                # Exploration de la structure d'une base de données
                # ------------------------------------------------------------------

    def explore_database(
        self,
        config: Mapping[str, Any],
    ) -> dict[str, Any]:
        """
        Explore les schémas, tables, vues, colonnes et relations
        d'une base de données.

        Les données retournées sont des métadonnées uniquement :
        aucune donnée métier n'est lue.
        """

        engine: Engine | None = None
        connection_id = self._safe_id(config)
        secrets = _secrets_from(config)

        try:
            engine = self.build_engine(config)

            with engine.connect() as connection:
                inspector = sqlalchemy_inspect(connection)

                schemas = inspector.get_schema_names()

                result: dict[str, Any] = {
                    "connectionId": connection_id,
                    "databaseType": self._safe_type(config),
                    "schemas": [],
                    "tableCount": 0,
                    "viewCount": 0,
                }

                for schema_name in schemas:
                    schema_info = {
                        "name": schema_name,
                        "tables": [],
                        "views": [],
                    }

                    table_names = inspector.get_table_names(
                        schema=schema_name
                    )

                    view_names = inspector.get_view_names(
                        schema=schema_name
                    )

                    # Exploration des tables.
                    for table_name in table_names:
                        columns = inspector.get_columns(
                            table_name,
                            schema=schema_name,
                        )

                        primary_key_info = inspector.get_pk_constraint(
                            table_name,
                            schema=schema_name,
                        )

                        primary_keys = (
                            primary_key_info.get("constrained_columns") or []
                        )

                        foreign_keys = inspector.get_foreign_keys(
                            table_name,
                            schema=schema_name,
                        )

                        table_info = {
                            "name": table_name,
                            "schema": schema_name,
                            "type": "table",
                            "columns": [],
                            "primaryKeys": primary_keys,
                            "foreignKeys": foreign_keys,
                        }

                        for column in columns:
                            table_info["columns"].append({
                                "name": column["name"],
                                "type": str(column["type"]),
                                "nullable": column.get("nullable", True),
                                "default": (
                                    str(column["default"])
                                    if column.get("default") is not None
                                    else None
                                ),
                                "primaryKey": (
                                    column["name"] in primary_keys
                                ),
                            })

                        schema_info["tables"].append(table_info)
                        result["tableCount"] += 1

                    # Exploration des vues.
                    for view_name in view_names:
                        view_columns = inspector.get_columns(
                            view_name,
                            schema=schema_name,
                        )

                        view_info = {
                            "name": view_name,
                            "schema": schema_name,
                            "type": "view",
                            "columns": [
                                {
                                    "name": column["name"],
                                    "type": str(column["type"]),
                                    "nullable": column.get("nullable", True),
                                    "default": (
                                        str(column["default"])
                                        if column.get("default") is not None
                                        else None
                                    ),
                                    "primaryKey": False,
                                }
                                for column in view_columns
                            ],
                        }

                        schema_info["views"].append(view_info)
                        result["viewCount"] += 1

                    result["schemas"].append(schema_info)

                logger.info(
                    "Exploration réussie : id=%s tables=%s vues=%s",
                    connection_id,
                    result["tableCount"],
                    result["viewCount"],
                )

                return result

        except ConnectionManagerError:
            raise

        except Exception as exc:
            original = getattr(exc, "orig", None) or exc
            detail = _sanitize(original, secrets)
            code, message = _classify_error(detail)

            logger.warning(
                "Échec de l'exploration : id=%s code=%s",
                connection_id,
                code,
            )

            raise ConnectionManagerError(
                message,
                code=code,
            ) from None

        finally:
            if engine is not None:
                engine.dispose()

    # ------------------------------------------------------------------
    # Méthodes internes
    # ------------------------------------------------------------------

    def _resolve_profile(
        self,
        config: Mapping[str, Any],
    ) -> DatabaseProfile:

        if not isinstance(config, Mapping):
            raise InvalidConfigurationError(
                "La configuration doit être un dictionnaire."
            )

        mode = self._get_str(config, "mode").lower() or "native"

        if mode != "native":
            raise InvalidConfigurationError(
                f"Le mode « {mode} » n'est pas géré par ce module "
                "(seul le mode natif l'est)."
            )

        db_type = self._get_str(config, "type").lower()

        if not db_type:
            raise InvalidConfigurationError(
                "Le type de base de données est manquant."
            )

        profile = _PROFILES.get(db_type)

        if profile is None:
            raise UnsupportedDatabaseError(
                f"Type de base de données non pris en charge : « {db_type} ». "
                f"Types disponibles : {', '.join(_PROFILES)}."
            )

        return profile

    def _build_file_url(
        self,
        profile: DatabaseProfile,
        config: Mapping[str, Any],
    ) -> URL:

        raw_path = self._get_str(config, "filePath")

        if not raw_path:
            raise InvalidConfigurationError(
                "Le chemin du fichier de base de données est manquant."
            )

        path = Path(raw_path).expanduser()

        if not path.is_file():
            raise InvalidConfigurationError(
                f"Fichier introuvable : {path}",
                code="file_not_found",
            )

        try:
            with path.open("rb") as handle:
                header = handle.read(len(SQLITE_HEADER))

        except OSError:
            raise InvalidConfigurationError(
                f"Le fichier ne peut pas être lu : {path}",
                code="file_error",
            ) from None

        # Un fichier SQLite existant doit être non vide et posséder
        # son en-tête officiel.
        if header != SQLITE_HEADER:
            raise InvalidConfigurationError(
                "Ce fichier est vide ou n'est pas une base SQLite valide.",
                code="file_error",
            )

        return URL.create(
            drivername=profile.drivername,
            database=str(path.resolve()),
        )

    @staticmethod
    def _get_str(
        config: Mapping[str, Any],
        key: str,
    ) -> str:

        value = config.get(key)

        return "" if value is None else str(value).strip()

    @staticmethod
    def _get_password(
        config: Mapping[str, Any],
    ) -> str | None:

        value = config.get("password")

        if value is None or value == "":
            return None

        return str(value)

    @staticmethod
    def _parse_port(
        config: Mapping[str, Any],
        profile: DatabaseProfile,
    ) -> int | None:

        raw = config.get("port")

        if raw is None or (
            isinstance(raw, str) and raw.strip() == ""
        ):
            return profile.default_port

        if isinstance(raw, bool):
            raise InvalidConfigurationError("Le port est invalide.")

        # Accepte uniquement les entiers ou les chaînes représentant
        # strictement un entier.
        if isinstance(raw, int):
            number = raw

        elif isinstance(raw, str):
            value = raw.strip()

            if not re.fullmatch(r"[0-9]+", value):
                raise InvalidConfigurationError(
                    "Le port doit être un nombre entier."
                )

            number = int(value)

        else:
            raise InvalidConfigurationError(
                "Le port doit être un nombre entier."
            )

        if not 1 <= number <= 65535:
            raise InvalidConfigurationError(
                "Le port doit être un entier entre 1 et 65535."
            )

        return number

    @staticmethod
    def _safe_id(config: object) -> str:
        if isinstance(config, Mapping) and config.get("id") is not None:
            return str(config["id"])

        return ""

    @staticmethod
    def _safe_type(config: object) -> str:
        if isinstance(config, Mapping) and config.get("type") is not None:
            return str(config["type"])

        return ""

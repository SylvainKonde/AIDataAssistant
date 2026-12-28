"""
AI Data Assistant - Moteur d'exécution SQL en lecture seule
(backend/database/sql_query_executor.py)

Rôle :
    - valider une requête (saisie manuellement ou générée par l'IA) ;
    - l'exécuter sur une connexion native (PostgreSQL, MySQL/MariaDB,
      SQL Server, SQLite) construite par ConnectionManager ;
    - retourner un résultat sérialisable pour QML.

Défenses successives (une requête n'est exécutée que si les trois premières
l'acceptent) :
    1. contrôle du texte (commentaires, barres obliques inverses) ;
    2. contrôle des jetons (instructions multiples, mots et fonctions interdits) ;
    3. contrôle de l'arbre syntaxique SQLGlot (SELECT uniquement) ;
    4. protections du SGBD (transaction en lecture seule, délai maximal),
       puis annulation systématique de la transaction.

LIMITE IMPORTANTE : aucune validation côté application ne garantit à elle
seule une lecture seule absolue (vues appelant des fonctions, homonymes de
fonctions, différences entre l'analyseur et le SGBD...). Utilisez toujours un
compte de base de données limité au droit de lecture sur les seules tables
utiles. C'est indispensable avec SQL Server, qui n'offre pas de transaction
en lecture seule.

La limite de lignes borne le résultat, PAS le coût de la requête : c'est le
rôle du délai maximal et des quotas du serveur.

Le module ne journalise ni le texte des requêtes, ni les paramètres, ni les
messages bruts du SGBD (qui peuvent contenir des données).

Paramètres liés : écrivez « :nom » et, pour convertir, CAST(:id AS int) plutôt
que :id::int, que SQLAlchemy 2.1 ne reconnaît pas comme un paramètre.

La taille des cellules est limitée APRÈS leur lecture : elle protège
l'interface, pas la mémoire utilisée par le pilote.

Dépendances : SQLAlchemy 2.x, SQLGlot.
"""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from datetime import time as time_of_day
from decimal import Decimal
from typing import Any, Iterable
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

try:
    import sqlglot
    from sqlglot import exp
    from sqlglot.errors import ErrorLevel, SqlglotError
    from sqlglot.tokens import TokenType
except ImportError:  # Sans SQLGlot, toute exécution est refusée.
    sqlglot = None

from backend.database.connection_manager import (
    ConnectionManager,
    ConnectionManagerError,
    _classify_error,  # Réutilisé pour garder les mêmes messages de connexion.
)

__all__ = ["SqlQueryExecutor", "QueryResult", "QueryValidationError"]

logger = logging.getLogger(__name__)

DEFAULT_MAX_ROWS = 500
MAX_ROWS_CEILING = 10_000
DEFAULT_TIMEOUT_SECONDS = 30
TIMEOUT_CEILING_SECONDS = 300
MAX_SQL_LENGTH = 20_000
DEFAULT_MAX_CELL_CHARS = 10_000
MAX_CELL_CHARS_CEILING = 1_000_000
TRUNCATION_MARKER = "… [tronqué]"

# Au-delà, JavaScript (QML) perd de la précision sur les entiers.
_MAX_SAFE_INTEGER = 2**53 - 1

# Dialecte SQLAlchemy -> dialecte SQLGlot.
_DIALECTS = {
    "postgresql": "postgres",
    "mysql": "mysql",
    "mariadb": "mysql",
    "mssql": "tsql",
    "sqlite": "sqlite",
}

# Expression de sqlalchemy.text() en 2.1. Le résultat est aussi recoupé avec
# SQLAlchemy lui-même avant toute connexion.
_BIND_PATTERN = re.compile(r"(?<![:\w\x5c]):(\w+)(?![:\w])")

# Jeton non délimité : un mot, ou plusieurs mots regroupés par SQLGlot.
_PLAIN_WORDS = re.compile(r"\w+(?:\s+\w+)*")

_PARAMETER_TYPES = (str, int, float, bool, Decimal, date, datetime,
                    time_of_day, bytes, type(None))

# Mots refusés lorsqu'ils ne sont pas entre guillemets. Ce contrôle complète
# l'arbre syntaxique : SQL Server, par exemple, exécute « SELECT 1 SHUTDOWN »
# alors qu'un analyseur peut y voir un simple alias.
_FORBIDDEN_WORDS = frozenset("""
    INSERT UPDATE DELETE MERGE DROP ALTER CREATE TRUNCATE GRANT REVOKE DENY
    EXEC EXECUTE SHUTDOWN CHECKPOINT REVERT KILL RECONFIGURE WAITFOR DBCC
    BACKUP RESTORE COMMIT ROLLBACK SAVEPOINT BEGIN DECLARE INTO OUTFILE
    DUMPFILE WRITETEXT UPDATETEXT BULK
""".split())

_FORBIDDEN_WORDS_BY_DIALECT = {
    "tsql": frozenset("OPTION SET USE IF WHILE ENABLE DISABLE SEND RECEIVE SETUSER".split()),
}

# Fonctions toujours refusées, même si elles sont ajoutées à la liste autorisée.
_BLOCKED_FUNCTIONS = frozenset("""
    set_config nextval setval pg_sleep pg_sleep_for pg_sleep_until
    pg_terminate_backend pg_cancel_backend pg_reload_conf pg_rotate_logfile
    pg_read_file pg_read_binary_file pg_ls_dir pg_stat_file lo_import lo_export
    lo_create lo_unlink dblink dblink_exec query_to_xml pg_notify
    pg_advisory_lock pg_advisory_xact_lock pg_try_advisory_lock
    sleep benchmark get_lock release_lock release_all_locks load_file
    sys_exec sys_eval load_extension openrowset opendatasource openquery
""".split())

# SQLGlot classe comme « anonymes » les fonctions qu'il ne connaît pas (dont les
# fonctions utilisateur, qui peuvent écrire). Elles sont refusées, sauf ci-dessous.
_DEFAULT_ALLOWED_FUNCTIONS = frozenset("""
    age now date_part to_number to_timestamp justify_interval julianday datetime
    ifnull printf format instr total datename len charindex patindex isdate
    isnumeric str dayname monthname field find_in_set weekday quarter
""".split())


# Fonctions autorisées comme source de lignes (FROM, JOIN, APPLY, LATERAL).
_DEFAULT_TABLE_FUNCTIONS = frozenset(
    "generate_series unnest json_each string_split openjson json_table".split())

# Classes SQLGlot -> nom SQL de la fonction de table.
_TABLE_FUNCTION_CLASSES = {
    "GenerateSeries": "generate_series",
    "ExplodingGenerateSeries": "generate_series",
    "Unnest": "unnest",
    "Explode": "unnest",
    "OpenJSON": "openjson",
    "JSONTable": "json_table",
}


class QueryValidationError(Exception):
    """Requête refusée. Le message est destiné à l'utilisateur."""

    def __init__(self, message: str, code: str = "forbidden_query") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class QueryResult:
    """Résultat d'une exécution. `execution_time` est exprimé en millisecondes."""

    success: bool
    columns: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    execution_time: int = 0
    truncated: bool = False
    error: str | None = None
    error_code: str | None = None
    error_phase: str | None = None
    truncated_cells: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Format transmis à QML (rows est directement utilisable par DataTable)."""
        return {
            "success": self.success,
            "columns": self.columns,
            "rows": self.rows,
            "rowCount": len(self.rows),
            "executionTime": self.execution_time,
            "truncated": self.truncated,
            "error": self.error,
            "errorCode": self.error_code,
            "errorPhase": self.error_phase,
            "cellsTruncated": bool(self.truncated_cells),
            "truncatedCells": self.truncated_cells,  # [{"row": 0, "column": "nom"}]
        }


# ======================================================================
# Validation
# ======================================================================
def _check_table_sources(root: Any, allowed: frozenset[str]) -> set[int]:
    """
    Contrôle toutes les sources de lignes. Refus par défaut : tables simples,
    sous-requêtes, VALUES et fonctions de table autorisées, sans préfixe.
    Retourne les identifiants des nœuds de fonction ainsi validés.
    """
    queries = (exp.Select, exp.Union, exp.Intersect, exp.Except)
    validated: set[int] = set()

    def check(node: Any) -> None:
        if isinstance(node, queries) or isinstance(node, exp.Values):
            return
        if isinstance(node, (exp.Subquery, exp.Lateral)):
            check(node.this)
            return
        if isinstance(node, exp.Table):
            if isinstance(node.this, exp.Identifier) and not node.args.get("rows_from"):
                return
            if node.args.get("db") or node.args.get("catalog"):
                raise QueryValidationError(
                    "Les fonctions de table préfixées et les noms à quatre "
                    "parties sont interdits.", "function_not_allowed")
            check(node.this)
            return

        if isinstance(node, exp.Anonymous):
            name = str(node.name).lower()
        else:
            name = _TABLE_FUNCTION_CLASSES.get(type(node).__name__, "")
        if name not in allowed or name in _BLOCKED_FUNCTIONS:
            raise QueryValidationError(
                "Source de lignes non autorisée dans FROM ou JOIN"
                + (f" : « {name} »." if name else "."), "function_not_allowed")
        validated.add(id(node))

    for node in root.walk():
        if isinstance(node, (exp.From, exp.Join, exp.Lateral)):
            check(node.this)
        elif isinstance(node, exp.Table):
            check(node)
    return validated


def _validate_query(sql: str, dialect: str, params: Mapping[str, Any],
                    allowed_functions: frozenset[str],
                    table_functions: frozenset[str]) -> None:
    """Lève QueryValidationError si la requête n'est pas un SELECT acceptable."""
    if not isinstance(sql, str) or not sql.strip():
        raise QueryValidationError("La requête est vide.", "empty_query")
    if len(sql) > MAX_SQL_LENGTH:
        raise QueryValidationError("La requête est trop longue.", "query_too_long")

    # 1. Texte. Les commentaires et les « \ » sont lus différemment selon les
    #    SGBD (MySQL exécute /*! ... */ et lit « --1 » comme « - -1 »).
    #    Refus volontairement strict, même à l'intérieur d'une chaîne.
    markers = ["--", "/*", "\\", "\x00"]
    if dialect == "mysql":
        markers.append("#")
    if any(marker in sql for marker in markers):
        raise QueryValidationError(
            "Les commentaires et les barres obliques inverses sont interdits. "
            "Passez les valeurs concernées en paramètres liés."
        )

    # 2. Jetons.
    tokens = sqlglot.tokenize(sql, read=dialect)
    while tokens and tokens[-1].token_type == TokenType.SEMICOLON:
        tokens.pop()
    if not tokens:
        raise QueryValidationError("La requête est vide.", "empty_query")

    forbidden = _FORBIDDEN_WORDS | _FORBIDDEN_WORDS_BY_DIALECT.get(dialect, frozenset())
    for index, token in enumerate(tokens):
        if token.token_type == TokenType.SEMICOLON:
            raise QueryValidationError(
                "Une seule requête est autorisée par exécution.", "multiple_statements")

        # Les textes et identifiants délimités gardent leurs délimiteurs et ne
        # sont pas découpés. « UPDATE STATISTICS » est contrôlé mot par mot.
        raw = sql[token.start:token.end + 1]
        if _PLAIN_WORDS.fullmatch(raw):
            for word in raw.upper().split():
                if word in forbidden:
                    raise QueryValidationError(f"Le mot-clé « {word} » est interdit.")

        is_call = (index + 1 < len(tokens)
                   and tokens[index + 1].token_type == TokenType.L_PAREN)
        if is_call and token.text.lower() in _BLOCKED_FUNCTIONS:
            raise QueryValidationError(
                f"La fonction « {token.text.lower()} » est interdite.")

    # 3. Paramètres liés. Un « :nom » placé dans une chaîne serait remplacé par
    #    SQLAlchemy et pourrait modifier la requête après sa validation.
    binds = {match.start(): match for match in _BIND_PATTERN.finditer(sql)}
    colons = {t.start: i for i, t in enumerate(tokens) if t.token_type == TokenType.COLON}
    if binds.keys() - colons.keys():
        raise QueryValidationError(
            "Un paramètre « :nom » ne doit pas figurer dans une chaîne ou un "
            "identifiant.", "invalid_parameters")

    syntax_message = ("Paramètre ou « : » non pris en charge. Écrivez « :nom » et "
                      "utilisez CAST(:id AS int) au lieu de :id::int.")
    if colons.keys() - binds.keys():
        raise QueryValidationError(syntax_message, "invalid_parameters")

    names: set[str] = set()
    for position, match in binds.items():
        following = tokens[colons[position] + 1:colons[position] + 2]
        if (not following or following[0].start != position + 1
                or following[0].end != match.end() - 1):
            raise QueryValidationError(syntax_message, "invalid_parameters")
        names.add(match.group(1))

    if names != set(params):
        raise QueryValidationError(
            "Les paramètres fournis ne correspondent pas à ceux de la requête.",
            "invalid_parameters")
    if not all(isinstance(value, _PARAMETER_TYPES) for value in params.values()):
        raise QueryValidationError(
            "Seules des valeurs simples sont acceptées en paramètres.",
            "invalid_parameters")

    # 4. Arbre syntaxique.
    statements = [
        statement
        for statement in sqlglot.parse(sql, read=dialect, error_level=ErrorLevel.IMMEDIATE)
        if statement is not None and type(statement).__name__ != "Semicolon"
    ]
    if len(statements) != 1:
        raise QueryValidationError(
            "Une seule requête est autorisée par exécution.", "multiple_statements")

    root = statements[0]
    queries = (exp.Select, exp.Union, exp.Intersect, exp.Except)
    if not isinstance(root, queries):
        raise QueryValidationError("Seules les requêtes SELECT sont autorisées.")

    # getattr : toutes les classes n'existent pas dans toutes les versions.
    banned = tuple(
        cls for cls in (getattr(exp, name, None) for name in (
            "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter",
            "TruncateTable", "Command", "Set", "Use", "Pragma", "Transaction",
            "Commit", "Rollback", "Grant", "Revoke", "Copy", "LoadData", "Kill",
            "Attach", "Detach", "Into", "Lock", "Hint", "WithTableHint",
            "PropertyEQ", "NextValueFor",
        )) if cls is not None
    )

    validated_sources = _check_table_sources(root, table_functions)

    for node in root.walk():
        if dialect == "tsql" and isinstance(node, queries) and node.args.get("options"):
            raise QueryValidationError("Les directives OPTION (...) sont interdites.")

        if isinstance(node, banned) or node.args.get("into") or node.args.get("locks"):
            raise QueryValidationError(
                "Construction interdite : modification, SELECT INTO, verrouillage, "
                "affectation ou directive d'optimisation.")

        if isinstance(node, exp.Dot) and isinstance(node.expression, exp.Func):
            raise QueryValidationError(
                "Les fonctions préfixées par un schéma sont interdites.")

        if isinstance(node, exp.Anonymous) and id(node) not in validated_sources:
            name = str(node.name).lower()
            if name not in allowed_functions:
                raise QueryValidationError(
                    f"La fonction « {name} » n'est pas dans la liste autorisée.",
                    "function_not_allowed")


# ======================================================================
# Protections côté SGBD
# ======================================================================
def _harden_sqlite(raw: sqlite3.Connection, timeout: int) -> None:
    """Interdit toute écriture et interrompt la requête au-delà du délai."""
    raw.execute("PRAGMA query_only = ON")
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ,
               sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
    raw.set_authorizer(
        lambda action, *_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
    deadline = time.monotonic() + timeout
    raw.set_progress_handler(lambda: int(time.monotonic() > deadline), 1_000)


def _harden(connection: Connection, timeout: int, max_rows: int) -> None:
    """Applique les protections propres au SGBD. Tout échec bloque l'exécution."""
    name = connection.dialect.name
    milliseconds = int(timeout * 1000)

    if name == "postgresql":
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        connection.exec_driver_sql(f"SET LOCAL statement_timeout = {milliseconds}")

    elif name in ("mysql", "mariadb"):
        # Réglages de session sans effet durable : le moteur utilise NullPool.
        connection.exec_driver_sql("SET SESSION TRANSACTION READ ONLY")
        if getattr(connection.dialect, "is_mariadb", False):
            connection.exec_driver_sql(f"SET SESSION max_statement_time = {int(timeout)}")
        else:
            connection.exec_driver_sql(f"SET SESSION max_execution_time = {milliseconds}")
        # Borne le résultat côté serveur quand la requête n'a pas de LIMIT.
        connection.exec_driver_sql(f"SET SESSION sql_select_limit = {max_rows + 1}")
        connection.exec_driver_sql("START TRANSACTION READ ONLY")

    elif name == "sqlite":
        _harden_sqlite(connection.connection.driver_connection, timeout)

    elif name == "mssql":
        # Délai pyodbc uniquement : la lecture seule dépend des droits du compte.
        connection.connection.driver_connection.timeout = int(timeout)

    else:
        raise QueryValidationError("SGBD non pris en charge.", "unsupported_type")


# ======================================================================
# Conversion des résultats
# ======================================================================
def _to_serializable(value: Any) -> Any:
    """Convertit une valeur SQL en type compris par QML et JSON."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value if abs(value) <= _MAX_SAFE_INTEGER else str(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, Decimal):
        # Sans perte ; notation scientifique pour les exposants démesurés.
        if value.is_finite() and abs(value.adjusted()) <= 1_000:
            return format(value, "f")
        return str(value)
    if isinstance(value, (datetime, date, time_of_day)):
        return value.isoformat()
    if isinstance(value, (timedelta, UUID)):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binaire : {memoryview(value).nbytes} octets>"
    if isinstance(value, Mapping):
        return {str(key): _to_serializable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_serializable(item) for item in value]
    return str(value)


def _limit_cell(value: Any, max_chars: int) -> tuple[Any, bool]:
    """
    Tronque un texte trop long ; une structure (JSON, tableau) trop longue
    devient un texte JSON tronqué. Retourne (valeur, tronquée).
    """
    if isinstance(value, str):
        content = value
    elif isinstance(value, (dict, list)):
        content = json.dumps(value, ensure_ascii=False)
    else:
        return value, False
    if len(content) <= max_chars:
        return value, False
    return content[:max_chars] + TRUNCATION_MARKER, True


def _unique_names(names: Iterable[str]) -> list[str]:
    """Évite que deux colonnes de même nom s'écrasent dans les lignes."""
    result: list[str] = []
    used: set[str] = set()
    for position, name in enumerate(names, start=1):
        base = str(name) or f"colonne_{position}"
        candidate, suffix = base, 2
        while candidate in used:
            candidate, suffix = f"{base}_{suffix}", suffix + 1
        used.add(candidate)
        result.append(candidate)
    return result


def _execution_error(exc: Exception) -> tuple[str, str]:
    """(code, message) sans jamais recopier le message brut du SGBD."""
    detail = str(getattr(exc, "orig", None) or exc).lower()

    categories = (
        ("timeout", "La requête a dépassé la durée maximale autorisée.",
         ("statement timeout", "execution time exceeded", "max_statement_time",
          "interrupted", "hyt00", "query timeout")),
        ("permission_denied",
         "Opération refusée : droits du compte ou protection en lecture seule.",
         ("permission denied", "permission was denied", "command denied",
          "not authorized", "prohibited")),
        ("read_only", "Le SGBD a refusé une opération d'écriture.",
         ("read-only", "read only", "readonly")),
        ("unknown_object", "Table, colonne ou fonction introuvable.",
         ("no such", "does not exist", "doesn't exist", "unknown column",
          "invalid object name", "invalid column name")),
        ("sql_error", "Le SGBD a signalé une erreur de syntaxe.", ("syntax",)),
    )
    for code, message, markers in categories:
        if any(marker in detail for marker in markers):
            return code, message

    return "execution_failed", "L'exécution de la requête a échoué."


def _diagnose(phase: str, exc: Exception) -> tuple[str, str]:
    """(code, message) adaptés à la phase réellement en échec."""
    if phase == "connection":
        return _classify_error(str(getattr(exc, "orig", None) or exc))
    if phase == "execution":
        return _execution_error(exc)
    if phase == "validation":
        if sqlglot is not None and isinstance(exc, SqlglotError):
            return "syntax_error", "La requête SQL n'a pas pu être analysée."
        return "validation_failed", "La requête n'a pas pu être validée."
    return {
        "arguments": ("invalid_argument", "Limite ou paramètres invalides."),
        "configuration": ("configuration_failed",
                          "La configuration de connexion n'a pas pu être préparée."),
        "protection": ("protection_failed",
                       "La protection en lecture seule n'a pas pu être appliquée : "
                       "la requête n'a pas été exécutée."),
        "result": ("result_error", "Les résultats n'ont pas pu être convertis."),
    }.get(phase, ("unexpected", "Erreur inattendue."))


def _quietly(label: str, action: Callable[[], Any]) -> None:
    """Nettoyage : un échec est journalisé sans masquer l'erreur d'origine."""
    try:
        action()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Échec du nettoyage (%s) : %s", label, type(exc).__name__)


# ======================================================================
# Moteur d'exécution
# ======================================================================
class SqlQueryExecutor:
    """
    Exécute des requêtes de lecture. Sans état partagé entre les appels : peut
    être utilisé depuis un thread de travail. `execute()` est bloquant.
    """

    def __init__(
        self,
        manager: ConnectionManager | None = None,
        *,
        max_rows: int = DEFAULT_MAX_ROWS,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        allowed_functions: Sequence[str] = (),
        allowed_table_functions: Sequence[str] = (),
        max_cell_chars: int = DEFAULT_MAX_CELL_CHARS,
    ) -> None:
        self._manager = manager or ConnectionManager()
        self._max_rows = self._check_limit("max_rows", max_rows, MAX_ROWS_CEILING)
        self._timeout = self._check_limit(
            "timeout_seconds", timeout_seconds, TIMEOUT_CEILING_SECONDS)
        # N'ajoutez ici que des fonctions dont vous savez qu'elles ne font que lire.
        self._allowed_functions = _DEFAULT_ALLOWED_FUNCTIONS | {
            name.lower() for name in allowed_functions}
        self._table_functions = _DEFAULT_TABLE_FUNCTIONS | {
            name.lower() for name in allowed_table_functions}
        self._max_cell_chars = self._check_limit(
            "max_cell_chars", max_cell_chars, MAX_CELL_CHARS_CEILING)

    @staticmethod
    def _check_limit(label: str, value: object, ceiling: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= ceiling:
            raise ValueError(f"{label} doit être un entier entre 1 et {ceiling}.")
        return value

    def execute(
        self,
        config: Mapping[str, Any],
        sql: str,
        params: Mapping[str, Any] | None = None,
        *,
        max_rows: int | None = None,
        timeout_seconds: int | None = None,
        max_cell_chars: int | None = None,
    ) -> QueryResult:
        """
        Valide puis exécute `sql` sur la connexion décrite par `config`
        (même format que ConnectionManager, mot de passe compris).
        Les valeurs dynamiques sont passées dans `params` et notées « :nom »
        dans la requête. Ne lève pas d'exception : voir QueryResult.
        """
        started = time.perf_counter()
        phase = "arguments"
        engine: Engine | None = None
        connection: Connection | None = None
        result: Any = None

        def elapsed() -> int:
            return int((time.perf_counter() - started) * 1000)

        def failure(code: str, message: str) -> QueryResult:
            logger.warning("Requête en échec : phase=%s code=%s", phase, code)
            return QueryResult(success=False, execution_time=elapsed(),
                               error=message, error_code=code, error_phase=phase)

        try:
            if sqlglot is None:
                phase = "validation"
                return failure(
                    "dependency_missing",
                    "Le module SQLGlot est absent : aucune requête ne peut être validée.")

            limit = self._max_rows if max_rows is None else self._check_limit(
                "max_rows", max_rows, MAX_ROWS_CEILING)
            timeout = self._timeout if timeout_seconds is None else self._check_limit(
                "timeout_seconds", timeout_seconds, TIMEOUT_CEILING_SECONDS)
            cell_limit = self._max_cell_chars if max_cell_chars is None else self._check_limit(
                "max_cell_chars", max_cell_chars, MAX_CELL_CHARS_CEILING)
            values = dict(params or {})

            phase = "configuration"
            # build_engine() n'ouvre aucune connexion : il fournit le dialecte.
            engine = self._manager.build_engine(config)
            dialect = _DIALECTS.get(engine.dialect.name)
            if dialect is None:
                return failure("unsupported_type", "SGBD non pris en charge.")

            phase = "validation"
            _validate_query(sql, dialect, values,
                            self._allowed_functions, self._table_functions)
            statement = text(sql)
            # Recoupement : SQLAlchemy doit voir exactement les mêmes paramètres.
            if set(statement.compile().params) != set(values):
                raise QueryValidationError(
                    "Les paramètres de la requête sont ambigus.", "invalid_parameters")
            statement = statement.execution_options(stream_results=True)

            phase = "connection"
            connection = engine.connect()

            phase = "protection"
            _harden(connection, timeout, limit)

            phase = "execution"
            result = connection.execute(statement, values)
            keys = list(result.keys())
            fetched = result.fetchmany(limit + 1)

            phase = "result"
            columns = _unique_names(keys)
            rows: list[dict[str, Any]] = []
            truncated_cells: list[dict[str, Any]] = []
            for index, record in enumerate(fetched[:limit]):
                row: dict[str, Any] = {}
                for name, value in zip(columns, record):
                    row[name], cut = _limit_cell(_to_serializable(value), cell_limit)
                    if cut:
                        truncated_cells.append({"row": index, "column": name})
                rows.append(row)

            return QueryResult(success=True, columns=columns, rows=rows,
                               execution_time=elapsed(), truncated=len(fetched) > limit,
                               truncated_cells=truncated_cells)

        except (QueryValidationError, ConnectionManagerError) as exc:
            return failure(exc.code, str(exc))  # Messages déjà contrôlés.
        except Exception as exc:  # noqa: BLE001
            return failure(*_diagnose(phase, exc))

        finally:
            if result is not None:
                _quietly("résultat", result.close)
            if connection is not None:
                _quietly("rollback", connection.rollback)  # Rien n'est validé.
                _quietly("connexion", connection.close)
            if engine is not None:
                _quietly("moteur", engine.dispose)

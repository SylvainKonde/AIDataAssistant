"""
AI Data Assistant - Pont QML <-> backend (backend/database/database_bridge.py)

Rôle :
    - connexions : sauvegarde, test, suppression (DataSourcesPage.qml) ;
    - dictionnaire : exploration asynchrone, synchronisation, lecture et
      descriptions métier (DataDictionaryPage.qml) ;
    - renvoyer à QML des données qui ne contiennent JAMAIS de mot de passe.

Contrat du dictionnaire (signal QML -> slot, propriétés en retour) :
    connectionSelected       -> selectDictionaryConnection(connectionId)
    refreshRequested         -> refreshDictionary()
    syncRequested            -> syncDictionary()
    objectSelected           -> selectObject(schema, name, kind)
    tableDescriptionSaved    -> saveTableDescription(schema, name, text)
    columnDescriptionSaved   -> saveColumnDescription(schema, table, column, text)

L'exploration ne lit que des métadonnées ; rien n'est transmis à une IA.
"""

from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Mapping

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot

from backend.storage.connection_repository import (
    ConnectionRepository,
    RepositoryError,
)

from backend.storage.credential_manager import (
    CredentialManager,
    CredentialManagerError,
)

from backend.storage.data_dictionary_repository import (
    DataDictionaryError,
    DataDictionaryRepository,
)

from backend.database.connection_manager import (
    ConnectionManager,
    ConnectionManagerError,
)


__all__ = ["DatabaseBridge"]

logger = logging.getLogger(__name__)

# Seuls ces champs sont conservés et transmis à QML (liste blanche).
# Le mot de passe et `keepExistingPassword` n'en font volontairement pas partie.
_STORED_FIELDS = (
    "id", "name", "mode", "type",
    "host", "port", "database", "username", "filePath",
)


def _business_schemas(exploration: dict, record: Mapping[str, Any]) -> dict:
    """
    Écarte les schémas hors périmètre du résultat d'explore_database().
    MySQL : un « schéma » est une base, on ne garde que celle de la connexion.
    Autres SGBD : on retire les schémas système.
    """
    db_type = record.get("type")
    database = str(record.get("database") or "").casefold()

    def keep(name: str) -> bool:
        lowered = name.casefold()
        if db_type == "mysql":
            return lowered == database
        if db_type == "postgresql":
            return lowered != "information_schema" and not lowered.startswith("pg_")
        if db_type == "sqlserver":
            return (lowered not in ("sys", "information_schema", "guest")
                    and not lowered.startswith("db_"))
        return True

    schemas = [s for s in exploration.get("schemas", []) if keep(s["name"])]
    return {**exploration, "schemas": schemas}


def _relation_count(obj: Mapping[str, Any]) -> int:
    """Nombre de contraintes (une clé composée compte une seule fois)."""
    keys = obj.get("foreignKeys", [])
    named = {fk["name"] for fk in keys if fk["name"]}
    return len(named) + sum(1 for fk in keys if not fk["name"])


class DatabaseBridge(QObject):
    """Pont entre l'interface QML et le backend."""

    # --- Connexions ----------------------------------------------------
    connectionsChanged = Signal()
    connectionTestFinished = Signal(dict)
    # Noms d'opération : "save", "delete", "test", "odbcRefresh",
    # "dictionarySync", "dictionarySave".
    operationSucceeded = Signal(str, str)
    operationFailed = Signal(str, str)

    # --- Dictionnaire --------------------------------------------------
    dictionaryChanged = Signal()        # connexion, état, erreur, arbre, statistiques
    selectedObjectChanged = Signal()
    savingChanged = Signal()            # saving, saveError

    # Signaux internes : retour des threads vers le thread de l'interface.
    _testCompleted = Signal(str, dict)
    _syncCompleted = Signal(str, str)   # (connectionId, message d'erreur ou "")

    def __init__(
        self,
        parent: QObject | None = None,
        manager: ConnectionManager | None = None,
        dictionary: DataDictionaryRepository | None = None,
    ) -> None:
        super().__init__(parent)

        self._manager = manager or ConnectionManager()

        self._repository = ConnectionRepository()
        self._repository.initialize()

        self._dictionary = dictionary or DataDictionaryRepository()
        self._dictionary.initialize()

        self._credential_manager = CredentialManager()

        self._connections: dict[str, dict[str, Any]] = {}
        self._secrets: dict[str, str] = {}
        self._load_saved_connections()

        self._pending_tests: set[str] = set()
        self._pending_syncs: set[str] = set()

        # État du dictionnaire.
        self._dict_id = ""
        self._dict_state = "notExplored"
        self._dict_error = ""
        self._dict_objects: dict[tuple[str, str, str], dict] = {}
        self._selected: tuple[str, str, str] | None = None
        self._saving = False
        self._save_error = ""

        self._executor = ThreadPoolExecutor(
            max_workers=2,
            thread_name_prefix="conn-test",
        )

        self._testCompleted.connect(
            self._on_test_completed, Qt.ConnectionType.QueuedConnection)
        self._syncCompleted.connect(
            self._on_sync_completed, Qt.ConnectionType.QueuedConnection)

    def _load_saved_connections(self) -> None:
        """Charge les connexions et leurs mots de passe depuis les stockages."""
        try:
            for record in self._repository.get_all():
                connection_id = record["id"]
                password = self._credential_manager.get_password(connection_id)
                if password is not None:
                    self._secrets[connection_id] = password
                self._connections[connection_id] = self._decorate(record)

            logger.info("%s connexion(s) chargée(s) depuis SQLite.",
                        len(self._connections))

        except (RepositoryError, CredentialManagerError):
            logger.exception("Impossible de charger les connexions sauvegardées.")
            raise

    def _decorate(self, record: dict[str, Any]) -> dict[str, Any]:
        """Ajoute les champs d'affichage à un enregistrement."""
        record["hasPassword"] = record["id"] in self._secrets
        record["location"] = self._location_of(record)
        record["status"] = "unknown"
        record["statusMessage"] = ""
        return record

    def _full_config(self, connection_id: str) -> dict[str, Any]:
        """Configuration avec mot de passe, à usage interne uniquement."""
        record = self._connections[connection_id]
        config = {key: record[key] for key in _STORED_FIELDS if key in record}
        if connection_id in self._secrets:
            config["password"] = self._secrets[connection_id]
        return config

    # ------------------------------------------------------------------
    # Connexions
    # ------------------------------------------------------------------
    @Slot(result="QVariantList")
    def getConnections(self) -> list[dict[str, Any]]:
        """Retourne la liste des connexions (copies, sans mot de passe)."""
        return [self._to_public(record) for record in self._connections.values()]

    def _get_connections_property(self) -> list[dict[str, Any]]:
        return self.getConnections()

    connections = Property("QVariantList", _get_connections_property,
                           notify=connectionsChanged)

    @Slot("QVariantMap")
    def saveConnection(self, config: dict[str, Any]) -> None:
        """Crée ou modifie une connexion."""
        try:
            if not isinstance(config, Mapping):
                raise ConnectionManagerError("Configuration invalide.",
                                             code="invalid_config")

            record = self._clean_config(config)
            if not record["name"]:
                raise ConnectionManagerError("Le nom de la connexion est obligatoire.",
                                             code="invalid_config")

            # Validation sans connexion réseau.
            self._manager.build_url(record)

            connection_id = record["id"] or self._new_id()
            record["id"] = connection_id
            is_update = connection_id in self._connections

            new_password = config.get("password")
            keep_existing = config.get("keepExistingPassword") is True
            old_password = self._credential_manager.get_password(connection_id)
            has_new_password = isinstance(new_password, str) and new_password != ""

            try:
                if has_new_password:
                    self._credential_manager.save_password(connection_id, new_password)
                elif not keep_existing:
                    self._credential_manager.delete_password(connection_id)

                self._repository.save(
                    {key: record[key] for key in _STORED_FIELDS if key in record})

            except RepositoryError:
                if old_password is not None:
                    self._credential_manager.save_password(connection_id, old_password)
                else:
                    self._credential_manager.delete_password(connection_id)
                raise

            if has_new_password:
                self._secrets[connection_id] = new_password
            elif not keep_existing:
                self._secrets.pop(connection_id, None)

            self._connections[connection_id] = self._decorate(record)

            self.connectionsChanged.emit()
            self.dictionaryChanged.emit()
            self.operationSucceeded.emit(
                "save",
                "Connexion modifiée." if is_update else "Connexion enregistrée.",
            )

        except (ConnectionManagerError, CredentialManagerError, RepositoryError) as exc:
            self.operationFailed.emit("save", str(exc))

        except Exception as exc:  # noqa: BLE001
            logger.error("Échec inattendu de la sauvegarde : %s", type(exc).__name__)
            self.operationFailed.emit("save", f"Erreur inattendue ({type(exc).__name__}).")

    @Slot(str)
    def testConnection(self, connection_id: str) -> None:
        """Teste une connexion enregistrée, sans bloquer l'interface."""
        try:
            if connection_id not in self._connections:
                self.operationFailed.emit(
                    "test", "Connexion introuvable : enregistrez-la d'abord.")
                self.connectionTestFinished.emit({
                    "connectionId": connection_id,
                    "success": False,
                    "status": "error",
                    "message": "Connexion introuvable.",
                    "errorCode": "not_found",
                    "technicalDetail": None,
                    "durationMs": 0,
                })
                return

            if connection_id in self._pending_tests:
                return

            test_config = self._full_config(connection_id)
            self._pending_tests.add(connection_id)
            self._set_status(connection_id, "testing", "")
            self._executor.submit(self._run_test, connection_id, test_config)

        except Exception as exc:  # noqa: BLE001
            self._pending_tests.discard(connection_id)
            logger.error("Échec inattendu du lancement du test : %s", type(exc).__name__)
            self.operationFailed.emit("test", f"Erreur inattendue ({type(exc).__name__}).")

    def _run_test(self, connection_id: str, test_config: dict[str, Any]) -> None:
        """Thread de travail."""
        try:
            result = self._manager.test_connection(test_config).to_dict()
        except Exception as exc:  # noqa: BLE001
            logger.error("Exception inattendue pendant le test : %s", type(exc).__name__)
            result = {
                "connectionId": connection_id,
                "success": False,
                "status": "error",
                "message": "Erreur inattendue pendant le test.",
                "errorCode": "unexpected",
                "technicalDetail": None,
                "durationMs": 0,
            }
        finally:
            test_config["password"] = ""
        self._testCompleted.emit(connection_id, result)

    @Slot(str, dict)
    def _on_test_completed(self, connection_id: str, result: dict[str, Any]) -> None:
        self._pending_tests.discard(connection_id)
        if connection_id in self._connections:
            self._set_status(
                connection_id,
                "connected" if result.get("success") else "error",
                str(result.get("message", "")),
            )
            self.connectionTestFinished.emit(result)

    @Slot(str)
    def deleteConnection(self, connection_id: str) -> None:
        """
        Supprime une connexion et son mot de passe. Les métadonnées du
        dictionnaire sont conservées dans la base interne.
        """
        try:
            if connection_id not in self._connections:
                self.operationFailed.emit("delete", "Connexion introuvable.")
                return

            old_password = self._credential_manager.get_password(connection_id)
            self._credential_manager.delete_password(connection_id)

            try:
                deleted = self._repository.delete(connection_id)
            except RepositoryError:
                if old_password is not None:
                    self._credential_manager.save_password(connection_id, old_password)
                raise

            if not deleted:
                if old_password is not None:
                    self._credential_manager.save_password(connection_id, old_password)
                self.operationFailed.emit(
                    "delete", "La connexion n'a pas pu être supprimée du stockage.")
                return

            self._connections.pop(connection_id, None)
            self._secrets.pop(connection_id, None)

            if connection_id == self._dict_id:
                self.selectDictionaryConnection("")

            self.connectionsChanged.emit()
            self.dictionaryChanged.emit()
            self.operationSucceeded.emit("delete", "Connexion supprimée.")

        except (RepositoryError, CredentialManagerError) as exc:
            self.operationFailed.emit("delete", str(exc))

        except Exception as exc:  # noqa: BLE001
            logger.error("Échec inattendu de la suppression : %s", type(exc).__name__)
            self.operationFailed.emit(
                "delete", f"Erreur inattendue ({type(exc).__name__}).")

    @Slot()
    def refreshOdbcSources(self) -> None:
        self.operationFailed.emit("odbcRefresh",
                                  "La gestion ODBC n'est pas encore disponible.")

    # ------------------------------------------------------------------
    # Dictionnaire : sélection et lecture
    # ------------------------------------------------------------------
    @Slot(str)
    def selectDictionaryConnection(self, connection_id: str) -> None:
        self._dict_id = connection_id if connection_id in self._connections else ""
        self._selected = None
        self._set_save_state(False, "")
        self.refreshDictionary()

    @Slot()
    def refreshDictionary(self) -> None:
        """Recharge le dictionnaire enregistré (aucun accès à la base externe)."""
        self._dict_objects = {}
        self._dict_error = ""
        self._dict_state = "notExplored"

        if self._dict_id in self._pending_syncs:
            self._dict_state = "loading"
        elif self._dict_id:
            try:
                data = self._dictionary.get_exploration(self._dict_id)
                for schema in data["schemas"]:
                    for obj in schema["tables"] + schema["views"]:
                        key = (obj["schema"], obj["name"], obj["type"])
                        self._dict_objects[key] = obj
                if self._dict_objects:
                    self._dict_state = "ready"
            except DataDictionaryError as exc:
                self._dict_state = "error"
                self._dict_error = str(exc)

        if self._selected not in self._dict_objects:
            self._selected = None

        self.dictionaryChanged.emit()
        self.selectedObjectChanged.emit()

    @Slot(str, str, str)
    def selectObject(self, schema: str, name: str, kind: str) -> None:
        key = (schema, name, kind)
        self._selected = key if key in self._dict_objects else None
        self._set_save_state(False, "")
        self.selectedObjectChanged.emit()

    def _get_tree(self) -> list[dict[str, Any]]:
        return [
            {
                "schema": obj["schema"],
                "name": obj["name"],
                "kind": obj["type"],
                "relationCount": _relation_count(obj),
                "columnNames": [c["name"] for c in obj["columns"]],
            }
            for obj in self._dict_objects.values()
        ]

    def _get_stats(self) -> dict[str, int]:
        objects = list(self._dict_objects.values())
        return {
            "connections": len(self._connections),
            "schemas": len({o["schema"] for o in objects}),
            "tables": sum(o["type"] == "table" for o in objects),
            "views": sum(o["type"] == "view" for o in objects),
            "columns": sum(len(o["columns"]) for o in objects),
            "relations": sum(_relation_count(o) for o in objects),
        }

    def _get_selected_object(self) -> dict[str, Any]:
        """Détails de l'objet ouvert, au format d'ObjectDetailsPane ({} si aucun)."""
        obj = self._dict_objects.get(self._selected)
        if obj is None:
            return {}

        relations = []
        for fk in obj.get("foreignKeys", []):
            target = fk["referred_table"]
            if fk["referred_schema"] and fk["referred_schema"] != obj["schema"]:
                target = f"{fk['referred_schema']}.{target}"
            relations.append({
                "column": fk["column"],
                "refTable": target,
                "refColumn": fk["referred_column"],
                "constraint": fk["name"] or "",
            })

        return {
            "schema": obj["schema"],
            "name": obj["name"],
            "kind": obj["type"],
            "description": obj["description"] or "",
            "syncedAt": obj["syncedAt"],
            "columns": [
                {
                    "name": c["name"],
                    "dataType": c["type"],
                    "nullable": c["nullable"],
                    "defaultValue": c["default"] or "",
                    "primaryKey": c["primaryKey"],
                    "description": c["description"] or "",
                }
                for c in obj["columns"]
            ],
            "relations": relations,
            "technical": [],
        }

    dictionaryConnectionId = Property(
        str, lambda self: self._dict_id, notify=dictionaryChanged)
    dictionaryState = Property(
        str, lambda self: self._dict_state, notify=dictionaryChanged)
    dictionaryError = Property(
        str, lambda self: self._dict_error, notify=dictionaryChanged)
    dictionaryTree = Property("QVariantList", _get_tree, notify=dictionaryChanged)
    dictionaryStats = Property("QVariantMap", _get_stats, notify=dictionaryChanged)
    selectedObject = Property(
        "QVariantMap", _get_selected_object, notify=selectedObjectChanged)
    saving = Property(bool, lambda self: self._saving, notify=savingChanged)
    saveError = Property(str, lambda self: self._save_error, notify=savingChanged)

    # ------------------------------------------------------------------
    # Dictionnaire : synchronisation asynchrone
    # ------------------------------------------------------------------
    @Slot()
    def syncDictionary(self) -> None:
        connection_id = self._dict_id
        if connection_id not in self._connections:
            self.operationFailed.emit("dictionarySync", "Sélectionnez une connexion.")
            return
        if connection_id in self._pending_syncs:
            return

        config = self._full_config(connection_id)
        self._pending_syncs.add(connection_id)
        self._dict_state = "loading"
        self._dict_error = ""
        self.dictionaryChanged.emit()
        self._executor.submit(self._run_sync, connection_id, config)

    def _run_sync(self, connection_id: str, config: dict[str, Any]) -> None:
        """Thread de travail : exploration puis enregistrement."""
        error = ""
        try:
            exploration = _business_schemas(
                self._manager.explore_database(config), config)
            if not exploration["schemas"]:
                raise DataDictionaryError(
                    "Aucun schéma à synchroniser. Vérifiez le nom de la base "
                    "et les droits du compte.")
            self._dictionary.save_exploration(exploration)
        except (ConnectionManagerError, DataDictionaryError) as exc:
            error = str(exc)
        except Exception as exc:  # noqa: BLE001
            logger.error("Échec inattendu de la synchronisation : %s",
                         type(exc).__name__)
            error = f"Erreur inattendue ({type(exc).__name__})."
        finally:
            config["password"] = ""
        self._syncCompleted.emit(connection_id, error)

    @Slot(str, str)
    def _on_sync_completed(self, connection_id: str, error: str) -> None:
        self._pending_syncs.discard(connection_id)
        if connection_id not in self._connections:
            return

        if connection_id == self._dict_id:
            self.refreshDictionary()
            if error:
                # Le dictionnaire précédent reste intact dans la base interne.
                self._dict_state = "error"
                self._dict_error = error
                self.dictionaryChanged.emit()

        if error:
            self.operationFailed.emit("dictionarySync", error)
        else:
            self.operationSucceeded.emit("dictionarySync", "Dictionnaire synchronisé.")

    # ------------------------------------------------------------------
    # Dictionnaire : descriptions métier
    # ------------------------------------------------------------------
    @Slot(str, str, str)
    def saveTableDescription(self, schema: str, name: str, text: str) -> None:
        kind = self._kind_of(schema, name)
        self._save_description(
            lambda: self._dictionary.update_table_description(
                self._dict_id, schema, name, kind, text))

    @Slot(str, str, str, str)
    def saveColumnDescription(
        self, schema: str, table: str, column: str, text: str
    ) -> None:
        kind = self._kind_of(schema, table)
        self._save_description(
            lambda: self._dictionary.update_column_description(
                self._dict_id, schema, table, kind, column, text))

    def _kind_of(self, schema: str, name: str) -> str:
        """Les signaux QML n'indiquent pas le type : on prend l'objet ouvert."""
        if self._selected and self._selected[:2] == (schema, name):
            return self._selected[2]
        return "table"

    def _save_description(self, action) -> None:
        # Pendant qu'une page envoie plusieurs descriptions, une erreur reste affichée.
        previous_error = self._save_error
        self._set_save_state(True, previous_error)
        try:
            action()
        except DataDictionaryError as exc:
            self._set_save_state(False, str(exc))
            self.operationFailed.emit("dictionarySave", str(exc))
            return
        self.refreshDictionary()
        self._set_save_state(False, previous_error)
        self.operationSucceeded.emit("dictionarySave", "Description enregistrée.")

    @Slot()
    def clearSaveError(self) -> None:
        """À appeler avant un nouveau lot d'enregistrements."""
        self._set_save_state(False, "")

    def _set_save_state(self, saving: bool, error: str) -> None:
        self._saving = saving
        self._save_error = error
        self.savingChanged.emit()

    # ------------------------------------------------------------------
    # Cycle de vie et méthodes internes
    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._secrets.clear()
        self._pending_tests.clear()
        self._pending_syncs.clear()

    @staticmethod
    def _new_id() -> str:
        return f"conn-{uuid.uuid4().hex[:12]}"

    @staticmethod
    def _clean_config(config: Mapping[str, Any]) -> dict[str, Any]:
        """Ne garde que les champs autorisés. Le mot de passe est écarté ici."""
        record: dict[str, Any] = {}
        for key in _STORED_FIELDS:
            value = config.get(key)
            if value is None:
                continue
            if key == "port":
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
            elif isinstance(value, str):
                value = value.strip()
            record[key] = value

        record["id"] = str(record.get("id", "") or "")
        record["name"] = str(record.get("name", "") or "")
        record["mode"] = str(record.get("mode", "") or "native").lower()
        record["type"] = str(record.get("type", "") or "").lower()
        return record

    @staticmethod
    def _location_of(record: Mapping[str, Any]) -> str:
        if record.get("type") == "sqlite":
            return str(record.get("filePath", ""))
        host = record.get("host", "")
        port = record.get("port", "")
        database = record.get("database", "")
        return f"{host}:{port} / {database}" if port else f"{host} / {database}"

    def _set_status(self, connection_id: str, status: str, message: str) -> None:
        record = self._connections.get(connection_id)
        if record is not None:
            record["status"] = status
            record["statusMessage"] = message
            self.connectionsChanged.emit()

    @staticmethod
    def _to_public(record: Mapping[str, Any]) -> dict[str, Any]:
        public = dict(record)
        public.pop("password", None)
        public.pop("keepExistingPassword", None)
        return public

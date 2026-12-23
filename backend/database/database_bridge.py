"""
AI Data Assistant - Pont QML <-> backend (backend/database/database_bridge.py)

Rôle :
    - recevoir les demandes de DataSourcesPage.qml (sauvegarde, test,
      suppression, actualisation ODBC) ;
    - conserver les connexions dans une collection Python en mémoire
      (première version : rien n'est écrit sur disque) ;
    - tester les connexions avec ConnectionManager, sans bloquer l'interface ;
    - renvoyer à QML des résultats qui ne contiennent JAMAIS de mot de passe.

Correspondance avec les signaux de DataSourcesPage.qml :
    saveRequested(config)          -> saveConnection(config)
    testRequested(connectionId)    -> testConnection(connectionId)
    deleteRequested(connectionId)  -> deleteConnection(connectionId)
    odbcRefreshRequested()         -> refreshOdbcSources()

Gestion des mots de passe :
    - le mot de passe reçu est conservé uniquement dans `_secrets`, un
      dictionnaire privé séparé des configurations ;
    - il n'apparaît dans aucune donnée envoyée à QML, aucun log et aucun message ;
    - c'est une solution provisoire : la version permanente devra le
      confier à un coffre sécurisé (par exemple le trousseau du système).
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


class DatabaseBridge(QObject):
    """Pont entre l'interface QML et le gestionnaire de connexions."""

    # ------------------------------------------------------------------
    # Signaux vers QML
    # ------------------------------------------------------------------

    # La liste des connexions a changé (ajout, modification, suppression, statut).
    connectionsChanged = Signal()

    # Résultat d'un test : dictionnaire issu de ConnectionTestResult.to_dict()
    # (connectionId, success, status, message, errorCode, technicalDetail, durationMs).
    connectionTestFinished = Signal(dict)

    # Opération réussie : (nom de l'opération, message lisible).
    # Noms utilisés : "save", "delete".
    operationSucceeded = Signal(str, str)

    # Opération échouée : (nom de l'opération, message lisible sans secret).
    # Noms utilisés : "save", "test", "delete", "odbcRefresh".
    operationFailed = Signal(str, str)

    # Signal interne : permet au thread de test de rendre son résultat
    # au thread de l'interface de façon sûre.
    _testCompleted = Signal(str, dict)

    def __init__(
        self,
        parent: QObject | None = None,
        manager: ConnectionManager | None = None,
    ) -> None:
        super().__init__(parent)

        self._manager = manager or ConnectionManager()

        # Initialisation du stockage permanent SQLite.
        self._repository = ConnectionRepository()
        self._repository.initialize()

        # Initialisation du coffre sécurisé Windows.
        self._credential_manager = CredentialManager()

        # Registres internes.
        self._connections: dict[str, dict[str, Any]] = {}
        self._secrets: dict[str, str] = {}

        # Chargement des connexions et de leurs mots de passe.
        self._load_saved_connections()

        self._pending_tests: set[str] = set()

        self._executor = ThreadPoolExecutor(
            max_workers=2,
            thread_name_prefix="conn-test",
        )

        self._testCompleted.connect(
            self._on_test_completed,
            Qt.ConnectionType.QueuedConnection,
        )


    def _load_saved_connections(self) -> None:
        """Charge les connexions et leurs mots de passe depuis les stockages."""

        try:
            saved_connections = self._repository.get_all()

            for record in saved_connections:
                connection_id = record["id"]

                # Récupération du mot de passe depuis le coffre Windows.
                password = self._credential_manager.get_password(connection_id)

                if password is not None:
                    self._secrets[connection_id] = password

                record["hasPassword"] = connection_id in self._secrets
                record["location"] = self._location_of(record)
                record["status"] = "unknown"
                record["statusMessage"] = ""

                self._connections[connection_id] = record

            logger.info(
                "%s connexion(s) chargée(s) depuis SQLite.",
                len(self._connections),
            )

        except (RepositoryError, CredentialManagerError):
            logger.exception(
                "Impossible de charger les connexions sauvegardées."
            )
            raise

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------
    @Slot(result="QVariantList")
    def getConnections(self) -> list[dict[str, Any]]:
        """Retourne la liste des connexions (copies, sans mot de passe)."""
        return [self._to_public(record) for record in self._connections.values()]

    def _get_connections_property(self) -> list[dict[str, Any]]:
        return self.getConnections()

    # Propriété liée : `bridge.connections` se met à jour avec connectionsChanged.
    connections = Property("QVariantList", _get_connections_property, notify=connectionsChanged)

    # ------------------------------------------------------------------
    # Sauvegarde (création ou modification)
    # ------------------------------------------------------------------
    @Slot("QVariantMap")
    def saveConnection(self, config: dict[str, Any]) -> None:
        """
        Crée ou modifie une connexion.

        `config` est le dictionnaire envoyé par DataSourcesPage.qml. En
        modification, `keepExistingPassword = True` signifie « conserver le
        mot de passe actuel » (le champ saisi était vide).
        """
        try:
            if not isinstance(config, Mapping):
                raise ConnectionManagerError("Configuration invalide.", code="invalid_config")

            record = self._clean_config(config)
            if not record["name"]:
                raise ConnectionManagerError("Le nom de la connexion est obligatoire.",
                                             code="invalid_config")

            # Validation sans connexion réseau : type pris en charge, champs
            # obligatoires, port, fichier SQLite... Les erreurs levées ici
            # ne contiennent pas de mot de passe.
            self._manager.build_url(record)

            connection_id = record["id"] or self._new_id()
            record["id"] = connection_id
            is_update = connection_id in self._connections


            # --- Gestion sécurisée du mot de passe ---
            new_password = config.get("password")
            keep_existing = config.get("keepExistingPassword") is True

            # Sauvegarder l'ancien mot de passe pour permettre
            # une restauration en cas d'échec de SQLite.
            old_password = self._credential_manager.get_password(
                connection_id
            )

            has_new_password = (
                isinstance(new_password, str) and new_password != ""
            )

            try:
                if has_new_password:
                    self._credential_manager.save_password(
                        connection_id,
                        new_password,
                    )

                elif not keep_existing:
                    self._credential_manager.delete_password(
                        connection_id
                    )

                # --- Enregistrement permanent dans SQLite ---
                persistent_record = {
                    key: record[key]
                    for key in _STORED_FIELDS
                    if key in record
                }

                self._repository.save(persistent_record)

            except RepositoryError:
                # Restaurer l'ancien état du coffre Windows.
                if old_password is not None:
                    self._credential_manager.save_password(
                        connection_id,
                        old_password,
                    )
                else:
                    self._credential_manager.delete_password(
                        connection_id
                    )

                raise

            # Mettre à jour la copie en mémoire uniquement après succès.
            if has_new_password:
                self._secrets[connection_id] = new_password

            elif not keep_existing:
                self._secrets.pop(connection_id, None)


            self.connectionsChanged.emit()
            self.operationSucceeded.emit(
                "save",
                "Connexion modifiée." if is_update else "Connexion enregistrée.",
            )

        except ConnectionManagerError as exc:
            # Messages maîtrisés par ConnectionManager : sans mot de passe.
            self.operationFailed.emit("save", str(exc))

        except CredentialManagerError as exc:
            self.operationFailed.emit("save", str(exc))

        except RepositoryError as exc:
            self.operationFailed.emit("save", str(exc))

        except Exception as exc:  # noqa: BLE001
            # Seul le type de l'erreur est journalisé et transmis, jamais son contenu.
            logger.error("Échec inattendu de la sauvegarde : %s", type(exc).__name__)
            self.operationFailed.emit("save", f"Erreur inattendue ({type(exc).__name__}).")

    # ------------------------------------------------------------------
    # Test
    # ------------------------------------------------------------------
    @Slot(str)
    def testConnection(self, connection_id: str) -> None:
        """
        Teste une connexion enregistrée. Le résultat arrive plus tard par le
        signal connectionTestFinished (le test ne bloque pas l'interface).
        """
        try:
            record = self._connections.get(connection_id)
            if record is None:
                self.operationFailed.emit("test", "Connexion introuvable : enregistrez-la d'abord.")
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
                return  # un test est déjà en cours pour cette connexion

            # Configuration complète pour le gestionnaire : le mot de passe est
            # réintégré ici, uniquement pour la durée du test.
            test_config = {key: record[key] for key in _STORED_FIELDS if key in record}
            if connection_id in self._secrets:
                test_config["password"] = self._secrets[connection_id]

            self._pending_tests.add(connection_id)
            self._set_status(connection_id, "testing", "")
            self._executor.submit(self._run_test, connection_id, test_config)

        except Exception as exc:  # noqa: BLE001
            self._pending_tests.discard(connection_id)
            logger.error("Échec inattendu du lancement du test : %s", type(exc).__name__)
            self.operationFailed.emit("test", f"Erreur inattendue ({type(exc).__name__}).")

    def _run_test(self, connection_id: str, test_config: dict[str, Any]) -> None:
        """Exécuté dans un thread de travail : ne touche à aucun objet Qt, sauf l'émission du signal."""
        try:
            result = self._manager.test_connection(test_config).to_dict()
        except Exception as exc:  # noqa: BLE001
            # test_connection() ne lève normalement jamais ; simple filet de sécurité.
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
            # Le mot de passe ne reste pas dans cette copie locale.
            test_config["password"] = ""
        self._testCompleted.emit(connection_id, result)

    @Slot(str, dict)
    def _on_test_completed(self, connection_id: str, result: dict[str, Any]) -> None:
        """Retour dans le thread de l'interface : met à jour le statut et prévient QML."""
        self._pending_tests.discard(connection_id)
        # Si la connexion a été supprimée pendant le test, on ignore le résultat.
        if connection_id in self._connections:
            self._set_status(
                connection_id,
                "connected" if result.get("success") else "error",
                str(result.get("message", "")),
            )
            self.connectionTestFinished.emit(result)

    # ------------------------------------------------------------------
    # Suppression
    # ------------------------------------------------------------------

    @Slot(str)
    def deleteConnection(self, connection_id: str) -> None:
        """Supprime une connexion et son mot de passe du stockage."""

        try:
            if connection_id not in self._connections:
                self.operationFailed.emit("delete", "Connexion introuvable.")
                return

            # Récupérer temporairement le mot de passe pour permettre
            # une restauration si la suppression SQLite échoue.
            old_password = self._credential_manager.get_password(connection_id)

            # Supprimer le mot de passe du coffre Windows.
            self._credential_manager.delete_password(connection_id)

            try:
                # Supprimer la connexion une seule fois dans SQLite.
                deleted = self._repository.delete(connection_id)

                if not deleted:
                    # Restaurer le mot de passe si SQLite n'a rien supprimé.
                    if old_password is not None:
                        self._credential_manager.save_password(
                            connection_id,
                            old_password,
                        )

                    self.operationFailed.emit(
                        "delete",
                        "La connexion n'a pas pu être supprimée du stockage.",
                    )
                    return

            except RepositoryError:
                # Restaurer le mot de passe si SQLite rencontre une erreur.
                if old_password is not None:
                    self._credential_manager.save_password(
                        connection_id,
                        old_password,
                    )
                raise

            # Nettoyer les registres en mémoire.
            self._connections.pop(connection_id, None)
            self._secrets.pop(connection_id, None)

            self.connectionsChanged.emit()
            self.operationSucceeded.emit(
                "delete",
                "Connexion supprimée.",
            )

        except RepositoryError as exc:
            self.operationFailed.emit("delete", str(exc))

        except CredentialManagerError as exc:
            self.operationFailed.emit("delete", str(exc))

        except Exception as exc:
            logger.error(
                "Échec inattendu de la suppression : %s",
                type(exc).__name__,
            )
            self.operationFailed.emit(
                "delete",
                f"Erreur inattendue ({type(exc).__name__}).",
            )


    # ------------------------------------------------------------------
    # ODBC (non implémenté dans cette version)
    # ------------------------------------------------------------------
    @Slot()
    def refreshOdbcSources(self) -> None:
        """Répond à odbcRefreshRequested() : la gestion ODBC viendra plus tard."""
        self.operationFailed.emit("odbcRefresh", "La gestion ODBC n'est pas encore disponible.")

    # ------------------------------------------------------------------
    # Cycle de vie
    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        """
        Libère les ressources. À appeler à la fermeture de l'application,
        par exemple : app.aboutToQuit.connect(bridge.shutdown)
        """
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._secrets.clear()
        self._pending_tests.clear()

    # ------------------------------------------------------------------
    # Méthodes internes
    # ------------------------------------------------------------------
    @staticmethod
    def _new_id() -> str:
        return f"conn-{uuid.uuid4().hex[:12]}"

    @staticmethod
    def _clean_config(config: Mapping[str, Any]) -> dict[str, Any]:
        """Ne garde que les champs autorisés, nettoyés. Le mot de passe est écarté ici."""
        record: dict[str, Any] = {}
        for key in _STORED_FIELDS:
            value = config.get(key)
            if value is None:
                continue
            if key == "port":
                # QML envoie parfois un nombre à virgule (5432.0).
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
        """Texte d'emplacement affiché sur la carte de la connexion."""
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
        """Copie destinée à QML. Garde-fou : aucun champ sensible ne peut s'y glisser."""
        public = dict(record)
        public.pop("password", None)
        public.pop("keepExistingPassword", None)
        return public

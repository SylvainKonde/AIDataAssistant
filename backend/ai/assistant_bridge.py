"""
Pont QML <-> assistant IA (exposé sous le nom « assistantBridge »).

Tous les appels réseau et SQL se font dans un pool dédié. Chaque demande porte
un numéro de conversation : une réponse périmée est ignorée.
"""

from __future__ import annotations

import copy
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot

from backend.ai.assistant_service import AssistantService, Cancelled
from backend.ai.provider import AIError
from backend.ai.provider_manager import ProviderManager
from backend.database.database_bridge import _business_schemas
from backend.database.sql_query_executor import SqlQueryExecutor
from backend.history.conversation_repository import (
    ConversationError,
    ConversationRepository,
)
from backend.storage.data_dictionary_repository import (
    DataDictionaryError,
    DataDictionaryRepository,
)

logger = logging.getLogger(__name__)

# Erreurs qui concernent le fournisseur (et non la question).
_PROVIDER_ERRORS = {"invalid_key", "quota", "network", "timeout", "server",
                    "model_not_found", "sdk_missing", "vault"}


class AssistantBridge(QObject):
    conversationChanged = Signal()
    providerChanged = Signal()
    historyChanged = Signal()

    _sqlReady = Signal(int, str)
    _answered = Signal(int, str, object, str)     # (numéro, question, Outcome, erreur)
    _providerDone = Signal(int, object, str)      # (révision, modèles, erreur)

    def __init__(self, database: Any, providers: ProviderManager | None = None,
                 service: AssistantService | None = None,
                 dictionary: DataDictionaryRepository | None = None,
                 parent: QObject | None = None,
                 history: ConversationRepository | None = None) -> None:
        super().__init__(parent)
        self._database = database
        self._providers = providers or ProviderManager()
        self._service = service or AssistantService(self._providers, SqlQueryExecutor())
        self._dictionary = dictionary or DataDictionaryRepository()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="assistant")
        self._closing = False

        self._connection_id = ""
        self._generation = 0
        self._cancel = threading.Event()
        self._reset_state()

        # Historique : une panne ne doit pas bloquer l'assistant.
        self._store: ConversationRepository | None = history or ConversationRepository()
        self._conversations: list[dict[str, Any]] = []
        self._secrets: tuple[str, ...] = ()
        try:
            self._store.initialize()
            self._conversations = self._store.list_conversations()
        except ConversationError as exc:
            self._store = None
            self._error = str(exc)

        self._has_key = self._providers.has_api_key()
        self._models: list[str] = []
        self._testing = False
        self._key_revision = 0
        self._provider_error = ""
        self._provider_info = ""

        queued = Qt.ConnectionType.QueuedConnection
        self._sqlReady.connect(self._on_sql_ready, queued)
        self._answered.connect(self._on_answered, queued)
        self._providerDone.connect(self._on_provider_done, queued)
        database.connectionInvalidated.connect(self._on_connection_invalidated)
        database.connectionsChanged.connect(self.historyChanged)

    # ------------------------------------------------------------------
    # Propriétés
    # ------------------------------------------------------------------
    def _state(self) -> str:
        if not self._has_key or not self._providers.provider.is_available():
            return "unconfigured"
        if self._processing or self._testing:
            return "busy"
        return "error" if self._provider_error else "ready"

    def _status_text(self) -> str:
        if not self._providers.provider.is_available():
            return "Le paquet google-genai n'est pas installé."
        return self._provider_error or self._provider_info

    selectedConnectionId = Property(
        str, lambda s: s._connection_id, notify=conversationChanged)
    messages = Property("QVariantList", lambda s: list(s._messages), notify=conversationChanged)
    generatedSql = Property(str, lambda s: s._sql, notify=conversationChanged)
    queryResult = Property("QVariant", lambda s: s._result, notify=conversationChanged)
    processing = Property(bool, lambda s: s._processing, notify=conversationChanged)
    errorMessage = Property(str, lambda s: s._error, notify=conversationChanged)

    def _conversation_list(self) -> list[dict[str, str]]:
        names = self._connection_names()
        return [{"id": c["id"], "title": c["title"], "date": self._local(c["updatedAt"]),
                 "connectionName": names.get(c["connectionId"], "Connexion supprimée")}
                for c in self._conversations]

    conversations = Property("QVariantList", _conversation_list, notify=historyChanged)
    currentConversationId = Property(
        str, lambda s: s._conversation_id, notify=conversationChanged)
    restoredNotice = Property(str, lambda s: s._notice, notify=conversationChanged)

    hasExchange = Property(bool, lambda s: s._exchange is not None, notify=conversationChanged)

    def report_snapshot(self) -> dict[str, Any] | None:
        """Copie du dernier échange réussi, pour l'éditeur de rapports."""
        return copy.deepcopy(self._exchange)

    def _remember_exchange(self, question: str, answer: str, sql: str,
                           result: dict | None, executed: str, explains: bool) -> None:
        self._exchange = {
            "question": question, "answer": answer, "sql": sql,
            "result": copy.deepcopy(result), "executedAt": executed,
            "connectionName": self._connection_names().get(self._connection_id, ""),
            "explainsData": explains,
        }

    providerState = Property(str, _state, notify=providerChanged)
    providerStatusText = Property(str, _status_text, notify=providerChanged)
    providerName = Property(str, lambda s: s._providers.provider.label, notify=providerChanged)
    hasApiKey = Property(bool, lambda s: s._has_key, notify=providerChanged)
    models = Property("QVariantList", lambda s: list(s._models), notify=providerChanged)
    model = Property(str, lambda s: s._providers.model, notify=providerChanged)
    sendResults = Property(bool, lambda s: s._providers.send_results, notify=providerChanged)

    # ------------------------------------------------------------------
    # Conversation
    # ------------------------------------------------------------------
    def _reset_state(self) -> None:
        self._messages: list[dict[str, str]] = []
        self._history: list[dict[str, str]] = []
        self._sql = ""
        self._result: dict[str, Any] | None = None
        self._processing = False
        self._error = ""
        self._conversation_id = ""
        self._notice = ""
        self._exchange: dict[str, Any] | None = None

    def _abandon(self) -> None:
        if self._processing:
            self._record("error", "interrupted", "Traitement abandonné avant la réponse.")
        self._generation += 1
        self._cancel.set()
        self._cancel = threading.Event()

    def _notify(self) -> None:
        self.conversationChanged.emit()
        self.providerChanged.emit()

    @Slot()
    def newConversation(self) -> None:
        self._abandon()
        self._reset_state()
        self._provider_error = ""
        self._notify()

    @Slot(str)
    def selectConnection(self, connection_id: str) -> None:
        if connection_id != self._connection_id:
            self._connection_id = connection_id
            self.newConversation()

    def _refuse(self, message: str) -> bool:
        self._error = message
        self.conversationChanged.emit()
        return False

    @Slot(str, str, result=bool)
    def submitQuestion(self, question: str, connection_id: str) -> bool:
        """Retourne False si la question n'est pas prise en charge."""
        question = question.strip()
        if self._closing or self._processing:
            return False
        if not question:
            return self._refuse("Saisissez une question.")
        config = self._database.connection_config(connection_id)
        if config is None or connection_id != self._connection_id:
            return self._refuse("Sélectionnez une connexion valide.")
        self._has_key = self._providers.has_api_key()
        if not self._has_key:
            self.providerChanged.emit()
            return self._refuse("Configurez d'abord votre clé API Gemini.")

        self._messages.append({"role": "user", "content": question})
        self._sql, self._result, self._error, self._notice = "", None, "", ""
        self._processing = True
        self._secrets = tuple(filter(None, (str(config.get("password") or ""),
                                            self._current_key())))
        if self._store and not self._conversation_id:
            try:
                self._conversation_id = self._store.create(
                    connection_id, question, self._secrets)
            except ConversationError as exc:
                self._error = str(exc)
        self._record("user", "question", question)
        self._notify()
        self._pool.submit(self._run_question, self._generation, self._cancel,
                          question, config, list(self._history))
        return True

    def _run_question(self, generation: int, cancel: threading.Event, question: str,
                      config: dict[str, Any], history: list[dict[str, str]]) -> None:
        """Thread de travail."""
        outcome, error = None, ""
        try:
            exploration = self._load_schema(config)
            if cancel.is_set():
                return
            outcome = self._service.answer(
                question, config, exploration, history, cancel.is_set,
                lambda sql: self._emit(self._sqlReady, generation, sql))
        except Cancelled:
            return
        except AIError as exc:
            outcome, error = exc, str(exc)
        except Exception as exc:  # noqa: BLE001
            # ConnectionManagerError : messages déjà contrôlés.
            logger.error("Échec de l'assistant : %s", type(exc).__name__)
            error = (str(exc) if getattr(exc, "code", None)
                     else f"Erreur inattendue ({type(exc).__name__}).")
        finally:
            config["password"] = ""
        self._emit(self._answered, generation, question, outcome, error)

    def _load_schema(self, config: dict[str, Any]) -> dict[str, Any]:
        """Dictionnaire enregistré (avec descriptions), sinon exploration directe."""
        try:
            stored = _business_schemas(
                self._dictionary.get_exploration(config["id"]), config)
            if stored["schemas"]:
                return stored
        except DataDictionaryError:
            logger.warning("Dictionnaire illisible : exploration directe.")
        return _business_schemas(self._database.explore_structure(config), config)

    @staticmethod
    def _emit(signal: Any, *args: Any) -> None:
        try:
            signal.emit(*args)
        except RuntimeError:  # Objet Qt détruit pendant la fermeture.
            pass

    @Slot(int, str)
    def _on_sql_ready(self, generation: int, sql: str) -> None:
        if generation == self._generation and not self._closing:
            self._sql = sql
            self.conversationChanged.emit()

    @Slot(int, str, object, str)
    def _on_answered(self, generation: int, question: str, outcome: Any, error: str) -> None:
        if generation != self._generation or self._closing:
            return
        self._processing = False
        if isinstance(outcome, AIError):
            if outcome.code in _PROVIDER_ERRORS:
                self._provider_error = error
            outcome = None
        elif outcome is not None:
            self._provider_error = ""
        if outcome is None:
            self._error = error
            self._messages.append({"role": "error", "content": error})
            self._record("error", "error", error, error=error)
        else:
            self._sql, self._result, self._error = outcome.sql, outcome.result, outcome.error
            self._messages.append({"role": "error" if outcome.error else "assistant",
                                   "content": outcome.message})
            turn = {"question": question}
            turn["clarificationDemandee" if outcome.clarification else "sql"] = (
                outcome.message if outcome.clarification else outcome.sql)
            self._history.append(turn)
            kind = ("error" if outcome.error
                    else "clarification" if outcome.clarification else "answer")
            result = outcome.result if outcome.result and outcome.result["success"] else None
            self._record("error" if outcome.error else "assistant", kind,
                         outcome.stored_message or outcome.message,
                         sql=outcome.sql, error=outcome.error, summary=result)
            if kind == "answer":
                self._remember_exchange(
                    question, outcome.message, outcome.sql, result,
                    datetime.now().strftime("%d/%m/%Y %H:%M"),
                    bool(outcome.stored_message) and outcome.stored_message != outcome.message)
        self._notify()

    @Slot(str)
    def _on_connection_invalidated(self, connection_id: str) -> None:
        if connection_id != self._connection_id:
            return
        self._abandon()
        self._reset_state()
        if self._database.connection_config(connection_id) is None:
            self._connection_id = ""
        self._error = "La connexion a été modifiée ou supprimée : conversation réinitialisée."
        self._notify()

    # ------------------------------------------------------------------
    # Historique
    # ------------------------------------------------------------------
    @staticmethod
    def _local(iso: str) -> str:
        return datetime.fromisoformat(iso).astimezone().strftime("%d/%m/%Y %H:%M")

    def _connection_names(self) -> dict[str, str]:
        return {str(c["id"]): str(c["name"]) for c in self._database.getConnections()}

    def _current_key(self) -> str:
        try:
            return self._providers.api_key()
        except AIError:
            return ""

    def _refresh_history(self) -> None:
        if self._store:
            try:
                self._conversations = self._store.list_conversations()
            except ConversationError as exc:
                self._error = str(exc)
        self.historyChanged.emit()

    def _record(self, role: str, kind: str, content: str, **details: Any) -> None:
        if not self._store or not self._conversation_id:
            return
        try:
            self._store.add_message(self._conversation_id, role, kind, content,
                                    secrets=self._secrets, **details)
        except ConversationError as exc:
            self._error = str(exc)
        self._refresh_history()

    @Slot(str)
    def openConversation(self, conversation_id: str) -> None:
        """Restaure messages et SQL. Aucune requête n'est lancée."""
        if self._closing or not self._store or conversation_id == self._conversation_id:
            return
        try:
            data = self._store.get(conversation_id)
        except ConversationError as exc:
            self._refuse(str(exc))
            return
        if data is None:
            self._refresh_history()
            return

        self._abandon()
        self._reset_state()
        self._provider_error = ""
        self._conversation_id = conversation_id
        self._connection_id = data["connectionId"]

        question, last_run = "", None
        for message in data["messages"]:
            self._messages.append({"role": message["role"], "content": message["content"]})
            if message["role"] == "user":
                question = message["content"]
            elif message["kind"] == "clarification":
                self._history.append(
                    {"question": question, "clarificationDemandee": message["content"]})
            elif message["sql"]:
                self._history.append({"question": question, "sql": message["sql"]})
                self._sql = message["sql"]
            if message["summary"]:
                last_run = message

        notice = "Conversation restaurée : aucune requête n'a été réexécutée."
        if last_run:
            notice += (f" Dernier résultat le {self._local(last_run['createdAt'])} : "
                       f"{last_run['summary'].get('rowCount', 0)} ligne(s), non conservées.")
        if self._connection_id not in self._connection_names():
            notice += " La connexion utilisée n'existe plus : consultation seule."
        self._notice = notice
        # Conversation restaurée : texte seulement, les lignes n'existent plus.
        asked = ""
        for message in data["messages"]:
            if message["role"] == "user":
                asked = message["content"]
            elif message["kind"] == "answer":
                self._remember_exchange(asked, message["content"], message["sql"], None,
                                        self._local(message["createdAt"]), False)
        self._notify()

    @Slot(str)
    def deleteConversation(self, conversation_id: str) -> None:
        if not self._store:
            return
        if conversation_id == self._conversation_id:
            self._conversation_id = ""  # rien ne sera réécrit dans celle-ci
            self.newConversation()
        try:
            self._store.delete(conversation_id)
        except ConversationError as exc:
            self._refuse(str(exc))
        self._refresh_history()

    @Slot(str, str)
    def renameConversation(self, conversation_id: str, title: str) -> None:
        if not self._store:
            return
        try:
            self._store.rename(conversation_id, title)
        except ConversationError as exc:
            self._refuse(str(exc))
        self._refresh_history()

    # ------------------------------------------------------------------
    # Fournisseur
    # ------------------------------------------------------------------
    def _key_action(self, action: Any, success: str) -> bool:
        self._key_revision += 1
        self._testing = False
        try:
            action()
            self._provider_error, self._provider_info, ok = "", success, True
        except AIError as exc:
            self._provider_error, self._provider_info, ok = str(exc), "", False
        self._has_key = self._providers.has_api_key()
        self.providerChanged.emit()
        return ok

    @Slot(str, result=bool)
    def saveApiKey(self, key: str) -> bool:
        return self._key_action(lambda: self._providers.save_api_key(key),
                                "Clé enregistrée. Testez la connexion.")

    @Slot()
    def deleteApiKey(self) -> None:
        self._models = []
        self._key_action(self._providers.delete_api_key, "Clé supprimée.")

    @Slot(str)
    def setModel(self, model: str) -> None:
        if model in self._models:
            self._providers.set_option("model", model)
            self._provider_error = ""
            self.providerChanged.emit()

    @Slot(bool)
    def setSendResults(self, enabled: bool) -> None:
        self._providers.set_option("sendResults", bool(enabled))
        self.providerChanged.emit()

    @Slot()
    def testProvider(self) -> None:
        if self._testing or self._closing:
            return
        self._testing = True
        self._provider_error, self._provider_info = "", "Test en cours…"
        self.providerChanged.emit()
        self._pool.submit(self._run_test, self._key_revision)

    def _run_test(self, revision: int) -> None:
        models, error = [], ""
        try:
            models = self._providers.test()
        except AIError as exc:
            error = str(exc)
        except Exception as exc:  # noqa: BLE001
            logger.error("Échec du test IA : %s", type(exc).__name__)
            error = f"Erreur inattendue ({type(exc).__name__})."
        self._emit(self._providerDone, revision, models, error)

    @Slot(int, object, str)
    def _on_provider_done(self, revision: int, models: list[str], error: str) -> None:
        if revision != self._key_revision or self._closing:
            return
        self._testing = False
        self._models = models or self._models
        self._provider_error = error
        self._provider_info = "" if error else "Connexion à Gemini réussie."
        self.providerChanged.emit()

    def shutdown(self) -> None:
        self._abandon()
        self._processing = False
        self._closing = True
        self._pool.shutdown(wait=False, cancel_futures=True)

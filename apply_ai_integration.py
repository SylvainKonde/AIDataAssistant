"""
Raccorde l'assistant IA aux fichiers existants.

À lancer depuis la racine du projet : python apply_ai_integration.py
Tout est vérifié avant la première écriture ; chaque fichier modifié est
d'abord copié en « .bak ». Relancer le script ne change rien.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def patch(text, marker, edits, name):
    if marker in text:
        return text
    for old, new in edits:
        if text.count(old) != 1:
            sys.exit(f"ARRÊT : repère introuvable ou ambigu dans {name} :\n{old}\n"
                     "Aucun fichier n'a été modifié.")
        text = text.replace(old, new)
    return text


BRIDGE = [
    ("    sqlQueryFinished = Signal(dict)\n",
     "    sqlQueryFinished = Signal(dict)\n"
     "    # Connexion modifiée ou supprimée (écouté par l'assistant IA).\n"
     "    connectionInvalidated = Signal(str)\n"),
    ('        """Marque comme abandonnées les requêtes de cette connexion."""\n',
     '        """Marque comme abandonnées les requêtes de cette connexion."""\n'
     "        self.connectionInvalidated.emit(connection_id)\n"),
    ("    # ------------------------------------------------------------------\n"
     "    # Requêtes SQL en lecture seule\n",
     "    # ------------------------------------------------------------------\n"
     "    # Accès interne (Python uniquement, jamais exposé à QML)\n"
     "    # ------------------------------------------------------------------\n"
     "    def connection_config(self, connection_id: str) -> dict[str, Any] | None:\n"
     '        """Copie de la configuration avec secret, ou None."""\n'
     "        if self._closing or connection_id not in self._connections:\n"
     "            return None\n"
     "        return self._full_config(connection_id)\n\n"
     "    def explore_structure(self, config: Mapping[str, Any]) -> dict[str, Any]:\n"
     '        """Métadonnées de la base (appel bloquant : thread de travail)."""\n'
     "        return self._manager.explore_database(config)\n\n"
     "    # ------------------------------------------------------------------\n"
     "    # Requêtes SQL en lecture seule\n"),
]

MAIN_PY = [
    ("from backend.database.database_bridge import DatabaseBridge\n",
     "from backend.ai.assistant_bridge import AssistantBridge\n"
     "from backend.database.database_bridge import DatabaseBridge\n"),
    ("    app.aboutToQuit.connect(bridge.shutdown)\n",
     "    assistant = AssistantBridge(bridge)\n"
     "    app.aboutToQuit.connect(assistant.shutdown)\n"
     "    app.aboutToQuit.connect(bridge.shutdown)\n"),
    ('    engine.rootContext().setContextProperty("databaseBridge", bridge)\n',
     '    engine.rootContext().setContextProperty("databaseBridge", bridge)\n'
     '    engine.rootContext().setContextProperty("assistantBridge", assistant)\n'),
    ("        bridge.shutdown()\n        return 1\n",
     "        assistant.shutdown()\n        bridge.shutdown()\n        return 1\n"),
]

MAIN_QML = [
    ('        case "dictionary":  return dataDictionaryPage\n',
     '        case "dictionary":  return dataDictionaryPage\n'
     '        case "assistant":   return assistantPage\n'),
    ('    property string aiEngineStatus: "unconfigured"\n',
     "    property string aiEngineStatus: assistantBridge.providerState\n"),
    ('    property string aiEngineName: ""\n',
     "    property string aiEngineName: assistantBridge.providerName\n"),
    ("    // ==================================================================\n"
     "    // PAGE PROVISOIRE",
     """    // ==================================================================
    // PAGE : ASSISTANT IA (l'état de la conversation reste côté Python)
    // ==================================================================
    Component {
        id: assistantPage

        AssistantPage {
            connections: databaseBridge.connections
            selectedConnectionId: assistantBridge.selectedConnectionId
            messages: assistantBridge.messages
            generatedSql: assistantBridge.generatedSql
            queryResult: assistantBridge.queryResult
            processing: assistantBridge.processing
            errorMessage: assistantBridge.errorMessage
            providerState: assistantBridge.providerState
            providerStatusText: assistantBridge.providerStatusText
            hasApiKey: assistantBridge.hasApiKey
            models: assistantBridge.models
            model: assistantBridge.model
            sendResults: assistantBridge.sendResults

            onConnectionSelected: (connectionId) => assistantBridge.selectConnection(connectionId)
            onQuestionSubmitted: (question, connectionId) => {
                if (!assistantBridge.submitQuestion(question, connectionId))
                    draft = question
            }
            onNewConversationRequested: assistantBridge.newConversation()
            onOpenConnectionsRequested: root.navigateTo("connections")
            onSaveApiKeyRequested: (key) => assistantBridge.saveApiKey(key)
            onDeleteApiKeyRequested: assistantBridge.deleteApiKey()
            onTestProviderRequested: assistantBridge.testProvider()
            onModelSelected: (model) => assistantBridge.setModel(model)
            onSendResultsToggled: (enabled) => assistantBridge.setSendResults(enabled)
        }
    }

    // ==================================================================
    // PAGE PROVISOIRE"""),
]

REQUIREMENTS = {"google-genai": "google-genai>=3.12,<4", "sqlalchemy": "SQLAlchemy>=2.0",
                "sqlglot": "sqlglot>=30,<31", "keyring": "keyring"}

NEW_FILES = ["backend/database/sql_query_executor.py",
             *(f"backend/ai/{n}.py" for n in (
                 "__init__", "provider", "gemini_provider", "provider_manager",
                 "schema_context", "assistant_service", "assistant_bridge")),
             "frontend/components/AiSettingsDialog.qml", "frontend/pages/AssistantPage.qml"]


def main():
    targets = {
        "backend/database/database_bridge.py": ("connectionInvalidated", BRIDGE),
        "main.py": ("AssistantBridge", MAIN_PY),
        "frontend/main.qml": ("assistantBridge", MAIN_QML),
    }
    missing = [p for p in [*targets, *NEW_FILES] if not (ROOT / p).is_file()]
    if missing:
        sys.exit("ARRÊT : fichiers absents : " + ", ".join(missing))
    bridge = (ROOT / "backend/database/database_bridge.py").read_text(encoding="utf-8")
    if "_cancel_queries" not in bridge:
        sys.exit("ARRÊT : installez d'abord le database_bridge.py avec executeSqlQuery.")

    changes = {}
    for name, (marker, edits) in targets.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        changes[name] = (text, patch(text, marker, edits, name))

    req = ROOT / "requirements.txt"
    old = req.read_text(encoding="utf-8") if req.is_file() else ""
    present = old.lower()
    added = [line for key, line in REQUIREMENTS.items() if key not in present]
    new = old.rstrip("\n") + "\n" + "\n".join(added) + "\n" if added else old
    changes["requirements.txt"] = (old, new.lstrip("\n"))

    project = ROOT / "pyproject.toml"
    if project.is_file():
        old = project.read_text(encoding="utf-8")
        extra = [p for p in NEW_FILES if f'"{p}"' not in old]
        new = old.replace("files = [", "files = [" + "".join(f'"{p}", ' for p in extra), 1)
        changes["pyproject.toml"] = (old, new)

    for name, (before, after) in changes.items():
        if before == after:
            print(f"inchangé : {name}")
            continue
        path = ROOT / name
        if path.is_file():
            path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
        path.write_text(after, encoding="utf-8")
        print(f"modifié  : {name}")


if __name__ == "__main__":
    main()

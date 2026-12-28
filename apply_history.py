"""
Raccorde l'historique à main.qml et pyproject.toml (copies « .bak »).
À lancer depuis la racine du projet, après avoir extrait l'archive.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ANCHOR = ("            onConnectionSelected: (connectionId) => "
          "assistantBridge.selectConnection(connectionId)\n")
ADDITION = """            conversations: assistantBridge.conversations
            currentConversationId: assistantBridge.currentConversationId
            restoredNotice: assistantBridge.restoredNotice
            onConversationSelected: (conversationId) => assistantBridge.openConversation(conversationId)
            onConversationDeleteRequested: (conversationId) => assistantBridge.deleteConversation(conversationId)
            onConversationRenameRequested: (conversationId, title) =>
                assistantBridge.renameConversation(conversationId, title)
"""
FILES = ["backend/history/__init__.py", "backend/history/conversation_repository.py",
         "frontend/components/ConversationSidebar.qml",
         "tests/__init__.py", "tests/test_conversation_history.py",
         "tests/test_assistant_history.py"]


def write(path, text):
    path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    path.write_text(text, encoding="utf-8")
    print("modifié :", path.name)


def main():
    missing = [f for f in [*FILES, "frontend/main.qml"] if not (ROOT / f).is_file()]
    if missing:
        sys.exit("ARRÊT : fichiers absents : " + ", ".join(missing))
    qml = ROOT / "frontend/main.qml"
    text = qml.read_text(encoding="utf-8")
    if "assistantBridge.conversations" not in text:
        if text.count(ANCHOR) != 1:
            sys.exit("ARRÊT : la page Assistant n'est pas raccordée comme prévu dans "
                     "main.qml (lancez d'abord apply_ai_integration.py).")
        write(qml, text.replace(ANCHOR, ANCHOR + ADDITION))

    project = ROOT / "pyproject.toml"
    if project.is_file():
        text = project.read_text(encoding="utf-8")
        extra = [f for f in FILES if f'"{f}"' not in text]
        if extra and "files = [" in text:
            write(project, text.replace(
                "files = [", "files = [" + "".join(f'"{f}", ' for f in extra), 1))


if __name__ == "__main__":
    main()

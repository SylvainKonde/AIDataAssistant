
"""
AI Data Assistant - Point d'entrée de l'application.

Rôle :
    - Initialiser l'application Qt.
    - Charger l'interface QML.
    - Initialiser le pont entre Python et QML.
    - Exposer DatabaseBridge à l'interface.
    - Fermer proprement les ressources à la fermeture.
"""

import sys
from pathlib import Path

from PySide6.QtCore import QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from backend.database.database_bridge import DatabaseBridge


# ---------------------------------------------------------
# CHEMINS DE L'APPLICATION
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
QML_MAIN_FILE = BASE_DIR / "frontend" / "main.qml"


# ---------------------------------------------------------
# FONCTION PRINCIPALE
# ---------------------------------------------------------

def qt_message_handler(mode, context, message):
    location = ""

    if context.file:
        location = f"{context.file}:{context.line}"

    print(
        f"\n[QT MESSAGE] {mode} | {location}\n{message}\n",
        file=sys.stderr,
        flush=True
    )

def main() -> int:

    # Capturer tous les messages internes de Qt et QML
    qInstallMessageHandler(qt_message_handler)

    # Vérifier l'existence du fichier QML principal
    if not QML_MAIN_FILE.is_file():
        print(f"ERREUR : fichier QML introuvable : {QML_MAIN_FILE}")
        return 1

    # Initialiser l'application Qt
    app = QGuiApplication(sys.argv)
    app.setApplicationName("AI Data Assistant")
    app.setOrganizationName("AI Data Assistant")

    # Initialiser le moteur QML
    engine = QQmlApplicationEngine()

    def handle_qml_warnings(warnings):
        for warning in warnings:
            print("ERREUR QML :", warning.toString())

    engine.warnings.connect(handle_qml_warnings)

    # Initialiser le pont Python-QML
    bridge = DatabaseBridge()

    # Exposer DatabaseBridge à QML
    engine.rootContext().setContextProperty(
        "databaseBridge",
        bridge
    )

    # Fermer proprement les ressources à la fermeture
    app.aboutToQuit.connect(bridge.shutdown)

    # Charger l'interface principale
    engine.load(QUrl.fromLocalFile(str(QML_MAIN_FILE)))

    # Vérifier le chargement de l'interface
    if not engine.rootObjects():
        print("ERREUR : impossible de charger l'interface QML.")
        bridge.shutdown()
        return 1

    # Lancer l'application
    return app.exec()


# ---------------------------------------------------------
# POINT D'ENTRÉE
# ---------------------------------------------------------

if __name__ == "__main__":
    sys.exit(main())

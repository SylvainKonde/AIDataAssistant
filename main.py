"""
AI Data Assistant - Point d'entrée de l'application.

Rôle :
    - configurer la journalisation ;
    - initialiser l'application Qt ;
    - préparer la base interne (connexions et dictionnaire de données) ;
    - exposer DatabaseBridge à QML sous le nom « databaseBridge » ;
    - charger l'interface et libérer les ressources à la fermeture.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QtMsgType, QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from backend.ai.assistant_bridge import AssistantBridge
from backend.database.database_bridge import DatabaseBridge
from backend.reports.report_bridge import ReportBridge
from backend.storage.connection_repository import RepositoryError
from backend.storage.credential_manager import CredentialManagerError
from backend.storage.data_dictionary_repository import (
    DataDictionaryError,
    DataDictionaryRepository,
)

BASE_DIR = Path(__file__).resolve().parent
QML_MAIN_FILE = BASE_DIR / "frontend" / "main.qml"

logger = logging.getLogger("ai_data_assistant")

_QT_LEVELS = {
    QtMsgType.QtDebugMsg: logging.DEBUG,
    QtMsgType.QtInfoMsg: logging.INFO,
    QtMsgType.QtWarningMsg: logging.WARNING,
    QtMsgType.QtCriticalMsg: logging.ERROR,
    QtMsgType.QtFatalMsg: logging.CRITICAL,
}


def qt_message_handler(mode, context, message) -> None:
    """Redirige les messages Qt et QML vers le module logging."""
    location = f" ({context.file}:{context.line})" if context.file else ""
    logging.getLogger("qt").log(
        _QT_LEVELS.get(mode, logging.WARNING), "%s%s", message, location
    )


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    qInstallMessageHandler(qt_message_handler)

    if not QML_MAIN_FILE.is_file():
        logger.error("Fichier QML introuvable : %s", QML_MAIN_FILE)
        return 1

    app = QGuiApplication(sys.argv)
    app.setApplicationName("AI Data Assistant")
    app.setOrganizationName("AI Data Assistant")

    # Préparation de la base interne et du coffre des mots de passe.
    try:
        DataDictionaryRepository().initialize()
        bridge = DatabaseBridge()
    except (DataDictionaryError, RepositoryError, CredentialManagerError) as exc:
        logger.critical("Démarrage impossible : %s", exc)
        return 1

    assistant = AssistantBridge(bridge)
    reports = ReportBridge()
    reports.set_source(assistant.report_snapshot)
    app.aboutToQuit.connect(reports.shutdown)
    app.aboutToQuit.connect(assistant.shutdown)
    app.aboutToQuit.connect(bridge.shutdown)

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("databaseBridge", bridge)
    engine.rootContext().setContextProperty("assistantBridge", assistant)
    engine.rootContext().setContextProperty("reportBridge", reports)
    engine.load(QUrl.fromLocalFile(str(QML_MAIN_FILE)))

    if not engine.rootObjects():
        logger.critical("Impossible de charger l'interface QML.")
        assistant.shutdown()
        bridge.shutdown()
        return 1

    exit_code = app.exec()

    # Détruire le moteur avant le pont évite des erreurs QML à la fermeture.
    del engine
    return exit_code


if __name__ == "__main__":
    sys.exit(main())

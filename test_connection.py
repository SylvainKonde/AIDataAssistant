"""
AI Data Assistant - Script de test de ConnectionManager (test_connection.py)

À placer à la racine du projet, au même niveau que le dossier `backend/`.

Ce script :
    1. crée une petite base SQLite de test (test_connection.db) ;
    2. teste une connexion à cette base avec ConnectionManager ;
    3. affiche le résultat (succès ou échec, message, durée).

Lancement, depuis la racine du projet :
    python test_connection.py

Aucune base PostgreSQL, MySQL ou SQL Server n'est nécessaire : seul SQLite
(inclus dans Python) est utilisé.
"""

import sqlite3
import sys
from pathlib import Path

# Dossier racine du projet : celui qui contient ce fichier.
# Ajouté au chemin d'import pour que `import backend...` fonctionne
# quel que soit le dossier depuis lequel le script est lancé.
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Fichier de base de test, à la racine du projet.
DB_PATH = BASE_DIR / "test_connection.db"


def create_test_database(path: Path) -> None:
    """
    Crée (ou recrée) une petite base SQLite de test avec le module standard sqlite3.

    Le fichier est supprimé s'il existe déjà, pour repartir d'un état propre.
    """
    if path.exists():
        path.unlink()

    # `with sqlite3.connect(...)` valide la transaction mais ne ferme pas la
    # connexion : on la ferme donc explicitement dans le bloc finally.
    connection = sqlite3.connect(path)
    try:
        with connection:
            connection.execute(
                "CREATE TABLE clients ("
                "id INTEGER PRIMARY KEY, "
                "nom TEXT NOT NULL, "
                "ville TEXT)"
            )
            connection.executemany(
                "INSERT INTO clients (nom, ville) VALUES (?, ?)",
                [
                    ("Alice Martin", "Paris"),
                    ("Bruno Durand", "Lyon"),
                    ("Chloé Petit", "Marseille"),
                ],
            )
    finally:
        connection.close()


def print_result(result) -> None:
    """Affiche clairement le résultat d'un test de connexion."""
    separator = "=" * 52
    print(separator)
    print("RÉSULTAT DU TEST DE CONNEXION")
    print(separator)
    print(f"Statut     : {'SUCCÈS' if result.success else 'ÉCHEC'}")
    print(f"Message    : {result.message}")
    print(f"Durée      : {result.duration_ms} ms")
    print(f"Connexion  : {result.connection_id}")

    # Ces deux champs ne sont renseignés qu'en cas d'échec.
    if result.error_code:
        print(f"Code erreur: {result.error_code}")
    if result.technical_detail:
        print(f"Détail     : {result.technical_detail}")
    print(separator)


def main() -> int:
    """Exécute le test. Retourne 0 en cas de succès, 1 sinon."""
    # 1. Import du module à tester.
    try:
        from backend.database.connection_manager import ConnectionManager
    except ImportError as exc:
        print(f"[ERREUR] Impossible d'importer ConnectionManager : {exc}", file=sys.stderr)
        print(
            "Vérifiez que le fichier backend/database/connection_manager.py existe, "
            "que SQLAlchemy est installé (pip install \"SQLAlchemy>=2.0\") et, si besoin, "
            "que les dossiers backend/ et backend/database/ contiennent un fichier __init__.py.",
            file=sys.stderr,
        )
        return 1

    # 2. Création de la base de test.
    try:
        create_test_database(DB_PATH)
        print(f"Base de test créée : {DB_PATH}")
    except (sqlite3.Error, OSError) as exc:
        print(f"[ERREUR] Impossible de créer la base de test : {exc}", file=sys.stderr)
        return 1

    # 3. Configuration SQLite, au format envoyé par DataSourcesPage.qml.
    config = {
        "id": "test_sqlite",
        "name": "Base de test SQLite",
        "mode": "native",
        "type": "sqlite",
        "filePath": str(DB_PATH),
    }

    # 4. Instanciation du gestionnaire et test de la connexion.
    try:
        manager = ConnectionManager(connect_timeout=10)
        print(f"Test de la connexion « {config['name']} »...")
        result = manager.test_connection(config)
    except Exception as exc:  # noqa: BLE001
        # test_connection() ne devrait jamais lever d'exception ;
        # ce filet protège le script contre un défaut inattendu.
        print(f"[ERREUR] Exception inattendue pendant le test : {exc}", file=sys.stderr)
        return 1

    # 5. Affichage du résultat.
    print_result(result)
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())

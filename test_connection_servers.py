"""
AI Data Assistant - Test interactif de PostgreSQL et MySQL (test_connection_servers.py)

À placer à la racine du projet, au même niveau que le dossier `backend/`.

Ce script propose un petit menu dans le terminal, demande les paramètres
de connexion, puis appelle ConnectionManager.test_connection().

Lancement, depuis la racine du projet :
    python test_connection_servers.py

Prérequis :
    - un serveur PostgreSQL ou MySQL accessible ;
    - les pilotes Python correspondants :
        pip install psycopg2-binary PyMySQL

Sécurité :
    - le mot de passe est saisi avec getpass (rien ne s'affiche à l'écran) ;
    - il n'est jamais affiché, ni dans le récapitulatif, ni dans le résultat ;
    - il n'est pas enregistré : la configuration est effacée après chaque test.
"""

import sys
from getpass import getpass
from pathlib import Path

# Dossier racine du projet : celui qui contient ce fichier.
# Ajouté au chemin d'import pour que `import backend...` fonctionne
# quel que soit le dossier depuis lequel le script est lancé.
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Paramètres propres à chaque type de base testé.
SERVERS = {
    "1": {"type": "postgresql", "label": "PostgreSQL", "default_port": 5432},
    "2": {"type": "mysql", "label": "MySQL", "default_port": 3306},
}


# ======================================================================
# Saisie utilisateur
# ======================================================================
def ask_text(prompt: str, default: str = "", required: bool = False) -> str:
    """
    Demande un texte. Une saisie vide retourne la valeur par défaut.
    Si `required` est vrai, la question est reposée tant que la réponse est vide.
    """
    suffix = f" [{default}]" if default else ""
    while True:
        value = input(f"{prompt}{suffix} : ").strip()
        if value:
            return value
        if default:
            return default
        if not required:
            return ""
        print("  Ce champ est obligatoire.")


def ask_port(default: int) -> int:
    """Demande un port (1 à 65535). Une saisie vide retourne le port par défaut."""
    while True:
        raw = input(f"Port [{default}] : ").strip()
        if raw == "":
            return default
        try:
            port = int(raw)
        except ValueError:
            print("  Le port doit être un nombre entier.")
            continue
        if 1 <= port <= 65535:
            return port
        print("  Le port doit être compris entre 1 et 65535.")


def ask_config(server: dict) -> dict:
    """Pose les questions et retourne la configuration au format de ConnectionManager."""
    print(f"\n--- Paramètres {server['label']} ---")
    host = ask_text("Hôte", default="localhost")
    port = ask_port(server["default_port"])
    database = ask_text("Nom de la base", required=True)
    username = ask_text("Nom d'utilisateur", required=True)
    # getpass : la saisie est masquée. Un mot de passe vide est autorisé.
    password = getpass("Mot de passe (saisie masquée) : ")

    return {
        "id": f"test_{server['type']}",
        "name": f"Test {server['label']}",
        "mode": "native",
        "type": server["type"],
        "host": host,
        "port": port,
        "database": database,
        "username": username,
        "password": password,
    }


# ======================================================================
# Affichage
# ======================================================================
def print_summary(config: dict) -> None:
    """Affiche les paramètres saisis, sans le mot de passe."""
    print("\nConnexion à tester :")
    print(f"  Type        : {config['type']}")
    print(f"  Hôte        : {config['host']}")
    print(f"  Port        : {config['port']}")
    print(f"  Base        : {config['database']}")
    print(f"  Utilisateur : {config['username']}")
    print("  Mot de passe: ******** (masqué)")


def print_result(result) -> None:
    """Affiche le résultat d'un test : statut, message et durée."""
    separator = "=" * 52
    print(f"\n{separator}")
    print("RÉSULTAT DU TEST DE CONNEXION")
    print(separator)
    print(f"Statut     : {'SUCCÈS' if result.success else 'ÉCHEC'}")
    print(f"Message    : {result.message}")
    print(f"Durée      : {result.duration_ms} ms")

    # Ces champs ne sont renseignés qu'en cas d'échec.
    # Le gestionnaire a déjà masqué le mot de passe dans ces textes.
    if result.error_code:
        print(f"Code erreur: {result.error_code}")
    if result.technical_detail:
        print(f"Détail     : {result.technical_detail}")
    print(separator)


def print_menu() -> None:
    """Affiche le menu principal."""
    print("\n=== AI Data Assistant : test des connexions ===")
    print("  1. Tester PostgreSQL")
    print("  2. Tester MySQL")
    print("  3. Quitter")


# ======================================================================
# Programme principal
# ======================================================================
def run_test(manager, server: dict) -> None:
    """Demande la configuration, lance le test et affiche le résultat."""
    config = ask_config(server)
    try:
        print_summary(config)
        print("\nTest en cours...")
        result = manager.test_connection(config)
        print_result(result)
    finally:
        # Le mot de passe ne reste pas en mémoire plus longtemps que nécessaire.
        config["password"] = ""
        del config


def main() -> int:
    """Boucle du menu. Retourne le code de sortie du programme."""
    try:
        from backend.database.connection_manager import ConnectionManager
    except ImportError as exc:
        print(f"[ERREUR] Impossible d'importer ConnectionManager : {exc}", file=sys.stderr)
        print(
            "Vérifiez que backend/database/connection_manager.py existe, "
            "que SQLAlchemy est installé (pip install \"SQLAlchemy>=2.0\") et, si besoin, "
            "que les dossiers backend/ et backend/database/ contiennent un fichier __init__.py.",
            file=sys.stderr,
        )
        return 1

    try:
        manager = ConnectionManager(connect_timeout=10)
    except Exception as exc:  # noqa: BLE001
        print(f"[ERREUR] Impossible d'initialiser ConnectionManager : {exc}", file=sys.stderr)
        return 1

    while True:
        try:
            print_menu()
            choice = input("Votre choix (1-3) : ").strip()

            if choice == "3":
                print("Au revoir.")
                return 0
            if choice not in SERVERS:
                print("Choix invalide : saisissez 1, 2 ou 3.")
                continue

            run_test(manager, SERVERS[choice])

        except KeyboardInterrupt:
            # Ctrl+C : on quitte proprement, sans afficher de trace d'erreur.
            print("\nInterruption par l'utilisateur. Au revoir.")
            return 130
        except EOFError:
            # Fin de l'entrée (Ctrl+D ou Ctrl+Z) : on quitte aussi.
            print("\nFin de la saisie. Au revoir.")
            return 0
        except Exception as exc:  # noqa: BLE001
            # Filet de sécurité : une erreur inattendue ne ferme pas le menu.
            print(f"\n[ERREUR] Exception inattendue : {type(exc).__name__}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())

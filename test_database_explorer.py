
from pprint import pprint

from backend.database.connection_manager import ConnectionManager


manager = ConnectionManager()

config = {
    "id": "test-mysql",
    "mode": "native",
    "type": "mysql",
    "host": "localhost",
    "port": 3306,
    "database": "gestion_institution",
    "username": "root",
    "password": "",
}

try:
    result = manager.explore_database(config)

    print("\n========== EXPLORATION RÉUSSIE ==========")
    print("Nombre de tables :", result["tableCount"])
    print("Nombre de vues :", result["viewCount"])

    print("\n========== RÉSUMÉ DE L'EXPLORATION ==========")

    for schema in result["schemas"]:
        print(f"\nSchéma : {schema['name']}")

        print("Tables :")
        for table in schema["tables"]:
            print(f"  - {table['name']} ({len(table['columns'])} colonnes)")

        print("Vues :")
        for view in schema["views"]:
            print(f"  - {view['name']} ({len(view['columns'])} colonnes)")

except Exception as exc:
    print("\n========== ERREUR ==========")
    print(type(exc).__name__, str(exc))

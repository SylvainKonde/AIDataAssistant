
from pprint import pprint

from backend.storage.data_dictionary_repository import (
    DataDictionaryRepository,
)

# Initialisation du dépôt
repository = DataDictionaryRepository()
repository.initialize()

# Exemple de structure issue d'une exploration
exploration = {
    "connectionId": "test-mysql",

    "schemas": [
        {
            "name": "gestion_institution",

            "tables": [
                {
                    "name": "etudiants",
                    "columns": [
                        {
                            "name": "id",
                            "type": "INTEGER",
                            "nullable": False,
                            "default": None,
                            "primaryKey": True,
                        },
                        {
                            "name": "nom",
                            "type": "VARCHAR(100)",
                            "nullable": False,
                            "default": None,
                            "primaryKey": False,
                        },
                        {
                            "name": "classe_id",
                            "type": "INTEGER",
                            "nullable": True,
                            "default": None,
                            "primaryKey": False,
                        },
                    ],
                    "foreignKeys": [
                        {
                            "name": "fk_etudiants_classes",
                            "constrained_columns": ["classe_id"],
                            "referred_schema": "gestion_institution",
                            "referred_table": "classes",
                            "referred_columns": ["id"],
                        }
                    ],
                },
                {
                    "name": "classes",
                    "columns": [
                        {
                            "name": "id",
                            "type": "INTEGER",
                            "nullable": False,
                            "default": None,
                            "primaryKey": True,
                        },
                        {
                            "name": "libelle",
                            "type": "VARCHAR(100)",
                            "nullable": False,
                            "default": None,
                            "primaryKey": False,
                        },
                    ],
                    "foreignKeys": [],
                },
            ],

            "views": [
                {
                    "name": "vue_etudiants",
                    "columns": [
                        {
                            "name": "id",
                            "type": "INTEGER",
                            "nullable": False,
                            "default": None,
                            "primaryKey": False,
                        },
                        {
                            "name": "nom",
                            "type": "VARCHAR(100)",
                            "nullable": False,
                            "default": None,
                            "primaryKey": False,
                        },
                    ],
                }
            ],
        }
    ],
}

try:
    result = repository.save_exploration(exploration)

    print("\n========== ENREGISTREMENT RÉUSSI ==========")
    pprint(result, sort_dicts=False)

except Exception as exc:
    print("\n========== ERREUR ==========")
    print(type(exc).__name__, str(exc))

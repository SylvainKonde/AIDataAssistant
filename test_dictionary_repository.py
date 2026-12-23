
from backend.storage.data_dictionary_repository import (
    DataDictionaryRepository,
)

try:
    repository = DataDictionaryRepository()

    repository.initialize()

    print("\n========== TEST RÉUSSI ==========")
    print("Le dépôt du dictionnaire est initialisé.")
    print("Base interne :", repository.db_path)

except Exception as exc:
    print("\n========== ERREUR ==========")
    print(type(exc).__name__, str(exc))

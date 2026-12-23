
from pprint import pprint

from backend.storage.data_dictionary_repository import (
    DataDictionaryRepository,
)

try:
    repository = DataDictionaryRepository()

    result = repository.get_exploration("test-mysql")

    print("\n========== LECTURE RÉUSSIE ==========")

    print("Nombre de tables :", result["tableCount"])
    print("Nombre de vues :", result["viewCount"])

    pprint(result, sort_dicts=False)

except Exception as exc:
    print("\n========== ERREUR ==========")
    print(type(exc).__name__, str(exc))

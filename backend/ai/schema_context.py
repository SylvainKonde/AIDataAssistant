"""
Contexte de base de données transmis à l'IA : métadonnées uniquement.

Jamais de données, de valeurs par défaut, d'hôte, d'utilisateur ni de mot de
passe. Quand le schéma est trop grand, les objets les plus proches de la
question (et leurs voisins par clé étrangère) sont détaillés.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

MAX_CONTEXT_CHARS = 30_000
_MAX_DESCRIPTION = 300


def _words(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", plain.replace("_", " ")) if len(w) > 2}


def _describe(obj: dict[str, Any], schema: str, kind: str) -> dict[str, Any]:
    columns = []
    for column in obj.get("columns", []):
        item = {"name": column["name"], "type": str(column.get("type", ""))}
        if column.get("primaryKey"):
            item["primaryKey"] = True
        if column.get("description"):
            item["description"] = str(column["description"])[:_MAX_DESCRIPTION]
        columns.append(item)

    info: dict[str, Any] = {"schema": schema, "name": obj["name"], "kind": kind,
                            "columns": columns}
    if obj.get("description"):
        info["description"] = str(obj["description"])[:_MAX_DESCRIPTION]

    keys = []
    for fk in obj.get("foreignKeys", []):
        # Deux formats : dictionnaire enregistré, ou exploration directe.
        source = fk.get("constrained_columns") or [fk.get("column")]
        target = fk.get("referred_columns") or [fk.get("referred_column")]
        keys.append({"columns": source, "table": fk.get("referred_table"),
                     "referencedColumns": target})
    if keys:
        info["foreignKeys"] = keys
    return info


def build_schema_context(exploration: dict[str, Any], question: str,
                         max_chars: int = MAX_CONTEXT_CHARS) -> str:
    """Retourne un JSON compact, ou "" si aucun objet n'est connu."""
    objects = [
        _describe(obj, schema["name"], kind)
        for schema in exploration.get("schemas", [])
        for collection, kind in (("tables", "table"), ("views", "view"))
        for obj in schema.get(collection, [])
    ]
    if not objects:
        return ""

    wanted = _words(question)

    def score(obj: dict[str, Any]) -> int:
        name = _words(obj["name"] + " " + obj.get("description", ""))
        columns = _words(" ".join(c["name"] + " " + c.get("description", "")
                                  for c in obj["columns"]))
        return 3 * len(wanted & name) + len(wanted & columns)

    ranked = sorted(objects, key=score, reverse=True)
    neighbours = {fk["table"] for o in ranked[:5] for fk in o.get("foreignKeys", [])}
    ranked.sort(key=lambda o: (o not in ranked[:5], o["name"] not in neighbours))

    selected, size = [], 0
    for obj in ranked:
        length = len(json.dumps(obj, ensure_ascii=False))
        if size + length <= max_chars:
            selected.append(obj)
            size += length
    omitted = [o["name"] for o in objects if o not in selected]
    return json.dumps({"objects": selected, "objectsNotDetailed": omitted[:200]},
                      ensure_ascii=False, separators=(",", ":"))

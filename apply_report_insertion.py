"""
Intègre « Ajouter au rapport » aux fichiers existants.

À lancer depuis la racine du projet, après extraction de l'archive. Tous les
repères sont vérifiés avant la première écriture ; chaque fichier modifié est
sauvegardé en « .bak ». Relancer le script ne change rien.
"""

import sys
from pathlib import Path

from report_insertion_patches import PATCHES

ROOT = Path(__file__).resolve().parent
NEW = ["backend/reports/report_insertion.py", "frontend/components/ReportInsertDialog.qml",
       "tests/test_report_insertion.py"]


def main():
    missing = [f for f in [*PATCHES, *NEW] if not (ROOT / f).is_file()]
    if missing:
        sys.exit("ARRÊT : fichiers absents : " + ", ".join(missing))
    changes, problems = {}, []
    for name, (marker, edits) in PATCHES.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        if marker in text:
            continue
        for old, new in edits:
            if text.count(old) != 1:
                problems.append(f"{name} : repère introuvable ou ambigu :\n{old}")
                break
            text = text.replace(old, new)
        changes[name] = text
    if problems:
        sys.exit("ARRÊT, rien n'a été modifié.\n\n" + "\n".join(problems))

    project = ROOT / "pyproject.toml"
    if project.is_file():
        text = project.read_text(encoding="utf-8")
        extra = [f for f in NEW if f'"{f}"' not in text]
        if extra and "files = [" in text:
            changes["pyproject.toml"] = text.replace(
                "files = [", "files = [" + "".join(f'"{f}", ' for f in extra), 1)

    for name, text in changes.items():
        path = ROOT / name
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
        path.write_text(text, encoding="utf-8")
        print("modifié :", name)


if __name__ == "__main__":
    main()

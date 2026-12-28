"""
Raccorde l'éditeur de rapports à main.py, main.qml et pyproject.toml.
À lancer depuis la racine du projet. Tout est vérifié avant écriture ;
chaque fichier modifié est sauvegardé en « .bak ».
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [*(f"backend/reports/{n}.py" for n in
           ("__init__", "report_repository", "document_controller", "report_bridge")),
         "frontend/pages/ReportsPage.qml", "frontend/components/ReportList.qml",
         "frontend/components/ReportToolbar.qml",
         "tests/test_report_repository.py", "tests/test_report_editor.py"]

PATCHES = {
    "main.py": ("ReportBridge", [
        ("    assistant = AssistantBridge(bridge)\n",
         "    assistant = AssistantBridge(bridge)\n"
         "    reports = ReportBridge()\n"
         "    app.aboutToQuit.connect(reports.shutdown)\n"),
        ('    engine.rootContext().setContextProperty("assistantBridge", assistant)\n',
         '    engine.rootContext().setContextProperty("assistantBridge", assistant)\n'
         '    engine.rootContext().setContextProperty("reportBridge", reports)\n'),
        ("from backend.database.database_bridge import DatabaseBridge\n",
         "from backend.database.database_bridge import DatabaseBridge\n"
         "from backend.reports.report_bridge import ReportBridge\n"),
    ]),
    "frontend/main.qml": ("reportsPage", [
        ('        case "assistant":   return assistantPage\n',
         '        case "assistant":   return assistantPage\n'
         '        case "reports":     return reportsPage\n'),
        ("    // ==================================================================\n"
         "    // PAGE PROVISOIRE",
         "    // ==================================================================\n"
         "    // PAGE : RAPPORTS\n"
         "    // ==================================================================\n"
         "    Component {\n"
         "        id: reportsPage\n\n"
         "        ReportsPage { bridge: reportBridge }\n"
         "    }\n\n"
         "    // ==================================================================\n"
         "    // PAGE PROVISOIRE"),
    ]),
}


def main():
    missing = [f for f in [*PATCHES, *FILES] if not (ROOT / f).is_file()]
    if missing:
        sys.exit("ARRÊT : fichiers absents : " + ", ".join(missing))
    changes = {}
    for name, (marker, edits) in PATCHES.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        if marker in text:
            continue
        for old, new in edits:
            if text.count(old) != 1:
                sys.exit(f"ARRÊT : repère introuvable dans {name}, rien n'a été modifié :\n{old}")
            text = text.replace(old, new)
        changes[name] = text

    project = ROOT / "pyproject.toml"
    if project.is_file():
        text = project.read_text(encoding="utf-8")
        extra = [f for f in FILES if f'"{f}"' not in text]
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

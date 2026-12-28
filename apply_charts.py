"""
Ajoute la bascule Tableau / Graphique à AssistantPage.qml, sans toucher au reste.

À lancer depuis la racine du projet. Tous les repères sont vérifiés avant
écriture ; une copie « .bak » est conservée.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGE = "frontend/pages/AssistantPage.qml"
FILES = ["frontend/components/ChartData.js", "frontend/components/ResultChart.qml",
         "tests/test_chart_data.py", "tests/test_result_chart.py"]

EDITS = [
    # Choix de la vue
    ("    property bool showResults: false\n",
     "    property bool showResults: false\n"
     "    property bool showChart: false\n"),
    # Bascule et graphique, au-dessus de la zone du tableau
    ("""                            Item {
                                id: resultArea
""",
     """                            RowLayout {
                                spacing: 6

                                AppButton {
                                    compact: true
                                    variant: root.showChart ? "ghost" : "primary"
                                    label: qsTr("Tableau")
                                    onClicked: root.showChart = false
                                }
                                AppButton {
                                    compact: true
                                    variant: root.showChart ? "primary" : "ghost"
                                    label: qsTr("Graphique")
                                    onClicked: root.showChart = true
                                }
                            }

                            Item {
                                id: resultArea
"""),
    ("                                    visible: !root.processing && root.tableColumns.length > 0\n",
     "                                    visible: !root.showChart && !root.processing\n"
     "                                             && root.tableColumns.length > 0\n"),
    ("""                                StateView {
                                    anchors.fill: parent
                                    visible: root.processing || root.tableColumns.length === 0
""",
     """                                ResultChart {
                                    anchors.fill: parent
                                    visible: root.showChart && !root.processing
                                             && root.tableColumns.length > 0
                                    queryResult: root.queryResult
                                }

                                StateView {
                                    anchors.fill: parent
                                    visible: root.processing || root.tableColumns.length === 0
"""),
]


def write(path, text):
    path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    path.write_text(text, encoding="utf-8")
    print("modifié :", path.relative_to(ROOT).as_posix())


def main():
    missing = [f for f in [PAGE, *FILES] if not (ROOT / f).is_file()]
    if missing:
        sys.exit("ARRÊT : fichiers absents : " + ", ".join(missing))
    page = ROOT / PAGE
    text = page.read_text(encoding="utf-8")
    if "ResultChart {" not in text:
        for old, new in EDITS:
            if text.count(old) != 1:
                sys.exit("ARRÊT : repère introuvable dans AssistantPage.qml, "
                         "rien n'a été modifié :\n" + old)
            text = text.replace(old, new)
        write(page, text)

    project = ROOT / "pyproject.toml"
    if project.is_file():
        text = project.read_text(encoding="utf-8")
        extra = [f for f in FILES if f'"{f}"' not in text]
        if extra and "files = [" in text:
            write(project, text.replace(
                "files = [", "files = [" + "".join(f'"{f}", ' for f in extra), 1))


if __name__ == "__main__":
    main()

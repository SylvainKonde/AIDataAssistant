"""Déclare les fichiers de l'étape 2 dans pyproject.toml (copie « .bak »)."""

from pathlib import Path

FILES = ["backend/reports/page_layout.py", "backend/reports/page_renderer.py",
         "backend/reports/image_loader.py", "frontend/components/ReportPageSettings.qml",
         "frontend/components/ReportPreview.qml", "tests/test_report_layout.py"]

project = Path(__file__).resolve().parent / "pyproject.toml"
text = project.read_text(encoding="utf-8")
extra = [f for f in FILES if f'"{f}"' not in text]
if extra and "files = [" in text:
    project.with_name("pyproject.toml.bak").write_bytes(project.read_bytes())
    project.write_text(text.replace(
        "files = [", "files = [" + "".join(f'"{f}", ' for f in extra), 1), encoding="utf-8")
    print("pyproject.toml mis à jour")

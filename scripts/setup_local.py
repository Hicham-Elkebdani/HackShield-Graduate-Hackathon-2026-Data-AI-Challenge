"""Create the project's virtual environment and verify a local installation."""

import argparse
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    parser = argparse.ArgumentParser(description="Installer et tester VeriClaim dans .venv.")
    parser.add_argument("--vision", action="store_true", help="Installer également Ultralytics pour YOLO.")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.exit(1, "VeriClaim nécessite Python 3.11 ou supérieur.\n")

    if not PYTHON.is_file():
        print(f"Création de {VENV}", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)

    requirements = "requirements-vision.txt" if args.vision else "requirements.txt"
    commands = [
        ["-m", "pip", "install", "-r", requirements],
        ["scripts/install_ocr.py"],
        ["-m", "pip", "check"],
        ["-m", "pytest", "-q", "tests"],
        ["-m", "vericlaim.cli", "evaluate", "--output", "tmp/evaluation-locale"],
    ]
    for command in commands:
        print(f"> {PYTHON} {' '.join(command)}", flush=True)
        subprocess.run([str(PYTHON), *command], cwd=ROOT, check=True)
    print("Vérifications terminées. Résultats : tmp/evaluation-locale/evaluation.json")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)

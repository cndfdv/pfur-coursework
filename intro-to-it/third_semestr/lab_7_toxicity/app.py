"""Запуск из корня: streamlit run lab_7_toxicity/app.py."""

import os
import runpy
import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    project = root / "project 1"
    os.environ["RAG_LAB_STAGE"] = "7"
    sys.path[:0] = [str(project), str(root)]
    runpy.run_path(str(project / "app.py"), run_name="__main__")


if __name__ == "__main__":
    main()

"""Compatibility launcher for the original script interface."""
from pathlib import Path
import sys

from budget_documents.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["--root", str(Path(__file__).resolve().parents[1]), "download", *sys.argv[1:]]))

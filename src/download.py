"""Compatibility launcher for the original script interface."""

import sys
from pathlib import Path

from budget_documents.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["--root", str(Path(__file__).resolve().parents[1]), "download", *sys.argv[1:]]))

#!/opt/homebrew/bin/python3
# Copyright (c) 2026 frank30941
"""Refresh only the isolated GitNexus main checkout (scheduled)."""

import runpy
from pathlib import Path

Updater = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "lib/gitnexus/updater.py"),
)["Updater"]
updater = Updater(scheduled=True)

if __name__ == "__main__":
    raise SystemExit(updater.main())

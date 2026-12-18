#!/opt/homebrew/bin/python3
# Copyright (c) 2026 frank30941
"""Refresh only the isolated GitNexus main checkout (scheduled)."""

import runpy
from pathlib import Path

Updater = runpy.run_path(
    str(Path(__file__).resolve().with_name("gitnexus_updater.py")),
)["Updater"]
updater = Updater(scheduled=True)
WORK = updater.work
STATE = updater.state
EXPECTED_HOST = updater.expected_host
main = updater.main

if __name__ == "__main__":
    raise SystemExit(main())

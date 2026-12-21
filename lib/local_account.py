# Copyright (c) 2026 frank30941
"""Validate the account shared by bootstrap and Darwin builds."""

import os
import pwd
from pathlib import Path


def local_account() -> dict:
    """Resolve the current non-root account from the system database."""
    uid = os.getuid()
    msg = "Run as the target non-root account with its own HOME"
    try:
        user = pwd.getpwuid(uid)
        account = Path(user.pw_dir)
        home = Path(os.environ["HOME"])
        valid = (
            account.is_absolute()
            and home.is_absolute()
            and home.is_dir()
            and home.samefile(account)
        )
    except (KeyError, OSError, ValueError) as exc:
        raise RuntimeError(msg) from exc
    if not uid or not user.pw_name or not valid:
        raise RuntimeError(msg)
    return {"username": user.pw_name, "homeDirectory": user.pw_dir}

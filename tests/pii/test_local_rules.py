# Copyright (c) 2026 frank30941
"""Exercise local-only PII management with synthetic inputs and isolated homes."""

import io
import runpy
import stat
import sys
from pathlib import Path
from unittest.mock import patch

from hamcrest import assert_that, equal_to, is_in, not_

ROOT = Path(__file__).resolve().parents[2]
MAIN = runpy.run_path(str(ROOT / "bin/dotfiles-pii"))["main"]
DATA = b'{"version":1,"identifiers":{"names":["synthetic-hidden-marker"]}}'
LOCAL = ".config/dotfiles/pii-rules.json"
FLAG = ".dotfiles-pii-required"


def command(home: Path, *args: str, data: bytes = b"", status: int = 0) -> str:
    """Capture both streams and ensure diagnostics do not disclose input."""
    output = io.StringIO()
    with (
        patch.object(Path, "home", return_value=home),
        patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data))),
        patch.object(sys, "stdout", output),
        patch.object(sys, "stderr", output),
    ):
        code = MAIN(["rules", *args])
    text = output.getvalue()
    assert_that(code, equal_to(status), text)
    for secret in ("synthetic-hidden-marker", str(home), "Traceback"):
        assert_that(secret, not_(is_in(text)))
    return text.strip()


def test_lifecycle(tmp_path: Path) -> None:
    """Preserve bytes, prevent overwrites and keep the hook choice independent."""
    target = tmp_path / LOCAL
    command(tmp_path, "check", status=2)
    assert_that(command(tmp_path, "status"), equal_to("hooks=optional"))
    command(tmp_path, "require")
    assert_that(command(tmp_path, "status"), equal_to("hooks=required"))
    command(tmp_path, "init", data=DATA)
    assert_that(command(tmp_path, "check"), equal_to("OK hooks=required"))
    assert_that(stat.S_IMODE(target.stat().st_mode), equal_to(0o600))
    assert_that(stat.S_IMODE(target.parent.stat().st_mode), equal_to(0o700))
    key = command(tmp_path, "backup").removeprefix("backup=")
    assert_that(command(tmp_path, "check", key), equal_to("OK backup"))
    copy = tmp_path / ".dotfiles-pii-backups" / key / target.name
    assert_that(copy.read_bytes(), equal_to(DATA))
    assert_that(stat.S_IMODE(copy.stat().st_mode), equal_to(0o600))
    command(tmp_path, "init", data=DATA + b" ", status=2)
    command(tmp_path, "restore", key, status=2)
    assert_that(target.read_bytes(), equal_to(DATA))
    target.unlink()
    copy.chmod(0o644)
    command(tmp_path, "restore", key, status=2)
    copy.chmod(0o600)
    copy.write_bytes(DATA[:-1])
    command(tmp_path, "check", key, status=2)
    command(tmp_path, "restore", key, status=2)
    copy.write_bytes(DATA)
    command(tmp_path, "restore", key)
    assert_that(target.read_bytes(), equal_to(DATA))
    command(tmp_path, "optional")
    assert_that(command(tmp_path, "check"), equal_to("OK hooks=optional"))


def test_invalid_inputs(tmp_path: Path) -> None:
    """Reject malformed, oversized and redirected data without publishing it."""
    for data in (b"", DATA[:-1], DATA + b" " * 65536, b"\xff"):
        command(tmp_path, "init", data=data, status=2)
    command(tmp_path, "restore", "../synthetic-hidden-marker", status=2)
    (tmp_path / ".config").symlink_to(tmp_path)
    command(tmp_path, "init", data=DATA, status=2)
    assert_that((tmp_path / "dotfiles").exists(), equal_to(obj=False))


def test_required_hook_arguments(tmp_path: Path) -> None:
    """All three hook entry points stop before scanning without private rules."""
    command(tmp_path, "require")
    for mode in ("staged", "message", "push"):
        args = [mode, "--private-if-present"]
        if mode == "message":
            args.append("message")
        with patch.object(Path, "home", return_value=tmp_path):
            assert_that(MAIN(args), equal_to(2))
    (tmp_path / FLAG).rmdir()
    (tmp_path / FLAG).symlink_to(tmp_path / "missing")
    command(tmp_path, "optional", status=2)

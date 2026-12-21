# Copyright (c) 2026 frank30941
"""Exercise shell initialization in a disposable home without optional modules."""

import os
import pwd
import runpy
import shlex
import shutil
import stat
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from hamcrest import assert_that, equal_to

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy only the shell startup chain and CLI dependencies."""
    monkeypatch.delenv("ZDOTDIR", raising=False)
    root = tmp_path / ".dotfiles"
    for name in (
        "bin/dotfiles",
        "lib/bootstrap.py",
        "lib/local_account.py",
        "lib/checked_process.py",
        "lib/shell_loaders.py",
        "shell/zshenv",
        "shell/zprofile",
        "shell/context.zsh",
        "shell/startup-path.zsh",
        "shell/managed-path.zsh",
        "shell/mise-path.zsh",
    ):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    return tmp_path


def run(
    home: Path,
    *args: str,
    uid: int = 501,
    account: Path | None = None,
    env_home: Path | None = None,
) -> int | str:
    """Use the real dispatcher with a synthetic account."""
    cli = home / ".dotfiles/bin/dotfiles"
    main = runpy.run_path(str(cli))["main"]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "argv", [str(cli), *args])
        patch.setenv("HOME", str(env_home or home))
        patch.setattr(os, "getuid", lambda: uid)
        user = SimpleNamespace(pw_name="fixture", pw_dir=str(account or home))
        patch.setattr(pwd, "getpwuid", lambda _: user)
        with pytest.raises(SystemExit) as result:
            main()
    return result.value.code


def test_lifecycle(home: Path) -> None:
    """Check and plan never write, apply creates once, verify detects drift."""
    entry = home / ".zshenv"
    assert_that(run(home, "bootstrap", "--check"), equal_to(0))
    assert_that(run(home, "bootstrap", "--plan"), equal_to(0))
    assert_that(run(home, "verify"), equal_to(1))
    assert_that(not entry.exists())
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
    for name in (".zshenv", ".zprofile"):
        assert_that(stat.S_IMODE((home / name).lstat().st_mode), equal_to(0o600))
    before = entry.stat()
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
    assert_that(entry.stat().st_mtime_ns, equal_to(before.st_mtime_ns))
    assert_that(run(home, "verify"), equal_to(0))
    entry.write_text("custom\n")
    assert_that(run(home, "verify"), equal_to(1))


@pytest.mark.parametrize("case", ["link", "custom", "source", "zdotdir", "directory"])
def test_conflict(home: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """A conflict on the second target must block both writes."""
    entry = home / ".zprofile"
    if case == "link":
        entry.symlink_to(home / "absent")
    elif case == "custom":
        entry.write_text("custom\n")
    elif case == "source":
        (home / ".dotfiles/shell/managed-path.zsh").unlink()
    elif case == "directory":
        entry.mkdir()
    else:
        monkeypatch.setenv("ZDOTDIR", str(home / "other"))
    assert_that(run(home, "bootstrap", "--apply"), equal_to(1))
    assert_that(not (home / ".zshenv").exists())
    if case == "custom":
        assert_that(entry.read_text(), equal_to("custom\n"))


def test_resume(
    home: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Plan only the missing loader and preserve the existing one."""
    entry = home / ".zshenv"
    entry.write_text('source "$HOME/.dotfiles/shell/zshenv"\n')
    before = entry.stat()
    assert_that(run(home, "bootstrap", "--plan"), equal_to(0))
    assert_that(capsys.readouterr().out, equal_to("PASS .zshenv\nCREATE .zprofile\n"))
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
    assert_that(entry.stat().st_mtime_ns, equal_to(before.st_mtime_ns))
    assert_that(
        (home / ".zprofile").read_text(),
        equal_to('source "$HOME/.dotfiles/shell/zprofile"\n'),
    )


def test_account_checks(home: Path) -> None:
    """Use the CLI's real UID and HOME validation with a synthetic user record."""
    for uid, account in ((0, home), (501, home / "other")):
        status = run(home, "bootstrap", "--apply", uid=uid, account=account)
        assert_that(status != 0)
        assert_that(list(home.iterdir()), equal_to([home / ".dotfiles"]))


@pytest.mark.parametrize("value", ["", ".", "relative"])
def test_invalid_zdotdir(
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    """Even a relative path resolving to HOME is not a stable startup directory."""
    monkeypatch.chdir(home)
    monkeypatch.setenv("ZDOTDIR", value)
    assert_that(run(home, "bootstrap", "--apply"), equal_to(1))
    assert_that(list(home.iterdir()), equal_to([home / ".dotfiles"]))


def test_blocked_plan(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Do not advertise creation when another entry conflicts."""
    (home / ".zprofile").write_text("custom\n")
    assert_that(run(home, "bootstrap", "--plan"), equal_to(1))
    assert_that(
        capsys.readouterr().out,
        equal_to("BLOCKED .zshenv\nCONFLICT .zprofile\n"),
    )


@pytest.mark.parametrize("module", ["managed-path.zsh", "mise-path.zsh"])
def test_invalid_syntax(home: Path, module: str) -> None:
    """A syntax error in a transitive source blocks installation and validation."""
    source = home / ".dotfiles/shell" / module
    source.write_text("if [[ true ]]; then\n")
    for flag in ("--check", "--plan", "--apply"):
        assert_that(run(home, "bootstrap", flag), equal_to(1))
    assert_that(list(home.iterdir()), equal_to([home / ".dotfiles"]))
    for name in ("zshenv", "zprofile"):
        (home / f".{name}").write_text(f'source "$HOME/.dotfiles/shell/{name}"\n')
    assert_that(run(home, "verify"), equal_to(1))


def test_unwritable_home(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Require write permission only when installation needs a new file."""
    access = os.access

    def restricted(path: Path, mode: int) -> bool:
        return False if path == home and mode & os.W_OK else access(path, mode)

    with monkeypatch.context() as patch:
        patch.setattr(os, "access", restricted)
        for flag in ("--check", "--plan", "--apply"):
            assert_that(run(home, "bootstrap", flag), equal_to(1))
        assert_that(list(home.iterdir()), equal_to([home / ".dotfiles"]))
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
    monkeypatch.setattr(os, "access", restricted)
    assert_that(run(home, "verify"), equal_to(0))
    assert_that(run(home, "bootstrap", "--check"), equal_to(0))


def test_failed_flush(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed flush leaves neither partial loaders nor staging files."""
    with monkeypatch.context() as patch:
        flush = Mock(side_effect=OSError)
        patch.setattr(os, "fsync", flush)
        assert_that(run(home, "bootstrap", "--apply"), equal_to(1))
        flush.assert_called_once()
    assert_that(list(home.iterdir()), equal_to([home / ".dotfiles"]))
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))


def test_publish_race(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Preserve a competing writer's file and discard the staged loader."""
    link = os.link

    def compete(source: Path, entry: Path) -> None:
        Path(entry).write_text("custom\n")
        link(source, entry)

    monkeypatch.setattr(os, "link", compete)
    assert_that(run(home, "bootstrap", "--apply"), equal_to(1))
    assert_that((home / ".zshenv").read_text(), equal_to("custom\n"))
    assert_that(set(home.iterdir()), equal_to({home / ".dotfiles", home / ".zshenv"}))


def test_syntax_only(home: Path) -> None:
    """Valid shell commands must never execute during initialization."""
    source = home / ".dotfiles/shell/context.zsh"
    marker = home / "executed"
    source.write_text(f"print ran > {shlex.quote(str(marker))}\n")
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
    assert_that(run(home, "verify"), equal_to(0))
    assert_that(not marker.exists())


def test_resume_after_second_failure(
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A later failure preserves the first complete loader for a safe retry."""
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", Mock(side_effect=[None, OSError()]))
        assert_that(run(home, "bootstrap", "--apply"), equal_to(1))
    entry = home / ".zshenv"
    assert_that(set(home.iterdir()), equal_to({home / ".dotfiles", entry}))
    assert_that(entry.read_text(), equal_to('source "$HOME/.dotfiles/shell/zshenv"\n'))
    before = entry.stat()
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
    assert_that(entry.stat().st_ino, equal_to(before.st_ino))
    assert_that(run(home, "verify"), equal_to(0))


def test_zdotdir_resolution(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject an inaccessible path even if lexical normalization yields HOME."""
    monkeypatch.setenv("ZDOTDIR", str(home / "missing" / ".."))
    assert_that(run(home, "bootstrap", "--apply"), equal_to(1))
    assert_that(list(home.iterdir()), equal_to([home / ".dotfiles"]))
    monkeypatch.setenv("ZDOTDIR", str(home))
    assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
    assert_that(run(home, "verify"), equal_to(0))


@pytest.mark.parametrize("variable", ["HOME", "ZDOTDIR"])
@pytest.mark.parametrize("case", ["relative", "missing", "regular"])
def test_invalid_location(
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
    case: str,
) -> None:
    """Reject invalid locations before creating loaders or reporting success."""
    monkeypatch.chdir(home)
    (home / "regular").touch()
    value = Path() if case == "relative" else home / case / ".."
    if variable == "ZDOTDIR":
        monkeypatch.setenv(variable, str(value))
    env_home = value if variable == "HOME" else home
    for args in (("bootstrap", "--check"), ("bootstrap", "--apply")):
        assert_that(run(home, *args, env_home=env_home) != 0)
    for name in ("zshenv", "zprofile"):
        entry = home / f".{name}"
        assert_that(not entry.exists())
        entry.write_text(f'source "$HOME/.dotfiles/shell/{name}"\n')
    assert_that(run(home, "verify", env_home=env_home) != 0)


def test_restrictive_umask(home: Path) -> None:
    """New loaders must remain private and readable even with all bits masked."""
    previous = os.umask(0o777)
    try:
        assert_that(run(home, "bootstrap", "--apply"), equal_to(0))
        assert_that(run(home, "verify"), equal_to(0))
    finally:
        os.umask(previous)
    for name in (".zshenv", ".zprofile"):
        assert_that(stat.S_IMODE((home / name).lstat().st_mode), equal_to(0o600))


def test_failed_permissions(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not publish anything when setting the staged file mode fails."""
    failure = Mock(side_effect=OSError)
    monkeypatch.setattr(os, "fchmod", failure)
    assert_that(run(home, "bootstrap", "--apply"), equal_to(1))
    failure.assert_called_once()
    assert_that(list(home.iterdir()), equal_to([home / ".dotfiles"]))

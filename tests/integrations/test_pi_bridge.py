# Copyright (c) 2026 frank30941
"""Offline plugin checks with a synthetic workspace and no agent processes."""

import asyncio
import json
import runpy
from pathlib import Path
from unittest.mock import AsyncMock, call, patch

import pytest
from hamcrest import assert_that, equal_to

SOURCE = Path(__file__).resolve().parents[2] / "integrations/pi-gpui-bridge"
deploy = runpy.run_path(str(SOURCE / "deploy.py"))["deploy"]
dispatch = runpy.run_path(str(SOURCE / "bridge.py"))["dispatch"]
SETTINGS = {
    "workspace": "/example/project",
    "command": "example-check",
    "provider": "example",
    "model": "small",
    "prompts": ["question"],
}
SESSION = {"workspace": SETTINGS["workspace"], "id": "7", "status": "ready"}


@pytest.fixture
def profile(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create a private example outside a simulated plugin directory."""
    home = tmp_path.resolve()
    base = home / ".config/dotfiles-local-tools/pi-gpui-bridge"
    files = base / "files"
    files.mkdir(parents=True)
    for path in (base.parent, base, files):
        path.chmod(0o700)
    plugin = {
        "id": "example",
        "protocol": 1,
        "activation": "startup",
        "permissions": ["sessions"],
        "run": ["/example/python", "-I", "-B", "bridge.py"],
    }
    for path, content in [
        (base / "extras.json", "[]"),
        (files / "plugin.json", json.dumps(plugin)),
        (files / "settings.json", json.dumps(SETTINGS)),
        (files / "tasks.py", ""),
    ]:
        path.write_text(content)
        path.chmod(0o600)
    return home, base, home / "Library/Application Support/pi-gpui/plugins/example"


def test_preview_apply_restore(profile: tuple[Path, Path, Path]) -> None:
    """Preview has no side effects, activation preserves unrelated files."""
    home, base, target = profile
    target.mkdir(mode=0o700, parents=True)
    old = target / "bridge.py"
    old.write_text("original")
    old.chmod(0o600)
    (target / "other").touch()
    token = deploy(home)
    assert_that(old.read_text(), equal_to("original"))
    assert_that(list(base.glob("snapshot-*")), equal_to([]))
    deploy(home, token)
    assert_that(old.read_bytes(), equal_to((SOURCE / "bridge.py").read_bytes()))
    assert_that(deploy(home), equal_to(""))
    backup = next(base.glob("snapshot-*")).name
    deploy(home, deploy(home, rollback=backup), backup)
    assert_that(old.read_text(), equal_to("original"))
    assert_that(
        sorted(p.name for p in target.iterdir()),
        equal_to(["bridge.py", "other"]),
    )


def test_drift(profile: tuple[Path, Path, Path]) -> None:
    """Do not apply a stale plan or follow a substituted link."""
    home, base, target = profile
    token = deploy(home)
    (base / "files/tasks.py").write_text("# changed")
    with pytest.raises(ValueError, match="Plan changed"):
        deploy(home, token)
    target.mkdir(mode=0o700, parents=True)
    (target / "bridge.py").symlink_to(base / "files/tasks.py")
    with pytest.raises(ValueError, match="Unsafe"):
        deploy(home)


@pytest.mark.parametrize(
    "change",
    [{"workspace": "/different"}, {"running": True}, {"question": {"id": "x"}}],
)
def test_session_scope(change: dict) -> None:
    """Reject unrelated or busy sessions before a command can be sent."""
    rpc = AsyncMock(return_value=SESSION | change)
    with (
        patch.dict(dispatch.__globals__, rpc=rpc),
        pytest.raises(ValueError, match=r"Wrong workspace|not idle"),
    ):
        asyncio.run(dispatch({"action": "test", "session": "7"}, SETTINGS, {}))
    rpc.assert_awaited_once_with("sessions.get", "7")


def test_status_scope() -> None:
    """Only request metadata and expose selected fields for the configured workspace."""
    match = {
        "id": "7",
        "status": "ready",
        "running": False,
        "active": True,
        "model": "small",
    }
    records = {
        "7": {**match, "workspace": SETTINGS["workspace"], "messages": ["hidden"]},
        "8": {**SESSION, "id": "8", "workspace": "/different"},
    }
    rpc = AsyncMock(
        side_effect=[
            records.get(str(i), ValueError("no open session")) for i in range(1, 33)
        ],
    )
    with patch.dict(dispatch.__globals__, rpc=rpc):
        out = asyncio.run(dispatch({"action": "status"}, SETTINGS, {}))
    assert_that(
        out,
        equal_to({"workspace": SETTINGS["workspace"], "sessions": [match]}),
    )
    assert_that(
        rpc.await_args_list,
        equal_to([call("sessions.get", str(i)) for i in range(1, 33)]),
    )


def test_rpc() -> None:
    """Return only the fixed command result and preserve the callback contract."""
    result = {"exitCode": 0, "output": "ok", "cancelled": False, "truncated": False}
    rpc = AsyncMock(side_effect=[SESSION, result, SESSION, SESSION, {}])
    run = AsyncMock(return_value={"reply": "done"})
    request = {"session": "7", "action": "question", "message": "example"}
    with patch.dict(dispatch.__globals__, rpc=rpc):
        out = asyncio.run(dispatch({"action": "test", "session": "7"}, SETTINGS, {}))
        assert_that(out, equal_to({"session": "7", **result}))
        rpc.assert_awaited_with(
            "sessions.rpc",
            "7",
            command={
                "type": "bash",
                "command": "example-check",
                "excludeFromContext": True,
            },
        )
        asyncio.run(dispatch(request, SETTINGS, {"run": run}))
        run.assert_awaited_once_with(rpc, "7", request, Path(SETTINGS["workspace"]))
        asyncio.run(dispatch({"action": "model", "session": "7"}, SETTINGS, {}))
        rpc.assert_awaited_with(
            "sessions.rpc",
            "7",
            command={"type": "set_model", "provider": "example", "modelId": "small"},
        )
        with pytest.raises(ValueError, match="Unsupported"):
            asyncio.run(
                dispatch(
                    {"action": "test", "session": "7", "command": "other"},
                    SETTINGS,
                    {},
                ),
            )


def test_private_permissions(profile: tuple[Path, Path, Path]) -> None:
    """Reject readable private files before copying anything."""
    home, base, target = profile
    (base / "files/settings.json").chmod(0o644)
    with pytest.raises(ValueError, match="Unsafe"):
        deploy(home)
    assert_that(not target.exists())


def test_snapshot_integrity(profile: tuple[Path, Path, Path]) -> None:
    """A missing backup must not be mistaken for a new installation."""
    home, base, target = profile
    target.mkdir(mode=0o700, parents=True)
    old = target / "bridge.py"
    old.write_text("original")
    old.chmod(0o600)
    deploy(home, deploy(home))
    snapshot = next(base.glob("snapshot-*"))
    (snapshot / "bridge.py").unlink()
    with pytest.raises(ValueError, match="Damaged snapshot"):
        deploy(home, rollback=snapshot.name)
    assert_that(old.read_bytes(), equal_to((SOURCE / "bridge.py").read_bytes()))

# Copyright (c) 2026 Dotfiles contributors
"""Verify PyInstaller plans and drift using synthetic uv files only."""

import json
import runpy
import shlex
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to, is_in, not_

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT), *sys.path]):
    from lib.doctor.pyinstaller import check_pyinstaller
    from lib.uv_tools import COMMANDS, install_plan

PINS = {
    "pyinstaller": "6.0.1",
    "macholib": "1.2.3",
    "packaging": "23.1",
    "altgraph": "0.1.2",
    "pyinstaller-hooks-contrib": "2025.1",
    "setuptools": "80.0.0",
}


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Use alternate releases so hard-coded host versions cannot pass."""
    root = tmp_path.resolve() / "checkout"
    manifest = root / "config/uv/pyinstaller.toml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        'python = "3.13.7"\n[packages]\n'
        + "".join(f'{key} = "{pin}"\n' for key, pin in PINS.items()),
    )
    return root


def test_plan(checkout: Path) -> None:
    """Render both commands without executing mise, Python or the installer."""
    with patch("subprocess.Popen", side_effect=AssertionError):
        runtime, tool = map(shlex.split, install_plan(checkout).splitlines())
    uv = ["bin/mise-only/uv", "--no-config"]
    assert_that(runtime, equal_to([*uv, "python", "install", "--no-bin", "3.13.7"]))
    expected = [
        *uv,
        "--no-python-downloads",
        "tool",
        "install",
        "--managed-python",
        "--python",
        "3.13.7",
        "--no-build",
        "--with-executables-from",
        "macholib==1.2.3",
    ]
    for name in ("altgraph", "packaging", "pyinstaller-hooks-contrib", "setuptools"):
        expected.extend(("--with", f"{name}=={PINS[name]}"))
    assert_that(tool, equal_to([*expected, "pyinstaller==6.0.1"]))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("3.13.7", "3.13"),
        ("6.0.1", "latest"),
        ("1.2.3", "1.2.3; private-marker"),
        ("altgraph", "other"),
        ("[packages]", "other = true\n[packages]"),
    ],
)
def test_bad_plan(
    checkout: Path,
    before: str,
    after: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The CLI must not return partial commands or echo untrusted values."""
    manifest = checkout / "config/uv/pyinstaller.toml"
    manifest.write_text(manifest.read_text().replace(before, after))
    for path in ("bin/dotfiles", "lib/uv_tools.py"):
        (checkout / path).parent.mkdir()
        (checkout / path).write_bytes((ROOT / path).read_bytes())
    with (
        patch.object(sys, "argv", ["dotfiles", "pyinstaller-plan"]),
        patch.object(sys, "dont_write_bytecode", new=True),
        pytest.raises(SystemExit) as result,
    ):
        runpy.run_path(str(checkout / "bin/dotfiles"), run_name="__main__")
    assert_that(result.value.code, equal_to(2))
    captured = capsys.readouterr()
    assert_that(captured.out, equal_to(""))
    assert_that(captured.err, equal_to("ERROR: check config/uv/pyinstaller.toml\n"))


def _binary(file: Path) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("#!/bin/sh\nexit 97\n")
    file.chmod(0o700)


@pytest.fixture
def tool(checkout: Path) -> Path:
    """Synthesize interpreter, receipt, metadata and exposed commands."""
    local = checkout.parent / ".local"
    uv = local / "share/uv"
    runtime = uv / "python/cpython-3.13.7-macos-aarch64-none/bin/python3.13"
    _binary(runtime)
    folder = uv / "tools/pyinstaller"
    (folder / "bin").mkdir(parents=True)
    (folder / "bin/python").symlink_to(runtime)
    (folder / "pyvenv.cfg").write_text("version_info = 3.13.7\n")
    (local / "bin").mkdir()
    receipt = ["[tool]", 'python = "3.13.7"']
    for name, pin in PINS.items():
        receipt.extend(
            ["[[tool.requirements]]", f'name = "{name}"', f'specifier = "=={pin}"'],
        )
        site = folder / "lib/python3.13/site-packages"
        info = site / f"{name.replace('-', '_')}-{pin}.dist-info"
        info.mkdir(parents=True)
        (info / "METADATA").write_text(f"Name: {name}\nVersion: {pin}\n")
    for name, provider in COMMANDS.items():
        entry = local / "bin" / name
        _binary(folder / "bin" / name)
        entry.symlink_to(folder / "bin" / name)
        receipt.extend(
            [
                "[[tool.entrypoints]]",
                f'name = "{name}"',
                f'from = "{provider}"',
                f"install-path = {json.dumps(str(entry))}",
            ],
        )
    (folder / "uv-receipt.toml").write_text("\n".join(receipt))
    return folder


def _diagnose(home: Path, prefix: str = "") -> str:
    lines = []
    env = {"PATH": prefix + str(home / ".local/bin")}
    with patch("subprocess.Popen", side_effect=AssertionError):
        check_pyinstaller(
            home / "checkout",
            home,
            env,
            lambda *parts: lines.append(" ".join(parts)),
        )
    output = "\n".join(lines)
    assert_that(str(home), not_(is_in(output)))
    assert_that("private-marker", not_(is_in(output)))
    return output


def test_leftover_entry(checkout: Path) -> None:
    """A dangling command is a partial installation, not a clean machine."""
    home = checkout.parent
    entries = home / ".local/bin"
    entries.mkdir(parents=True)
    (entries / "pyinstaller").symlink_to(home / "missing")
    assert_that("FAIL uv PyInstaller", is_in(_diagnose(home)))


@pytest.mark.parametrize(
    ("relative", "edit", "label"),
    [
        ("pyvenv.cfg", ("3.13.7", "3.13.8"), "Python"),
        ("uv-receipt.toml", ("3.13.7", "3.13.8"), "receipt"),
        ("uv-receipt.toml", ("==23.1", "==23.2"), "receipt"),
        ("uv-receipt.toml", ("macho_dump", "private-marker"), "receipt"),
        ("uv-receipt.toml", ("[tool]", "[invalid"), "receipt"),
        (
            "lib/python3.13/site-packages/altgraph-0.1.2.dist-info/METADATA",
            ("0.1.2", "private-marker"),
            "altgraph",
        ),
    ],
)
def test_drift(
    checkout: Path,
    tool: Path,
    relative: str,
    edit: tuple[str, str],
    label: str,
) -> None:
    """Check the installed files independently of the recorded requirements."""
    home = checkout.parent
    assert_that(
        [line.split()[0] for line in _diagnose(home).splitlines()],
        equal_to(["PASS", "PASS", "PASS"]),
    )
    path = tool / relative
    path.write_text(path.read_text().replace(*edit))
    assert_that(f"FAIL uv PyInstaller {label}", is_in(_diagnose(home)))


def test_links_and_path(checkout: Path, tool: Path) -> None:
    """Distinguish a PATH shadow from a broken or misdirected tool."""
    home = checkout.parent
    other = home / "private-marker/macho_find"
    _binary(other)
    shadowed = _diagnose(home, f"{other.parent}:")
    assert_that("WARN uv PyInstaller macho_find", is_in(shadowed))
    entry = home / ".local/bin/macho_find"
    entry.unlink()
    entry.symlink_to(other)
    (tool / "bin/pyinstaller").chmod(0o600)
    (home / ".local/bin/pyi-makespec").unlink()
    text = _diagnose(home)
    for name in ("macho_find", "pyinstaller", "pyi-makespec"):
        assert_that(f"FAIL uv PyInstaller {name}", is_in(text))


@pytest.mark.parametrize("target", ["uv-receipt.toml", "bin/python"])
def test_redirected_tool(checkout: Path, tool: Path, target: str) -> None:
    """Reject foreign metadata and runtimes even when the file exists."""
    outside = checkout.parent / "private-marker"
    _binary(outside)
    path = tool / target
    path.unlink()
    path.symlink_to(outside)
    assert_that("FAIL uv PyInstaller", is_in(_diagnose(checkout.parent)))

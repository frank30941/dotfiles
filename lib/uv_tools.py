# Copyright (c) 2026 Dotfiles contributors
"""Share the Apple Silicon PyInstaller pins between setup and diagnosis."""

import re
import shlex
import tomllib
from pathlib import Path

COMMANDS = {
    "pyinstaller": "pyinstaller",
    "pyi-archive_viewer": "pyinstaller",
    "pyi-bindepend": "pyinstaller",
    "pyi-grab_version": "pyinstaller",
    "pyi-makespec": "pyinstaller",
    "pyi-set_version": "pyinstaller",
    "macho_dump": "macholib",
    "macho_find": "macholib",
    "macho_standalone": "macholib",
}
DEPENDENCIES = ("altgraph", "packaging", "pyinstaller-hooks-contrib", "setuptools")


def load_manifest(root: Path) -> tuple[str, dict[str, str]]:
    """Require exact numeric releases for the reviewed package set."""
    path = root / "config/uv/pyinstaller.toml"
    if not path.is_file() or path.resolve(strict=True) != path:
        raise ValueError
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    python = data.get("python")
    packages = data.get("packages")
    if (
        data.keys() != {"python", "packages"}
        or not isinstance(python, str)
        or not re.fullmatch(r"3\.[0-9]+\.[0-9]+", python)
        or not isinstance(packages, dict)
        or packages.keys() != {*COMMANDS.values(), *DEPENDENCIES}
        or any(
            not isinstance(value, str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", value)
            for value in packages.values()
        )
    ):
        raise ValueError
    return python, packages


def install_plan(root: Path) -> str:
    """Print-ready commands for a reviewed, fresh installation only."""
    python, packages = load_manifest(root)
    uv = ["bin/mise-only/uv", "--no-config"]
    runtime = [*uv, "python", "install", "--no-bin", python]
    tool = [
        *uv,
        "--no-python-downloads",
        "tool",
        "install",
        "--managed-python",
        "--python",
        python,
        "--no-build",
        "--with-executables-from",
        f"macholib=={packages['macholib']}",
    ]
    for name in DEPENDENCIES:
        tool.extend(("--with", f"{name}=={packages[name]}"))
    tool.append(f"pyinstaller=={packages['pyinstaller']}")
    return f"{shlex.join(runtime)}\n{shlex.join(tool)}\n"

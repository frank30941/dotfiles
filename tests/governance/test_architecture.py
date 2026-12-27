# Copyright (c) 2026 frank30941
"""Exercise module boundaries with inert source snippets."""

import runpy
from pathlib import Path

import pytest
from hamcrest import assert_that, empty, equal_to, not_

ROOT = Path(__file__).resolve().parents[2]


def checker() -> dict:
    """Load only the static checker."""
    return runpy.run_path(str(Path(__file__).with_name("architecture.py")))


def test_checkout() -> None:
    """Check production sources even when running pytest without CI."""
    assert_that(checker()["check"](ROOT), empty())


@pytest.mark.parametrize(
    ("source", "code"),
    [
        ("lib/pii/detect.py", 'runpy.run_path(str(ROOT / "bin/dotfiles-secrets"))'),
        ("lib/pii/detect.py", 'from runpy import run_path as load\nload("bin/tool")'),
        ("lib/context.py", 'path = ROOT / "bin" / "tool"\nrunpy.run_path(str(path))'),
        ("lib/gitnexus/runtime.py", "from . import updater"),
        ("lib/gitnexus/commands.py", "from .local import load_settings"),
        ("lib/git_records.py", "from lib.pii import policy"),
        ("bin/dotfiles", 'runpy.run_path("bin/dotfiles-pii.py")'),
        ("bin/dotfiles.py", 'runpy.run_path("lib/bootstrap.py")'),
        ("lib/pii/push.py", "from ..doctor import paths"),
        ("lib/doctor/privacy.py", "from lib.pii.policy import _private"),
        ("lib/pii/detect.py", 'runpy.run_path("lib/gitleaks.py")["_scan"]'),
        ("lib/context.py", "import os, experiments.example"),
        ("bin/dotfiles-pii", 'runpy.run_path(str(ROOT / "bin/dotfiles-secrets"))'),
        ("bin/dotfiles-secrets", "import lib.pii.policy"),
        ("bin/dotfiles-pii", 'runpy.run_path(ROOT / "bin/check-public-commit")'),
        ("bin/tool.py", 'importlib.import_module("experiments.example")'),
        (
            "lib/gitleaks.py",
            'api = runpy.run_path("lib/checked_process.py")\napi["_policy"]',
        ),
        ("lib/checked_process.py", 'runpy.run_path(ROOT / "lib" / arbitrary)'),
        ("bin/dotfiles", 'runpy.run_path(ROOT / "bin" / arbitrary)'),
        ("bin/dotfiles", 'runpy.run_path("bin/<scanner>")'),
        ("lib/checked_process.py", 'runpy.run_path("lib/<policy>")'),
        ("lib/pii/detect.py", "import lib.gitleaks as scanner\nscanner._scan()"),
        ("lib/pii/detect.py", "import lib.gitleaks\nlib.gitleaks._scan()"),
        (
            "lib/context.py",
            'runpy.run_path(str(Path(__file__).resolve().parents[1] / "bin/dotfiles"))',
        ),
        ("lib/foo.py", "runpy.run_path(dynamic_target)"),
        ("shell/zprofile", "nix-instantiate --version"),
        ("shell/zshenv", 'source "$HOME/.dotfiles/experiments/setup.zsh"'),
        ("shell/managed-path.zsh", '. "$HOME/.dotfiles/shell/zshrc"'),
        ("shell/startup-path.zsh", "data=$(python3 -IB bin/dotfiles context)"),
    ],
)
def test_forbidden(source: str, code: str) -> None:
    """Reject reverse edges, unreviewed loaders and private interfaces."""
    issues = checker()["inspect_source"](source, code)
    assert_that(issues, not_(empty()))
    assert_that(issues[0].startswith(source + ":"), equal_to(obj=True))


@pytest.mark.parametrize(
    ("source", "code"),
    [
        ("bin/dotfiles", 'runpy.run_path(str(ROOT / "lib/agent_checks.py"))'),
        ("bin/dotfiles", "from lib.doctor import diagnose"),
        ("lib/context.py", 'wrapper = ROOT / "bin/mise-cli"'),
        ("lib/doctor/privacy.py", '_regular(root / "bin/dotfiles")'),
        ("lib/pii/detect.py", 'runpy.run_path(str(ROOT / "lib/gitleaks.py"))["scan"]'),
        (
            "lib/gitnexus/commands.py",
            'runpy.run_path(Path(__file__).with_name("runtime.py"))',
        ),
        ("lib/git_records.py", 'note = "experiments/example"\nraise RuntimeError'),
        ("shell/zshenv", '# source "$HOME/.dotfiles/shell/zshrc"'),
        ("shell/context.zsh", "for tool in python3 node; do :; done"),
    ],
)
def test_allowed(source: str, code: str) -> None:
    """Distinguish ordinary data and allowed imports from loading an entry."""
    assert_that(checker()["inspect_source"](source, code), empty())


def test_untracked_modules(tmp_path: Path) -> None:
    """Check new modules and extensionless entries without running them."""
    for name in ("lib/new/feature.py", "bin/new-entry"):
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_text(
            "#!/usr/bin/env python3\nraise RuntimeError\nimport experiments.x",
        )
    issues = checker()["check"](tmp_path)
    violations = [issue for issue in issues if "disallowed dependency" in issue]
    assert_that(len(violations), equal_to(2))


@pytest.mark.parametrize(
    "edges",
    [
        {"lib/a": "lib/b", "lib/b": "lib/a"},
        {"lib/new": "bin/dotfiles"},
        {"lib/agent_checks": "integrations/tlc/check.py"},
        {"lib/agent_checks": "agent-config/skills/pi-judge/scripts/judge.py"},
        {"bin/new": "experiments/prototype"},
        {"lib/gitnexus/runtime": "lib/gitnexus/local"},
    ],
)
def test_policy_invariants(edges: dict[str, str]) -> None:
    """Adding an allowed edge must not legitimize a cycle or a reverse dependency."""
    assert_that(checker()["check_policy"](edges), not_(empty()))


@pytest.mark.parametrize(
    ("code", "lines"),
    [
        ('p = "bin/tool"\nrunpy.run_path(p)\np = "lib/gitleaks.py"', [2]),
        ('p = "lib/gitleaks.py"\nrunpy.run_path(p)\np = "bin/tool"', []),
        (
            (
                'def bad():\n p = "bin/tool"\n runpy.run_path(p)\n'
                'def good():\n p = "lib/gitleaks.py"\n runpy.run_path(p)'
            ),
            [3],
        ),
        (
            (
                'p = "lib/gitleaks.py"\ndef outer():\n'
                ' async def inner():\n  p = "bin/tool"\n  runpy.run_path(p)\n'
                " runpy.run_path(p)\nrunpy.run_path(p)"
            ),
            [5],
        ),
        ('p = "lib/gitleaks.py"\ndef load(p):\n runpy.run_path(p)', [3]),
        ('p = "bin/tool"\np = runpy.run_path(p)', [2]),
        ('p = "lib/gitleaks.py"\np += ".other"\nrunpy.run_path(p)', [3]),
        ('p = "lib/gitleaks.py"\nclass A:\n p = "bin/tool"\nrunpy.run_path(p)', []),
        (
            (
                'p = "bin/tool"\nclass A:\n p = "lib/gitleaks.py"\n'
                " def f(self):\n  runpy.run_path(p)"
            ),
            [5],
        ),
        (
            'p = "bin/tool"\nif enabled:\n p = "lib/gitleaks.py"\nrunpy.run_path(p)',
            [4],
        ),
        (
            (
                "def first():\n import lib.gitleaks as g\n g._scan()\n"
                "def second(g):\n g._scan()"
            ),
            [3],
        ),
    ],
)
def test_load_scope(code: str, lines: list[int]) -> None:
    """A later assignment or sibling function cannot change an earlier load."""
    issues = checker()["inspect_source"]("lib/pii/detect.py", code)
    assert_that([int(issue.split(":")[1]) for issue in issues], equal_to(lines))


def test_dispatch_paths() -> None:
    """Recognize the same two loaders through intermediates and reject other inputs."""
    inspect = checker()["inspect_source"]
    scanner = 'name = "dotfiles-" + sys.argv[1]\nrunpy.run_path(ROOT / "bin" / name)'
    assert_that(inspect("bin/dotfiles", scanner), empty())
    split = "command = sys.argv[1]\n" + scanner.replace("sys.argv[1]", "command")
    assert_that(inspect("bin/dotfiles", split), empty())
    assert_that(inspect("bin/dotfiles", scanner.replace("[1]", "[2]")), not_(empty()))
    policy = (
        'def _policy(module):\n path = ROOT / "lib" / module\n'
        ' return runpy.run_path(str(path))\n_policy("git_commands.py")'
    )
    assert_that(inspect("lib/checked_process.py", policy), empty())
    bad = policy.replace("git_commands.py", "pii/push.py")
    assert_that(inspect("lib/checked_process.py", bad), not_(empty()))
    assert_that(
        inspect("lib/checked_process.py", policy.replace("_policy", "other")),
        not_(empty()),
    )


@pytest.mark.parametrize(
    "name",
    [
        "lib/gitleaks.py",
        "lib/doctor/__init__.py",
        "shell/mise-path.zsh",
        "bin/dotfiles-pii",
        "bin/gitnexus-main-update.py",
    ],
)
def test_required_sources(tmp_path: Path, name: str) -> None:
    """Missing, empty and redirected dependencies cannot satisfy the checkout."""
    check = checker()["check"]
    path = tmp_path / name
    path.parent.mkdir(parents=True)
    marker = f"{name}:"
    for state in ("missing", "empty", "blank", "link", "regular"):
        if state == "empty":
            path.touch()
        elif state == "blank":
            path.write_bytes(b" \t\n")
        elif state == "link":
            path.unlink()
            path.symlink_to(Path(__file__))
        elif state == "regular":
            path.unlink()
            path.write_text("# fixture\n")
        rejected = any(issue.startswith(marker) for issue in check(tmp_path))
        assert_that(rejected, equal_to(state != "regular"), state)


@pytest.mark.parametrize("name", ["dotfiles", "dotfiles-homebrew", "dotfiles-secrets"])
def test_python_entry_syntax(tmp_path: Path, name: str) -> None:
    """A changed shebang must not exempt a Python entry from syntax checks."""
    entry = tmp_path / "bin" / name
    entry.parent.mkdir()
    entry.write_text("#!/bin/sh\nif (\n")
    issues = checker()["check"](tmp_path)
    prefix = f"bin/{name}: invalid syntax"
    assert_that(any(issue.startswith(prefix) for issue in issues))

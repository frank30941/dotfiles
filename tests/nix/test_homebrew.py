# Copyright (c) 2026 frank30941
"""Verify Homebrew rendering and reconciliation with stubbed commands."""

import importlib.machinery
import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to, is_in, not_

ROOT = Path(__file__).resolve().parents[2]
loader = importlib.machinery.SourceFileLoader(
    "brew_manager",
    str(ROOT / "bin/dotfiles-homebrew"),
)
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)


def test_render_only_managed_categories() -> None:
    """Verify render only managed categories."""
    assert_that(
        m.render(
            {
                "system": ["git", "jq"],
                "bootstrap": ["mise"],
                "casks": ["ghostty"],
                "legacy": ["terraform"],
            },
        ),
        equal_to(
            "# Generated from dotfiles Homebrew Nix manifest; do not "
            'edit.\nbrew "git"\nbrew "jq"\nbrew "mise"\ncask "ghostty"\n',
        ),
    )


def test_render_external_formula_without_tap_trust() -> None:
    """Verify render external formula without tap trust."""
    manifest = {
        "system": [],
        "bootstrap": [],
        "casks": [],
        "external": [
            {
                "tap": "jundot/omlx",
                "url": "https://github.com/jundot/omlx",
                "formula": "omlx",
            },
        ],
    }
    assert_that(
        m.render(manifest).splitlines()[1:],
        equal_to(
            [
                'tap "jundot/omlx", "https://github.com/jundot/omlx"',
                'brew "jundot/omlx/omlx"',
            ],
        ),
    )


def test_reject_external_source_mismatch() -> None:
    """Verify reject external source mismatch."""
    manifest = {
        "system": [],
        "bootstrap": [],
        "casks": [],
        "external": [
            {
                "tap": "jundot/omlx",
                "url": "https://github.com/other/repo",
                "formula": "omlx",
            },
        ],
    }
    with pytest.raises(ValueError, match="Homebrew tap URL"):
        m.render(manifest)


def test_reject_code_in_names() -> None:
    """Verify reject code in names."""
    for name in [
        'x"; system("bad")',
        "owner/tap/tool",
        "../bad",
        "thing\nother",
        "-unsafe",
    ]:
        with pytest.raises(ValueError, match="Unsafe Homebrew package name"):
            m.render({"system": [name], "bootstrap": [], "casks": []})


def test_reject_duplicates() -> None:
    """Verify reject duplicates."""
    with pytest.raises(ValueError, match="Duplicate Homebrew package"):
        m.render({"system": ["mise"], "bootstrap": ["mise"], "casks": []})


def test_environment_disables_automatic_mutation() -> None:
    """Verify environment disables automatic mutation."""
    with patch.dict(
        m.os.environ,
        {"HOMEBREW_BUNDLE_INSTALL_CLEANUP": "1", "HOMEBREW_BUNDLE_FILE": "/bad"},
    ):
        e = m.brew_environment()
    assert_that("HOMEBREW_BUNDLE_INSTALL_CLEANUP", not_(is_in(e)))
    assert_that("HOMEBREW_BUNDLE_FILE", not_(is_in(e)))
    assert_that(e["HOMEBREW_NO_AUTO_UPDATE"], equal_to("1"))
    assert_that(e["HOMEBREW_NO_INSTALL_CLEANUP"], equal_to("1"))
    assert_that(e["HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK"], equal_to("1"))


def test_apply_satisfied_is_noop() -> None:
    """Verify apply satisfied is noop."""
    with patch.object(m, "run_brew", return_value=0) as call:
        assert_that(m.reconcile(Path("fixture/Brewfile"), apply=True), equal_to(0))
    assert_that(call.call_count, equal_to(1))
    assert_that(
        call.call_args.args[0],
        equal_to(["bundle", "check", "--no-upgrade", "--file=fixture/Brewfile"]),
    )


def test_check_never_installs() -> None:
    """Verify check never installs."""
    with patch.object(m, "run_brew", return_value=1) as call:
        assert_that(m.reconcile(Path("fixture/Brewfile"), apply=False), equal_to(1))
    assert_that(call.call_count, equal_to(1))


def test_apply_installs_only_with_no_upgrade() -> None:
    """Verify apply installs only with no upgrade."""
    with patch.object(m, "run_brew", side_effect=[1, 0, 0]) as call:
        assert_that(m.reconcile(Path("fixture/Brewfile"), apply=True), equal_to(0))
    assert_that(
        call.call_args_list[1].args[0],
        equal_to(["bundle", "install", "--no-upgrade", "--file=fixture/Brewfile"]),
    )
    assert_that(call.call_count, equal_to(3))


def test_no_install_on_abnormal_check() -> None:
    """Verify no install on abnormal check."""
    with patch.object(m, "run_brew", return_value=2) as call:
        assert_that(m.reconcile(Path("fixture/Brewfile"), apply=True), equal_to(2))
    assert_that(call.call_count, equal_to(1))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))

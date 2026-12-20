# Copyright (c) 2026 frank30941
"""Exercise both read-only context entry points without loading daily shell files."""

import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

from hamcrest import assert_that, contains_string, equal_to

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

ROOT = Path(__file__).resolve().parents[2]


class ContextTests(unittest.TestCase):
    """Regression tests for context."""

    def test_on_demand_command(self) -> None:
        """Keep the reviewed command usable below the checkout root."""
        command = (
            '/opt/homebrew/bin/python3 -IB "$HOME/.dotfiles/bin/dotfiles" '
            "context --summary"
        )
        assert_that(
            (ROOT / "AGENTS.md").read_text(encoding="utf-8"),
            contains_string(command),
        )

    def test_process_context(self) -> None:
        """Verify process context."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            shims = home / ".local/share/mise/shims"
            shims.mkdir(parents=True)
            probe = shims / "node"
            probe.write_text('#!/bin/sh\n> "$HOME/executed"\n')
            probe.chmod(0o700)
            env = {"HOME": str(home), "PATH": str(shims)}

            def report(cwd: Path) -> dict:
                output = check_output(
                    [sys.executable, ROOT / "bin/dotfiles", "context"],
                    cwd=cwd,
                    env=env,
                )
                return json.loads(output)

            assert_that(
                bool(report(ROOT / "shell")["repo"]["is_dotfiles"]),
                equal_to(obj=True),
            )
            data = report(home)
            assert_that(data["repo"], equal_to({"root": None, "is_dotfiles": False}))
            assert_that(
                data["tools"]["node"],
                equal_to(
                    {"path": "~/.local/share/mise/shims/node", "source": "mise-shim"},
                ),
            )
            assert_that(
                data["tools"]["python3"],
                equal_to({"path": None, "source": "missing"}),
            )
            env["XDG_DATA_HOME"] = "relative"
            assert_that(report(home)["tools"]["node"]["source"], equal_to("mise-shim"))
            xdg = home / "xdg data"
            xdg.mkdir()
            shims.parent.rename(xdg / "mise")
            env.update(XDG_DATA_HOME=xdg.name, PATH=str(xdg / "mise/shims"))
            assert_that(report(home)["tools"]["node"]["source"], equal_to("other"))
            env["MISE_DATA_DIR"] = "xdg data/mise"
            assert_that(report(home)["tools"]["node"]["source"], equal_to("other"))
            env["XDG_DATA_HOME"] = f"{xdg}///"
            assert_that(report(home)["tools"]["node"]["source"], equal_to("mise-shim"))
            assert_that(report(ROOT)["tools"]["node"]["source"], equal_to("mise-shim"))
            assert_that(bool((home / "executed").exists()), equal_to(obj=False))
            run_process(
                ["/usr/bin/git", "init", "-q", "--template=", home],
                check=True,
            )
            assert_that(
                report(home)["repo"],
                equal_to({"root": "~", "is_dotfiles": False}),
            )

    def test_summary_preserves_entry_order_and_hides_unknown_paths(self) -> None:
        """Verify summary preserves entry order and hides unknown paths."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            custom = home / "unlisted-private-dir"
            data = home / "custom mise"
            direct = data / "installs/pnpm/1.2.3/bin"
            for entry in (custom / "uv", direct / "pnpm", data / "shims/uv"):
                entry.parent.mkdir(parents=True)
                entry.write_text('#!/bin/sh\n> "$HOME/executed"\n')
                entry.chmod(0o700)
            protected = ROOT / "bin/mise-only"
            for path, uv, pnpm in (
                (f"{protected}:{custom}:{direct}", "mise-only", "mise-only"),
                (f"{custom}:{direct}:{protected}", "unknown", "mise-install"),
                (str(data / "shims"), "mise-shim", "missing"),
            ):
                env = {"HOME": str(home), "MISE_DATA_DIR": str(data), "PATH": path}
                cmd = [sys.executable, "-IB", ROOT / "bin/dotfiles", "context"]
                output = check_output(
                    [*cmd, "--summary"],
                    cwd=ROOT / "docs" / "tools",
                    env=env,
                    text=True,
                )
                assert_that(
                    output,
                    equal_to(
                        "worktree=dotfiles node=missing "
                        f"python3=missing uv={uv} pnpm={pnpm}\n",
                    ),
                )
                tools = json.loads(
                    check_output(cmd, cwd=ROOT, env=env),
                )["tools"]
                assert_that(
                    tools["uv"]["source"],
                    equal_to("other" if uv == "unknown" else uv),
                )
                assert_that(tools["pnpm"]["source"], equal_to(pnpm))
                if pnpm == "mise-only":
                    assert_that(
                        tools["pnpm"]["path"],
                        equal_to(str(protected / "pnpm")),
                    )
            assert_that(bool((home / "executed").exists()), equal_to(obj=False))

    def test_parent_after_symlink_is_not_a_known_entry(self) -> None:
        """Do not collapse a symlink followed by .. into a trusted directory."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            child = home / "elsewhere/child"
            child.mkdir(parents=True)
            link = home / "link"
            link.symlink_to(child)
            entry = link / "../.local/bin"
            entry.mkdir(parents=True)
            probe = entry / "node"
            probe.write_text('#!/bin/sh\n> "$HOME/executed"\n')
            probe.chmod(0o700)
            env = {"HOME": str(home), "PATH": str(entry)}
            cmd = [sys.executable, "-IB", ROOT / "bin/dotfiles", "context"]
            report = json.loads(check_output(cmd, cwd=home, env=env))
            assert_that(report["tools"]["node"]["source"], equal_to("other"))
            assert_that(
                check_output([*cmd, "--summary"], cwd=home, env=env, text=True),
                equal_to(
                    "worktree=none node=unknown python3=missing "
                    "uv=missing pnpm=missing\n",
                ),
            )
            assert_that((home / "executed").exists(), equal_to(obj=False))

    def test_zsh_context(self) -> None:
        """Verify zsh context."""
        script = """
source "$1"
alias node=': private-value'
python3() { return 99; }
alias uv=': private-value'
pnpm() { return 99; }
_dotfiles_mise_path() { return 99; }
precmd_functions=(private_hook _dotfiles_mise_path)
dotfiles-shell-context
"""
        for flags, interactive in [("-fc", "off"), ("-fic", "on")]:
            with self.subTest(flags=flags):
                output = check_output(
                    ["/bin/zsh", flags, script, "test", ROOT / "shell/context.zsh"],
                    text=True,
                    env={"PATH": "/usr/bin:/bin"},
                )
                assert_that(
                    output.splitlines(),
                    equal_to(
                        [
                            f"interactive={interactive}",
                            "mise.precmd=registered",
                            "mise.chpwd=absent",
                            "node: alias",
                            "python3: function",
                            "uv: alias",
                            "pnpm: function",
                        ],
                    ),
                )


if __name__ == "__main__":
    unittest.main()

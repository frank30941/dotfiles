# Copyright (c) 2026 frank30941
"""Exercise both read-only context entry points without loading daily shell files."""

import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to

process_api = runpy.run_path(
    str(Path(__file__).resolve().with_name("fixture_process.py")),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

ROOT = Path(__file__).resolve().parents[1]


class ContextTests(unittest.TestCase):
    """Regression tests for context."""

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
                    cwd=ROOT,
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

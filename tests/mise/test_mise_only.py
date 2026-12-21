# Copyright (c) 2026 frank30941
"""Exercise the real mise resolver with isolated configs and fake executables."""

import runpy
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]


class MiseOnlyTests(unittest.TestCase):
    """Regression tests for mise only."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        (self.home / ".dotfiles").symlink_to(ROOT)
        self.data = self.home / "data"
        config = ROOT / "config/mise/development-tools.toml"
        tools = tomllib.loads(config.read_text())["tools"]
        self.uv = tools["uv"]
        self.pnpm = tools["pnpm"]
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.home}/caller:/usr/bin:/bin",
            "MISE_DATA_DIR": str(self.data),
            "MISE_TRUSTED_CONFIG_PATHS": str(self.home),
            "MISE_GLOBAL_CONFIG_FILE": str(config),
            "MISE_SYSTEM_CONFIG_FILE": str(self.home / "empty.toml"),
            "MISE_NO_HOOKS": "1",
            "MISE_NO_ENV": "1",
            "MISE_OFFLINE": "1",
            "MISE_AUTO_INSTALL": "0",
        }
        for name in ("uv", "pnpm"):
            self.stub(self.home / "caller" / name, "exit 88")
        self.stub(
            self.data / "installs/npm-corepack" / tools["npm:corepack"] / "bin/pnpm",
            "exit 89",
        )

    def stub(self, path: Path, script: str) -> None:
        """Create a test executable at the requested path."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n" + script + "\n")
        path.chmod(0o700)

    def invoke(self, name: str) -> subprocess.CompletedProcess:
        """Run the selected wrapper under the fixture environment."""
        script = f"""
set -eu
source ~/.dotfiles/shell/startup-path.zsh
VIRTUAL_ENV=$HOME/project
path=("$VIRTUAL_ENV/bin" "$HOME/caller" $path)
source ~/.dotfiles/shell/refresh-path.zsh
[[ $path[1] == "$HOME/.dotfiles/bin/mise-only" && $path[2] == "$VIRTUAL_ENV/bin" ]]
command {name} 'a b' ''
"""
        return run_process(
            ["/bin/zsh", "-fc", script],
            check=False,
            cwd=self.home,
            env=self.env,
            capture_output=True,
            text=True,
        )

    def test_resolvers_agree_across_shell_and_python(self) -> None:
        """Resolve the same shim root without relying on the working directory."""
        resolve = runpy.run_path(str(ROOT / "lib/mise_paths.py"))["mise_data_dir"]
        xdg = self.home / "xdg data"
        default = self.home / ".local/share/mise"
        for data, base, expected in (
            ("", "", default),
            ("relative", "project", default),
            ("relative", f"{xdg}///", xdg / "mise"),
            (f"{self.data}///", str(xdg), self.data),
        ):
            with self.subTest(data=data, base=base):
                env = self.env | {"MISE_DATA_DIR": data, "XDG_DATA_HOME": base}
                assert_that(resolve(self.home, env), equal_to(expected))
                shim = expected / "shims/node"
                self.stub(shim, 'echo "$0"')
                self.stub(shim.with_name("fixture-tool"), "exit 1")
                script = f"""
set -eu
source {ROOT}/shell/startup-path.zsh
source {ROOT}/shell/refresh-path.zsh
whence -p fixture-tool
"""
                for argv, target in (
                    (["/bin/zsh", "-fc", script], shim.with_name("fixture-tool")),
                    ([str(ROOT / "bin/mise-cli/node")], shim),
                ):
                    result = run_process(
                        argv,
                        cwd=self.home,
                        env=env,
                        check=True,
                        capture_output=True,
                        text=True,
                    )
                    assert_that(result.stdout, equal_to(f"{target}\n"))

    def test_selection(self) -> None:
        """Verify selection."""
        for name, version in [
            ("uv", self.uv),
            ("pnpm", self.pnpm),
            ("uv", "0.12.1"),
            ("pnpm", "10.33.2"),
        ]:
            self.stub(
                self.data
                / "installs"
                / name
                / version
                / ("uv-aarch64-apple-darwin" if name == "uv" else "bin")
                / name,
                f'echo "{version}:$#:$1:'
                '${npm_config_manage_package_manager_versions:-}"',
            )
        for project, uv, pnpm in [
            (False, self.uv, self.pnpm),
            (True, "0.12.1", "10.33.2"),
        ]:
            if project:
                (self.home / "mise.toml").write_text(
                    f'[tools]\nuv="{uv}"\npnpm="{pnpm}"\n',
                )
            for name, expected in [
                ("uv", f"{uv}:2:a b:"),
                ("pnpm", f"{pnpm}:2:a b:false"),
            ]:
                result = self.invoke(name)
                assert_that(result.returncode, equal_to(0), str(result.stderr))
                assert_that(result.stdout.strip(), equal_to(expected))

    def test_relative_xdg_uses_home(self) -> None:
        """Match the resolver and wrapper on the default installation."""
        self.env.update(XDG_DATA_HOME="local", MISE_DATA_DIR="")
        for base in (self.home / ".local/share", self.home / "local"):
            self.stub(
                base / "mise/installs/pnpm" / self.pnpm / "bin/pnpm",
                f"echo '{base}'",
            )
        result = self.invoke("pnpm")
        assert_that(result.returncode, equal_to(0), str(result.stderr))
        assert_that(result.stdout.strip(), equal_to(str(self.home / ".local/share")))

    def test_relative_data_uses_xdg_and_preserves_environment(self) -> None:
        """Reject project-relative installs without replacing caller variables."""
        xdg = self.home / "xdg data"
        self.env.update(
            XDG_DATA_HOME=f"{xdg}///",
            MISE_DATA_DIR="local/mise",
            base="a",
            data="b",
            tool="c",
            target="d",
        )
        for base in (xdg, self.home / "local"):
            self.stub(
                base / "mise/installs/pnpm" / self.pnpm / "bin/pnpm",
                f'echo "{base}:$base:$data:$tool:$target"',
            )
        result = self.invoke("pnpm")
        assert_that(result.returncode, equal_to(0), str(result.stderr))
        assert_that(result.stdout.strip(), equal_to(f"{xdg}:a:b:c:d"))

    def test_missing_tools_never_use_caller_or_corepack(self) -> None:
        """Verify missing tools never use caller or corepack."""
        for name in ("uv", "pnpm"):
            result = self.invoke(name)
            assert_that(result.returncode, equal_to(127), str(result.stderr))

    def test_redirect_outside_installation(self) -> None:
        """Verify redirect outside installation."""
        target = self.data / "installs/uv" / self.uv / "uv-aarch64-apple-darwin/uv"
        target.parent.mkdir(parents=True)
        target.symlink_to(self.home / "caller/uv")
        assert_that(self.invoke("uv").returncode, equal_to(127))


if __name__ == "__main__":
    unittest.main()

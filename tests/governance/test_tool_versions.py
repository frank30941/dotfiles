# Copyright (c) 2026 frank30941
"""Exercise the version policy on temporary TOML; never invoke mise."""

import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to, is_in

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]


def test_checkout_policy(tmp_path: Path) -> None:
    """Use a synthetic checkout independent from the active global mise profile."""
    check = runpy.run_path(str(ROOT / "tests/mise/mise-tools.py"))["check_repo"]
    mise = tmp_path / "config/mise"
    mise.mkdir(parents=True)
    node, nexus = "1.2.3", "4.5.6"
    manifest = mise / "development-tools.toml"

    def declare(node_version: str, nexus_version: str) -> None:
        manifest.write_text(
            f'tools.node = "{node_version}"\n'
            f'tools."npm:gitnexus" = "{nexus_version}"\n'
            'tools."github:asamarts/alint".version = "4.5.6"\n',
        )

    # Checking declarations must not parse or execute an optional updater.
    updater = tmp_path / "lib/gitnexus/updater.py"
    updater.parent.mkdir(parents=True)
    updater.write_text("raise RuntimeError")
    runtime = updater.with_name("runtime.py")
    pins = f'NODE_VERSION: str = "{node}"\nGITNEXUS_VERSION = "{nexus}"\n'
    runtime.write_text(pins + "raise RuntimeError")
    declare(node, nexus)
    inventory = mise / "retained-cli.toml"
    inventory.write_text(f'current_corepack.node_version = "{node}"')
    config = mise / "config.toml"
    config.write_text('settings.shims.exclude = ["other"]')
    check(tmp_path, "4.5.6")
    for invalid in (
        pins.replace(node, "9.9.9"),
        pins.replace(nexus, "9.9.9"),
        pins + 'NODE_VERSION = "1.2.3"',
        pins + 'NODE_VERSION += ".0"',
        pins + 'other = NODE_VERSION = "0.0.1"',
        pins.replace('"1.2.3"', "get_version()"),
        'NODE_VERSION = "1.2.3"',
    ):
        runtime.write_text(invalid)
        with pytest.raises(AssertionError, match="GitNexus"):
            check(tmp_path)
    runtime.write_text(pins)
    redirect = tmp_path / "linked"
    redirect.mkdir()
    (redirect / "config").symlink_to(tmp_path / "config")
    (redirect / "lib").symlink_to(tmp_path / "lib")
    with pytest.raises(AssertionError, match="checkout"):
        check(redirect)
    with pytest.raises(AssertionError, match="CI alint"):
        check(tmp_path, "4.5.7")
    for value in ('"uv"', '[["uv"]]', "[1]"):
        config.write_text(f"settings.shims.exclude = {value}")
        with pytest.raises(AssertionError, match="array of strings"):
            check(tmp_path)
    config.write_text("settings.shims.exclude = []")
    inventory.write_text('current_corepack.node_version = "1.2.4"')
    with pytest.raises(AssertionError, match="Corepack"):
        check(tmp_path)
    declare("1.2.4", nexus)
    with pytest.raises(AssertionError, match="GitNexus"):
        check(tmp_path)
    inventory.write_text(f'current_corepack.node_version = "{node}"')
    declare(node, "0.0.1")
    with pytest.raises(AssertionError, match="GitNexus"):
        check(tmp_path)


class ToolVersionTests(unittest.TestCase):
    """Regression tests for tool version."""

    def check_config(self, content: str) -> subprocess.CompletedProcess:
        """Validate a temporary mise declaration."""
        with tempfile.TemporaryDirectory(prefix="dotfiles-version-test-") as directory:
            config = Path(directory) / "tools.toml"
            config.write_text(content)
            return run_process(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "bin/check-tool-versions"),
                    str(config),
                ],
                check=False,
                capture_output=True,
                text=True,
            )

    def test_accepts_pins_and_ignores_comments_and_other_fields(self) -> None:
        """Verify accepts pins and ignores comments and other fields."""
        result = self.check_config("""# latest is prohibited in versions
[tools]
node = "24.13.1"
uv = ["0.14.0", "0.12.1"]
"github:owner/tool" = { version = "1.2.3", asset_pattern = "latest-build" }
[settings]
example = "latest"
""")
        assert_that(result.returncode, equal_to(0), str(result.stderr))

    def test_rejects_latest_in_each_supported_declaration_shape(self) -> None:
        """Verify rejects latest in each supported declaration shape."""
        for declaration in (
            '"latest"',
            '{ version = "latest" }',
            '["1.2.3", "latest"]',
            '[{ version = "latest" }]',
            '"latest:24"',
            '"prefix:latest"',
            '" LATEST "',
        ):
            with self.subTest(declaration=declaration):
                result = self.check_config("[tools]\nnode = " + declaration + "\n")
                assert_that(result.returncode, equal_to(1), str(result.stderr))
                assert_that("tools.toml", is_in(result.stderr))
                assert_that("node", is_in(result.stderr))
                assert_that("latest", is_in(result.stderr.lower()))

    def test_rejects_implicit_or_invalid_versions(self) -> None:
        """Verify rejects implicit or invalid versions."""
        for declaration in ("{}", '{ bin = "tool" }', "[]", "true", '""'):
            with self.subTest(declaration=declaration):
                result = self.check_config("[tools]\nnode = " + declaration + "\n")
                assert_that(result.returncode, equal_to(1), str(result.stderr))
                assert_that("node", is_in(result.stderr))

    def test_rejects_other_floating_requests(self) -> None:
        """Verify rejects other floating requests."""
        for version in (
            "lts",
            "lts/iron",
            "stable",
            "nightly",
            "*",
            "24",
            "24.13",
            "24.x",
            "^24.13.1",
            "~24.13.1",
            ">=24.0.0",
            "prefix:24",
            "ref:main",
            "main",
            "master",
        ):
            with self.subTest(version=version):
                result = self.check_config(f'[tools]\nnode = "{version}"\n')
                assert_that(result.returncode, equal_to(1), str(result.stderr))
                assert_that("node", is_in(result.stderr))

    def test_accepts_full_release_and_commit_versions(self) -> None:
        """Verify accepts full release and commit versions."""
        for version in (
            "24.13.1",
            "v1.2.3",
            "1.2.3-rc.1",
            "1.2.3+build.4",
            "3.13.1t",
            "2026.11.10",
            "ref:" + "a1" * 20,
        ):
            with self.subTest(version=version):
                result = self.check_config(f'[tools]\nnode = "{version}"\n')
                assert_that(result.returncode, equal_to(0), str(result.stderr))

    def test_invalid_toml_fails(self) -> None:
        """Verify invalid toml fails."""
        result = self.check_config("[tools\n")
        assert_that(result.returncode, equal_to(1), str(result.stderr))
        assert_that("tools.toml", is_in(result.stderr))

    def lint_fixture(self) -> tuple[Path, dict[str, str]]:
        """Prepare a disposable checkout with offline lint tools."""
        tmp = tempfile.TemporaryDirectory(prefix="dotfiles-lint-test-")
        self.addCleanup(tmp.cleanup)
        directory = tmp.name
        root = Path(directory)
        (root / "bin").mkdir()
        for name in (
            "lint",
            "check-tool-versions",
            "dotfiles",
            "dotfiles-homebrew",
            "dotfiles-secrets",
            "cortex-mcp",
            "mise-only-exec",
        ):
            shutil.copy2(ROOT / "bin" / name, root / "bin" / name)
        (root / "tests/governance").mkdir(parents=True)
        shutil.copy2(
            ROOT / "tests/governance/architecture.py",
            root / "tests/governance",
        )
        (root / "lib").mkdir()
        shutil.copy2(ROOT / "lib/tool_versions.py", root / "lib")
        policy = runpy.run_path(str(ROOT / "tests/governance/architecture.py"))
        for name in policy["required_files"]():
            target = root / name
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("# fixture\n")
        (root / "config/mise/nested").mkdir(parents=True)
        shutil.copytree(
            ROOT / "config/mise/gitleaks",
            root / "config/mise/gitleaks",
        )
        toolbin = root / "toolbin"
        toolbin.mkdir()
        (toolbin / "python3").symlink_to(sys.executable)
        # No tracked files or Nix inputs should reach these tools.
        for tool in ("nix-instantiate", "editorconfig-checker"):
            parser = toolbin / tool
            parser.write_text("#!/bin/sh\nexit 99\n")
            parser.chmod(0o755)
        run_process(
            ["/usr/bin/git", "init", "-q", "--template=", root],
            env={"HOME": directory, "GIT_CONFIG_NOSYSTEM": "1"},
            check=True,
        )
        env = {"HOME": directory, "PATH": str(toolbin) + ":/usr/bin:/bin"}
        return root, env

    def test_lint_rejects_latest_in_new_nested_config(self) -> None:
        """Verify lint rejects latest in new nested config."""
        root, env = self.lint_fixture()
        config = root / "config/mise/nested/new-tools.toml"
        for version, status in (("latest", 1), ("1.2.3", 0)):
            config.write_text(f'[tools]\n"npm:example" = "{version}"\n')
            result = run_process(
                ["/bin/zsh", "-f", str(root / "bin/lint")],
                check=False,
                env=env,
                capture_output=True,
                text=True,
            )
            assert_that(result.returncode, equal_to(status), str(result.stderr))
            if status:
                assert_that("new-tools.toml", is_in(result.stderr))
                assert_that("npm:example", is_in(result.stderr))

    def test_lint_rejects_reverse_dependency(self) -> None:
        """The default lint command checks newly created production modules."""
        root, env = self.lint_fixture()
        (root / "lib/example.py").write_text("import bin.dotfiles")
        result = run_process(
            ["/bin/zsh", "-f", str(root / "bin/lint")],
            check=False,
            env=env,
            capture_output=True,
            text=True,
        )
        assert_that(result.returncode, equal_to(1))
        assert_that("lib/example.py:1:", is_in(result.stderr))

    def test_editorconfig_skips_deleted_paths(self) -> None:
        """Keep multiline names intact and propagate Git and checker failures."""
        root, env = self.lint_fixture()
        toolbin = root / "toolbin"
        (root / "directory").mkdir()
        tracked = "tracked file\nname.txt"
        (root / tracked).write_text("fixture\n")
        (root / "file-link").symlink_to(tracked)
        (root / "dir-link").symlink_to("directory")
        (root / "broken-link").symlink_to("deleted.txt")
        git = toolbin / "git"
        git.write_text(
            "#!/bin/sh\n"
            '[ "$*" = "ls-files -z" ] || exit 98\n'
            "printf '%s\\0' 'deleted.txt' 'directory' 'tracked file\nname.txt'\n"
            "printf '%s\\0' dir-link file-link broken-link\n"
            'exit "${GIT_STATUS:-0}"\n',
        )
        git.chmod(0o755)
        (toolbin / "editorconfig-checker").write_text(
            "#!/bin/sh\n"
            "shift 3\n"
            '[ "$#" = 2 ] && [ "$1" = "tracked file\nname.txt" ] || exit 97\n'
            '[ "$2" = file-link ] || exit 97\n'
            "echo checked\n"
            'exit "${CHECK_STATUS:-0}"\n',
        )
        for failure in ("", "CHECK_STATUS", "GIT_STATUS"):
            result = run_process(
                ["/bin/zsh", "-f", str(root / "bin/lint")],
                check=False,
                env=env | ({failure: "1"} if failure else {}),
                capture_output=True,
                text=True,
            )
            assert_that(
                result.returncode == 0,
                equal_to(not failure),
                result.stderr,
            )
            if not failure:
                assert_that("checked", is_in(result.stdout))

    def test_editorconfig_explicit_missing_file(self) -> None:
        """Forward an explicit missing path and preserve the checker status."""
        root, env = self.lint_fixture()
        (root / "toolbin/editorconfig-checker").write_text(
            "#!/bin/sh\n"
            "shift 3\n"
            '[ "$#" = 1 ] && [ "$1" = deleted.txt ] || exit 97\n'
            "exit 42\n",
        )
        result = run_process(
            ["/bin/zsh", "-f", str(root / "bin/lint"), "--editorconfig", "deleted.txt"],
            check=False,
            env=env,
            capture_output=True,
            text=True,
        )
        assert_that(result.returncode, equal_to(42), result.stderr)


if __name__ == "__main__":
    unittest.main()

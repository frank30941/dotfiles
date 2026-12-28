# Copyright (c) 2026 frank30941
"""Resolve synthetic installations with mise; never execute a CLI or external hook."""

import runpy
import sys
import tempfile
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]
MISE = Path("/opt/homebrew/bin/mise")


@pytest.mark.skipif(
    not MISE.is_file(),
    reason="requires the existing Homebrew mise resolver",
)
def test_default_providers_and_project_overrides() -> None:
    """Verify default providers and project overrides."""
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        data = home / "data"
        source = home / ".dotfiles/config/mise"
        source.mkdir(parents=True)
        for name in ("config.toml", "development-tools.toml"):
            (source / name).write_bytes((ROOT / "config/mise" / name).read_bytes())
        config = home / ".config/mise/config.toml"
        config.parent.mkdir(parents=True)
        config.symlink_to(source / "config.toml")
        node_version = "24.24.0"
        project_node_version = "22.23.0"
        node_commands = ("node", "npm", "npx")
        for tool, version, commands in (
            ("node", node_version, (*node_commands, "corepack")),
            ("node", project_node_version, node_commands),
            ("pnpm", "12.31.0", ("pnpm", "pnpx")),
            ("pnpm", "10.34.9", ("pnpm", "pnpx")),
            (
                "npm-corepack",
                "0.37.0",
                ("corepack", "pnpm", "pnpx", "yarn", "yarnpkg"),
            ),
            ("npm-adr", "1.5.2", ("adr",)),
            ("npm-adr", "1.5.1", ("adr",)),
        ):
            for name in commands:
                entry = data / "installs" / tool / version / "bin" / name
                entry.parent.mkdir(parents=True, exist_ok=True)
                entry.write_text("#!/bin/sh\nexit 99\n")
                entry.chmod(0o700)
        env = {
            "HOME": tmp,
            "PATH": "/usr/bin:/bin",
            "MISE_DATA_DIR": str(data),
            "MISE_GLOBAL_CONFIG_FILE": str(config),
            "MISE_SYSTEM_CONFIG_FILE": str(home / "empty.toml"),
            "MISE_CONFIG_DIR": str(home / "config"),
            "MISE_CACHE_DIR": str(home / "cache"),
            "MISE_STATE_DIR": str(home / "state"),
            "MISE_NO_HOOKS": "1",
            "MISE_NO_ENV": "1",
            "MISE_OFFLINE": "1",
            "MISE_AUTO_INSTALL": "0",
            "MISE_TRUSTED_CONFIG_PATHS": tmp,
            "MISE_DISABLE_TOOLS": "yarn",
        }

        def resolve(name: str, directory: Path) -> Path:
            result = run_process(
                [str(MISE), "which", name],
                check=False,
                cwd=directory,
                env=env,
                text=True,
                capture_output=True,
            )
            assert_that(result.returncode, equal_to(0), str(result.stderr))
            return Path(result.stdout.strip())

        for name in ("pnpm", "pnpx"):
            assert_that(
                resolve(name, home),
                equal_to(data / "installs/pnpm/12.31.0/bin" / name),
            )
        for name in ("yarn", "yarnpkg"):
            assert_that(
                resolve(name, home),
                equal_to(data / "installs/npm-corepack/0.37.0/bin" / name),
            )
        for name in (*node_commands, "corepack"):
            assert_that(
                resolve(name, home),
                equal_to(data / "installs/node" / node_version / "bin" / name),
            )
        assert_that(
            resolve("adr", home),
            equal_to(data / "installs/npm-adr/1.5.2/bin/adr"),
        )
        project = home / "project"
        project.mkdir()
        (project / "mise.toml").write_text(
            f'[tools]\n"npm:adr"="1.5.1"\nnode="{project_node_version}"\n',
        )
        assert_that(
            resolve("adr", project),
            equal_to(data / "installs/npm-adr/1.5.1/bin/adr"),
        )
        assert_that(
            resolve("pnpm", project),
            equal_to(data / "installs/pnpm/12.31.0/bin/pnpm"),
        )
        (project / "mise.toml").write_text(
            f'[tools]\n"npm:adr"="1.5.1"\nnode="{project_node_version}"\npnpm="10.34.9"\n',
        )
        assert_that(
            resolve("pnpm", project),
            equal_to(data / "installs/pnpm/10.34.9/bin/pnpm"),
        )
        for name in node_commands:
            assert_that(
                resolve(name, project),
                equal_to(data / "installs/node" / project_node_version / "bin" / name),
            )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))

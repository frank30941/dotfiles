# Copyright (c) 2026 frank30941
"""Check isolated updater command policy without executing Git or model tools."""

import json
import os
import runpy
import subprocess
import tomllib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to

ROOT = Path(__file__).resolve().parents[2]
validate_command = runpy.run_path(str(ROOT / "lib/gitnexus/commands.py"))[
    "validate_command"
]
HOME = Path("/synthetic/home")
WORK = str(HOME / ".local/share/indexes/demo")
TOOLS = tomllib.loads((ROOT / "config/mise/development-tools.toml").read_text())[
    "tools"
]
VERSION = TOOLS["npm:gitnexus"]
NEXUS = str(
    HOME
    / ".local/share/mise/installs/npm-gitnexus"
    / VERSION
    / "node_modules/.bin/gitnexus",
)
ANALYZE = ["--index-only", "--workers", "4", "--name", "demo", WORK]
SHA = "af38" * 10
SCORE = (
    "CALL QUERY_FTS_INDEX('File','file_fts','bazel') "
    "RETURN node.name AS name,score ORDER BY score DESC LIMIT 10"
)


def reject(argv: list[str], *, scheduled: bool = False) -> None:
    """Require a constant diagnostic that never contains the supplied arguments."""
    with pytest.raises(ValueError, match=r"^Invalid GitNexus command$"):
        validate_command(argv, scheduled=scheduled)


@pytest.mark.parametrize("entry", ["scheduled", "update"])
def test_git_vectors(entry: str) -> None:
    """Keep the Git safety settings independent from the implementation."""
    prefix = [
        "/usr/bin/git",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "filter.lfs.process=",
        "-c",
        "filter.lfs.smudge=",
        "-c",
        "filter.lfs.clean=",
        "-c",
        "filter.lfs.required=false",
    ]
    scheduled = entry == "scheduled"
    for args in (
        ["remote", "get-url", "origin"],
        ["rev-parse", "--abbrev-ref", "HEAD"],
        ["rev-parse", "HEAD"],
        ["rev-parse", "refs/remotes/origin/main"],
        ["status", "--porcelain=v1"],
        ["ls-remote", "--exit-code", "origin", "refs/heads/main"],
        [
            "fetch",
            "--depth=1",
            "--no-tags",
            "--no-recurse-submodules",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ],
        ["checkout", "--detach", SHA],
        ["cat-file", "-e", f"{SHA}:.gitnexusrc"],
    ):
        validate_command(prefix + args, scheduled=scheduled)
        reject([*prefix, *args, "--extra"], scheduled=scheduled)
    for index in range(len(prefix)):
        changed = prefix.copy()
        changed[index] = "unexpected"
        reject([*changed, "rev-parse", "HEAD"], scheduled=scheduled)
    for args in (
        ["-c", "extra=true", "status", "--porcelain=v1"],
        ["checkout", "--detach", SHA[:-1]],
        ["checkout", "--detach", "main"],
        ["cat-file", "-e", f"{SHA}:.git/config"],
        ["fetch", "origin"],
        ["push", "origin", "main"],
    ):
        reject(prefix + args, scheduled=scheduled)


@pytest.mark.parametrize("scheduled", [False, True])
def test_allowed_commands(*, scheduled: bool) -> None:
    """Allow only the analysis mode and queries used by each updater."""
    with patch.object(Path, "home", return_value=HOME):
        validate_command(
            ["/usr/sbin/scutil", "--get", "LocalHostName"],
            scheduled=scheduled,
        )
        routine = ["analyze", *ANALYZE]
        forced = ["analyze", "--force", *ANALYZE]
        reject([NEXUS, *(routine if scheduled else forced)], scheduled=scheduled)
        count = "MATCH (n:File) RETURN count(n) AS maintenance_file_count"
        for args in (
            ["--version"],
            ["cypher", "-r", "demo", count],
            forced if scheduled else routine,
        ):
            validate_command([NEXUS, *args], scheduled=scheduled)
            reject([NEXUS, *args, "--extra"], scheduled=scheduled)
        reject(
            [NEXUS, "cypher", "-r", "demo", count + " RETURN 1"],
            scheduled=scheduled,
        )


def test_scheduled_search() -> None:
    """Keep full-text search checks exclusive to the scheduled updater."""
    indexes = "CALL SHOW_INDEXES() RETURN table_name,index_name,extension_loaded"
    with patch.object(Path, "home", return_value=HOME):
        for args in (
            ["query", "-r", "demo", "-l", "3", "bazel"],
            ["cypher", "-r", "demo", indexes],
            ["cypher", "-r", "demo", SCORE],
        ):
            reject([NEXUS, *args])
            validate_command([NEXUS, *args], scheduled=True)
            reject([NEXUS, *args, "--extra"], scheduled=True)
        for query in (indexes, SCORE):
            reject([NEXUS, "cypher", "-r", "demo", query + " RETURN 1"], scheduled=True)


@pytest.mark.parametrize("scheduled", [False, True])
def test_reject_other_commands(*, scheduled: bool) -> None:
    """Reject other executables, modes, aliases and mismatched checkout paths."""
    with patch.object(Path, "home", return_value=HOME):
        for argv in (
            [],
            ["/usr/sbin/scutil", "--get", "HostName"],
            ["/usr/bin/git", "rev-parse", "HEAD"],
            ["gitnexus", "--version"],
            [NEXUS.replace(VERSION, VERSION + ".other"), "--version"],
            [NEXUS, "cypher", "-r", "--extra", SCORE],
            [NEXUS, "query", "-r", "demo", "-l", "4", "bazel"],
            [NEXUS, "analyze", "--extra", *ANALYZE],
        ):
            reject(argv, scheduled=scheduled)
        for path in (
            WORK + "/sub",
            WORK + "/../demo",
            WORK.replace("indexes", ".."),
            WORK.replace("demo", "other"),
            WORK.replace("indexes", "nested/path"),
            WORK.replace("home", "other"),
        ):
            flags = ["--force"] if scheduled else []
            reject([NEXUS, "analyze", *flags, *ANALYZE[:-1], path], scheduled=scheduled)


@pytest.mark.parametrize(
    ("entry", "keyword"),
    [("update", "bazel"), ("scheduled", "bazel"), ("scheduled", "missing")],
)
def test_runner_policy(entry: str, keyword: str, tmp_path: Path) -> None:
    """Drive both entry points with synthetic settings and no real processes."""
    root = tmp_path.resolve()
    local = SimpleNamespace(
        load_settings=lambda mode: ("demo", "fixture", mode),
        load_runtime=lambda: SimpleNamespace(
            storage="indexes",
            timezone=None,
            allows=lambda _now: True,
        ),
    )
    run_path = runpy.run_path

    def load(path: str) -> dict:
        if Path(path) == ROOT / "lib/gitnexus/local.py":
            return vars(local)
        return run_path(path)

    with (
        patch("runpy.run_path", side_effect=load),
        patch.dict(os.environ, {"HOME": str(root)}, clear=True),
        patch("os.umask"),
        patch("subprocess.run") as run,
    ):
        config = runpy.run_path(str(ROOT / f"bin/gitnexus-main-{entry}.py"))
        updater = config["updater"]
        run.assert_not_called()
        query = [str(updater.nexus), "query", "-r", "demo", "-l", "3", "bazel"]
        scheduled = entry == "scheduled"
        if scheduled:
            updater.runner.run_process(query)
            run.assert_called_once_with(query, check=False, shell=False)
            run.reset_mock()
        else:
            with pytest.raises(ValueError, match=r"^Invalid GitNexus command$"):
                updater.runner.run_process(query)
            run.assert_not_called()
        _exercise_update(updater, run, entry, keyword)


def _search_steps(nexus: Path, keyword: str) -> list[tuple[str, str]]:
    schema = (
        nexus.parent.parent
        / ".mise/gitnexus@fixture/node_modules/gitnexus/dist/core/search/fts-schema.js"
    )
    schema.parent.mkdir(parents=True)
    indexes = [f"{letter}_fts" for letter in "abcdefghijklmnopqrstuv"]
    schema.write_text(
        "\n".join(f"table: 'File', indexName: '{name}'" for name in indexes),
    )
    catalog = "header\n---\n" + "\n".join(f"|File|{name}|true|" for name in indexes)
    return [
        ("cypher", json.dumps({"row_count": len(indexes), "markdown": catalog})),
        ("cypher", json.dumps({"row_count": 1, "markdown": "header\n---\n|bazel|1|"})),
        ("query", json.dumps({"definitions": [{"id": keyword}]})),
    ]


def _exercise_update(updater: object, run: object, entry: str, keyword: str) -> None:
    (updater.work / ".git").mkdir(parents=True)
    updater.state.mkdir(parents=True)
    updater.registry.parent.mkdir()
    updater.registry.write_text('[{"name":"demo"}]')
    count = json.dumps(
        {"markdown": "| maintenance_file_count |\n---\n| 2 |", "row_count": 1},
    )
    # Ordered external calls and their synthetic responses, including the
    # expected "missing .gitnexusrc" response before checkout.
    steps = [
        ("--get", entry),
        ("remote", "fixture"),
        ("rev-parse", "HEAD"),
        ("status", ""),
        ("--version", VERSION),
        ("rev-parse", "0" * 40),
        ("ls-remote", SHA + " refs/heads/main"),
        ("fetch", ""),
        ("rev-parse", SHA),
        ("cat-file", None),
        ("checkout", ""),
        ("status", ""),
        ("analyze", ""),
        ("rev-parse", SHA),
        ("status", ""),
        ("cypher", count),
    ]
    scheduled = entry == "scheduled"
    if scheduled:
        steps.extend(_search_steps(updater.nexus, keyword))
    run.side_effect = [
        subprocess.CompletedProcess([], 0, stdout=out, stderr="")
        if out is not None
        else subprocess.CompletedProcess([], 128, stderr=b"does not exist")
        for _, out in steps
    ]
    with (
        patch("shutil.disk_usage", return_value=SimpleNamespace(free=20_000_000_000)),
        patch.object(
            updater,
            "index_metadata",
            return_value={"stats": {"nodes": 3, "files": 2}},
        ),
    ):
        assert_that(updater.main(), equal_to(int(keyword == "missing")))
    commands = [call.args[0] for call in run.call_args_list]
    for argv, (action, _) in zip(commands, steps, strict=True):
        if action not in argv:
            pytest.fail(f"Expected {action} in update sequence")
    (analyze,) = (argv for argv in commands if "analyze" in argv)
    assert_that("--force" in analyze, equal_to(scheduled))
    (result,) = updater.state.glob("*/result.json")
    summary = json.loads(result.read_text())
    blocked = updater.state / "blocked.json"
    if keyword == "missing":
        assert_that(summary["status"], equal_to("failed"))
        assert_that(summary["phase"], equal_to("verify"))
        assert_that(summary["reason"], equal_to("CLI keyword result absent"))
        assert_that(json.loads(blocked.read_text()), equal_to(summary))
        return
    assert_that(blocked.exists(), equal_to(obj=False))
    assert_that(summary["status"], equal_to("success_updated"))
    assert_that("fts_indexes" in summary, equal_to(scheduled))


def test_fts_schema_requires_one_match(tmp_path: Path) -> None:
    """Resolve the reviewed FTS layout without starting GitNexus."""
    runtime = runpy.run_path(str(ROOT / "lib/gitnexus/runtime.py"))
    locate = runtime["fts_schema"]
    nexus = tmp_path / "node_modules/.bin/gitnexus"
    with pytest.raises(ValueError, match="ambiguous FTS schema"):
        locate(nexus)
    _search_steps(nexus, "fixture")
    schema = locate(nexus)
    assert_that(schema.name, equal_to("fts-schema.js"))
    schema.unlink()
    schema.mkdir()
    with pytest.raises(ValueError, match="ambiguous FTS schema"):
        locate(nexus)
    schema.rmdir()
    schema.touch()
    other = Path(str(schema).replace("gitnexus@fixture", "gitnexus@other"))
    other.parent.mkdir(parents=True)
    other.touch()
    with pytest.raises(ValueError, match="ambiguous FTS schema"):
        locate(nexus)

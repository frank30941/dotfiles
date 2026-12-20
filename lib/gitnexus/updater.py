# Copyright (c) 2026 frank30941
"""Refresh only the isolated GitNexus main checkout."""

import fcntl
import json
import math
import os
import re
import runpy
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import TextIO

local = runpy.run_path(str(Path(__file__).with_name("local.py")))
load_runtime = local["load_runtime"]
load_settings = local["load_settings"]

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "lib/checked_process.py"),
)
commands = runpy.run_path(str(Path(__file__).with_name("commands.py")))
GIT = commands["GIT_PREFIX"]
NODE_BIN = ".local/share/mise/installs/node/24.24.0/bin"
FTS_INDEX_COUNT = 22
COUNT_RESULT_LINES = 3
MIN_FREE_BYTES = 15_000_000_000
GIT_FATAL_EXIT = 128


def require(condition: object, reason: str) -> None:
    """Abort verification when an invariant fails."""
    if not condition:
        raise ValueError(reason)


def local_json(path: Path) -> dict | list:
    """Decode a local JSON document."""
    return json.loads(path.read_text())


class Updater:
    """Keep the host restrictions and command policy bound to one update mode."""

    def __init__(self, *, scheduled: bool) -> None:
        """Load the selected local configuration only when an entry point starts."""
        self.scheduled = scheduled
        self.runner = process_api["scheduled_nexus" if scheduled else "nexus"]
        home = Path.home()
        self.alias, self.remote, self.expected_host = load_settings(
            "scheduled" if scheduled else "update",
        )
        self.runtime = load_runtime()
        self.work = home / ".local/share" / self.runtime.storage / self.alias
        self.index = self.work / ".gitnexus"
        self.state = home / ".local/state" / self.runtime.storage
        self.registry = home / ".gitnexus/registry.json"
        node = home / NODE_BIN
        self.nexus = home / commands["NEXUS_PATH"]
        self.env = {
            k: os.environ[k]
            for k in ("HOME", "USER", "LOGNAME", "TMPDIR", "SSH_AUTH_SOCK")
            if k in os.environ
        }
        self.env.update(
            PATH=f"{node}:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin",
            GIT_TERMINAL_PROMPT="0",
            GIT_LFS_SKIP_SMUDGE="1",
            GIT_OPTIONAL_LOCKS="0",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_SSH_COMMAND=(
                "/usr/bin/ssh -oBatchMode=yes -oStrictHostKeyChecking=yes "
                "-oForwardAgent=no"
            ),
            GITNEXUS_STORAGE_PATH=str(self.index),
            GITNEXUS_LBUG_EXTENSION_INSTALL="load-only",
        )

    def git(self, *args: str | Path, timeout: int = 60) -> str:
        """Run Git and return its captured output."""
        return self.runner.check_output(
            [*GIT, *args],
            cwd=self.work,
            env=self.env,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        ).strip()

    def snapshot(self) -> list[dict]:
        """Record unrelated registry entries before updating the index."""
        entries = local_json(self.registry)
        other = [entry for entry in entries if entry["name"] != self.alias]
        require(
            len(entries) - len(other) == 1,
            "isolated registration missing or ambiguous",
        )
        return other

    def index_metadata(self, sha: str) -> dict:
        """Check index metadata against the requested revision."""
        require(
            self.index.is_dir()
            and not self.index.is_symlink()
            and not (self.index / "meta.json").is_symlink(),
            "invalid index path",
        )
        meta = local_json(self.index / "meta.json")
        require(
            meta.get("lastCommit") == sha and not meta.get("incrementalInProgress"),
            "checkout and index differ or index incomplete",
        )
        require(
            Path(meta["repoPath"]) == self.work
            and Path(meta["storagePath"]) == self.index,
            "index paths invalid",
        )
        require(meta.get("stats", {}).get("nodes", 0) > 0, "index has no nodes")
        vals = [e for e in local_json(self.registry) if e["name"] == self.alias]
        require(
            len(vals) == 1
            and Path(vals[0]["path"]) == self.work
            and Path(vals[0]["storagePath"]) == self.index,
            "registry mapping invalid",
        )
        return meta

    def verify_fts(self, log: TextIO) -> int:
        """Require all installed FTS definitions and a positive keyword retrieval."""
        schema = list(
            (self.nexus.parent.parent / ".mise").glob(
                "gitnexus@*/node_modules/gitnexus/dist/core/search/fts-schema.js",
            ),
        )
        require(len(schema) == 1, "ambiguous FTS schema")
        expected = set(
            re.findall(
                r"table: '([A-Za-z]+)', indexName: '([a-z_]+)'",
                schema[0].read_text(),
            ),
        )
        require(len(expected) == FTS_INDEX_COUNT, "unknown FTS schema")

        def run(*args: object) -> dict:
            x = self.runner.run_process(
                [self.nexus, *args],
                cwd=self.work,
                env=self.env,
                check=True,
                capture_output=True,
                text=True,
                timeout=75,
            )
            if x.stderr:
                log.write(x.stderr)
            require(
                not re.search(
                    r"keyword search degraded|FTS keyword "
                    r"search failed|FTS extension failed|"
                    r"FTS indexes missing|FTS is "
                    r"disabled|full-text/BM25 search is disabled",
                    x.stdout + x.stderr,
                    re.IGNORECASE,
                ),
                "keyword search degraded",
            )
            data = json.loads(x.stdout[x.stdout.index("{") :])
            require(not data.get("error"), "GitNexus returned a query error")
            return data

        def rows(sql: str) -> list:
            data = run("cypher", "-r", self.alias, sql)
            result = [
                tuple(v.strip() for v in row.strip("|").split("|"))
                for row in data["markdown"].splitlines()[2:]
            ]
            require(len(result) == data["row_count"], "incomplete FTS query rows")
            return result

        installed = {
            (t, j)
            for t, j, loaded in rows(commands["INDEX_QUERY"])
            if loaded == "true" and j.endswith("_fts")
        }
        require(
            installed == expected,
            "unexpected FTS catalog: " + str(sorted(expected - installed)),
        )
        scored = rows(commands["SCORE_QUERY"])
        require(
            any(
                "bazel" in name.casefold()
                and math.isfinite(float(score))
                and float(score) > 0
                for name, score in scored
            ),
            "FTS scoring absent",
        )
        q = run("query", "-r", self.alias, "-l", "3", "bazel")
        require(
            any(
                "bazel" in (x.get("id", "") + " " + x.get("filePath", "")).casefold()
                for x in q.get("definitions", [])
            ),
            "CLI keyword result absent",
        )
        return len(installed)

    def verify(self, sha: str, protected: list[dict], log: TextIO) -> dict:
        """Check the resulting index against the protected registry entries."""
        meta = self.index_metadata(sha)
        require(
            self.git("rev-parse", "HEAD") == sha
            and not self.git("status", "--porcelain=v1"),
            "isolated checkout changed or dirty",
        )
        require(self.snapshot() == protected, "another registry entry changed")
        result = self.runner.check_output(
            [
                self.nexus,
                "cypher",
                "-r",
                self.alias,
                commands["COUNT_QUERY"],
            ],
            cwd=self.work,
            env=self.env,
            stderr=log,
            text=True,
            timeout=75,
        )
        data = json.loads(result)
        lines = data.get("markdown", "").splitlines()
        require(
            data.get("row_count") == 1
            and len(lines) == COUNT_RESULT_LINES
            and lines[0].strip() == "| maintenance_file_count |",
            "graph query did not return a single count row",
        )
        m = re.fullmatch(r"\| ([0-9]+) \|", lines[-1].strip())
        require(
            m is not None and int(m[1]) == meta["stats"]["files"] > 0,
            "graph file count did not match metadata",
        )
        summary = {
            "sha": sha,
            "nodes": meta["stats"]["nodes"],
            "verified_files": int(m[1]),
        }
        if self.scheduled:
            summary["fts_indexes"] = self.verify_fts(log)
        return summary

    def _preflight(self) -> tuple[str, list[dict]]:
        require(
            self.work.resolve() == self.work
            and (self.work / ".git").is_dir()
            and not (self.work / ".git").is_symlink(),
            "not the isolated clone",
        )
        require(
            not (self.work / ".gitnexusrc").exists(),
            "unexpected GitNexus project config",
        )
        require(
            self.git("remote", "get-url", "origin") == self.remote,
            "unexpected origin",
        )
        require(
            self.git("rev-parse", "--abbrev-ref", "HEAD") in ("HEAD", "main")
            and not self.git("status", "--porcelain=v1"),
            "unexpected branch or dirty checkout",
        )
        require(
            shutil.disk_usage(self.work).free > MIN_FREE_BYTES,
            "insufficient disk space",
        )
        require(
            self.runner.check_output(
                [self.nexus, "--version"],
                cwd=self.work,
                env=self.env,
                text=True,
                timeout=15,
            ).strip()
            == commands["VERSION"],
            "unexpected GitNexus version",
        )
        sha = self.git("rev-parse", "HEAD")
        self.index_metadata(sha)
        protected = self.snapshot()
        return sha, protected

    def main(self) -> int:
        """Run the command with the supplied arguments."""
        os.umask(0o077)
        host = self.runner.check_output(
            ["/usr/sbin/scutil", "--get", "LocalHostName"],
            text=True,
        ).strip()
        require(host == self.expected_host, "wrong computer")
        now = datetime.now(self.runtime.timezone)
        if not self.runtime.allows(now):
            sys.stdout.write(json.dumps({"status": "outside_window"}) + "\n")
            return 0
        require(
            self.state.is_dir() and self.state.resolve() == self.state,
            "invalid state path",
        )
        with (self.state / "run.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                sys.stdout.write(json.dumps({"status": "busy"}) + "\n")
                return 0
            if (self.state / "blocked.json").exists():
                sys.stdout.write(
                    json.dumps({"status": "previous_failure_unresolved"}) + "\n",
                )
                return 2
            path = self.state / now.strftime("%Y%m%dT%H%M%S%f")
            path.mkdir(mode=0o700)
            result = {"checked_at": now.isoformat()}
            phase = "preflight"
            with (path / "run.log").open("x") as log:
                try:
                    sha, protected = self._preflight()
                    phase = "remote"
                    ref = self.git(
                        "ls-remote",
                        "--exit-code",
                        "origin",
                        "refs/heads/main",
                    )
                    target, label = ref.split()
                    require(
                        label == "refs/heads/main"
                        and re.fullmatch(r"[0-9a-f]{40}", target),
                        "unexpected main reference",
                    )
                    if target != sha:
                        phase = "fetch"
                        self.git(
                            "fetch",
                            "--depth=1",
                            "--no-tags",
                            "--no-recurse-submodules",
                            "origin",
                            "+refs/heads/main:refs/remotes/origin/main",
                            timeout=240,
                        )
                        require(
                            self.git("rev-parse", "refs/remotes/origin/main") == target,
                            "main changed during fetch; checkout untouched",
                        )
                        rc = self.runner.run_process(
                            [*GIT, "cat-file", "-e", f"{target}:.gitnexusrc"],
                            cwd=self.work,
                            env=self.env,
                            capture_output=True,
                            check=False,
                        )
                        require(
                            rc.returncode == GIT_FATAL_EXIT
                            and "does not exist" in rc.stderr.decode(errors="replace"),
                            "cannot establish target has no GitNexus project config",
                        )
                        phase = "checkout"
                        self.git("checkout", "--detach", target, timeout=120)
                        require(
                            not self.git("status", "--porcelain=v1"),
                            "new checkout is not clean",
                        )
                        phase = "index"
                        self.runner.run_process(
                            [
                                self.nexus,
                                "analyze",
                                *(["--force"] if self.scheduled else []),
                                "--index-only",
                                "--workers",
                                "4",
                                "--name",
                                self.alias,
                                self.work,
                            ],
                            cwd=self.work,
                            env=self.env,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            check=True,
                            timeout=720,
                        )
                    phase = "verify"
                    result.update(self.verify(target, protected, log))
                    result["status"] = (
                        "success_updated" if target != sha else "success_verified"
                    )
                except (
                    ValueError,
                    KeyError,
                    OSError,
                    subprocess.SubprocessError,
                ) as err:
                    result.update(
                        status="failed",
                        phase=phase,
                        error=type(err).__name__,
                    )
                    if isinstance(err, ValueError) and not isinstance(
                        err,
                        json.JSONDecodeError,
                    ):
                        result["reason"] = str(err)
                    if phase in ("checkout", "index", "verify", "preflight"):
                        (self.state / "blocked.json").write_text(
                            json.dumps(result) + "\n",
                        )
                (path / "result.json").write_text(json.dumps(result) + "\n")
            sys.stdout.write(json.dumps(result) + "\n")
            return 0 if result["status"].startswith("success_") else 1

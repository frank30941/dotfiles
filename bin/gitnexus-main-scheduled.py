#!/opt/homebrew/bin/python3
"""Refresh only the isolated GitNexus main checkout."""
import fcntl
import json
import math
import os
from datetime import datetime
from pathlib import Path
import re
import shutil
import subprocess

from gitnexus_local import load_runtime, load_settings

HOME = Path.home()
ALIAS, REMOTE, EXPECTED_HOST = load_settings("scheduled")
RUNTIME = load_runtime()
WORK = HOME / ".local/share" / RUNTIME.storage / ALIAS
INDEX = WORK / ".gitnexus"
STATE = HOME / ".local/state" / RUNTIME.storage
REGISTRY = HOME / ".gitnexus/registry.json"
MISE = HOME / ".local/share/mise/installs"
NODE = MISE / "node/24.22.3/bin"
NEXUS = MISE / "npm-gitnexus/1.6.12/node_modules/.bin/gitnexus"
GIT = ["/usr/bin/git", "-c", "core.hooksPath=/dev/null",
       "-c", "filter.lfs.process=", "-c", "filter.lfs.smudge=",
       "-c", "filter.lfs.clean=", "-c", "filter.lfs.required=false"]
ENV = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "TMPDIR", "SSH_AUTH_SOCK")
       if k in os.environ}
ENV.update(PATH=f"{NODE}:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin",
           GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1",
           GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_NOSYSTEM="1",
           GIT_SSH_COMMAND="/usr/bin/ssh -oBatchMode=yes -oStrictHostKeyChecking=yes -oForwardAgent=no",
           GITNEXUS_STORAGE_PATH=str(INDEX), GITNEXUS_LBUG_EXTENSION_INSTALL="load-only")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def local_json(path):
    return json.loads(path.read_text())


def git(*args, timeout=60):
    return subprocess.check_output([*GIT, *args], cwd=WORK, env=ENV,
                                   stderr=subprocess.PIPE, text=True, timeout=timeout).strip()


def snapshot():
    other = [entry for entry in local_json(REGISTRY) if entry["name"] != ALIAS]
    require(sum(entry["name"] == ALIAS for entry in local_json(REGISTRY)) == 1,
            "isolated registration missing or ambiguous")
    return other


def index_metadata(sha):
    require(INDEX.is_dir() and not INDEX.is_symlink() and not (INDEX / "meta.json").is_symlink(),
            "invalid index path")
    meta = local_json(INDEX / "meta.json")
    require(meta.get("lastCommit") == sha and not meta.get("incrementalInProgress"),
            "checkout and index differ or index incomplete")
    require(Path(meta["repoPath"]) == WORK and Path(meta["storagePath"]) == INDEX,
            "index paths invalid")
    require(meta.get("stats", {}).get("nodes", 0) > 0, "index has no nodes")
    vals = [e for e in local_json(REGISTRY) if e["name"] == ALIAS]
    require(len(vals) == 1 and Path(vals[0]["path"]) == WORK
            and Path(vals[0]["storagePath"]) == INDEX, "registry mapping invalid")
    return meta


def verify_fts(log):
    """Require all installed FTS definitions and a positive keyword retrieval."""
    schema = list((NEXUS.parent.parent / ".mise").glob(
        "gitnexus@*/node_modules/gitnexus/dist/core/search/fts-schema.js"))
    require(len(schema) == 1, "ambiguous FTS schema")
    expected = set(re.findall(r"table: '([A-Za-z]+)', indexName: '([a-z_]+)'",
                             schema[0].read_text()))
    require(len(expected) == 22, "unknown FTS schema")

    def run(*args):
        x = subprocess.run([NEXUS, *args], cwd=WORK, env=ENV, check=True,
                           capture_output=True, text=True, timeout=75)
        if x.stderr:
            log.write(x.stderr)
        require(not re.search(
            r"keyword search degraded|FTS keyword search failed|FTS extension failed|"
            r"FTS indexes missing|FTS is disabled|full-text/BM25 search is disabled",
            x.stdout + x.stderr, re.I), "keyword search degraded")
        data = json.loads(x.stdout[x.stdout.index("{"):])
        require(not data.get("error"), "GitNexus returned a query error")
        return data

    def rows(sql):
        data = run("cypher", "-r", ALIAS, sql)
        result = [tuple(v.strip() for v in row.strip("|").split("|"))
                  for row in data["markdown"].splitlines()[2:]]
        require(len(result) == data["row_count"], "incomplete FTS query rows")
        return result

    installed = {(t, j) for t, j, loaded in rows(
        "CALL SHOW_INDEXES() RETURN table_name,index_name,extension_loaded")
        if loaded == "true" and j.endswith("_fts")}
    require(installed == expected, "unexpected FTS catalog: "
            + str(sorted(expected - installed)))
    scored = rows("CALL QUERY_FTS_INDEX('File','file_fts','bazel') "
                  "RETURN node.name AS name,score ORDER BY score DESC LIMIT 10")
    require(any("bazel" in name.casefold() and math.isfinite(float(score))
                and float(score) > 0 for name, score in scored), "FTS scoring absent")
    q = run("query", "-r", ALIAS, "-l", "3", "bazel")
    require(any("bazel" in (x.get("id", "") + " " + x.get("filePath", "")).casefold()
                for x in q.get("definitions", [])), "CLI keyword result absent")
    return len(installed)


def verify(sha, protected, log):
    meta = index_metadata(sha)
    require(git("rev-parse", "HEAD") == sha and not git("status", "--porcelain=v1"),
            "isolated checkout changed or dirty")
    require(snapshot() == protected, "another registry entry changed")
    result = subprocess.check_output(
        [NEXUS, "cypher", "-r", ALIAS, "MATCH (n:File) RETURN count(n) AS maintenance_file_count"],
        cwd=WORK, env=ENV, stderr=log, text=True, timeout=75)
    data = json.loads(result)
    lines = data.get("markdown", "").splitlines()
    require(data.get("row_count") == 1 and len(lines) == 3
            and lines[0].strip() == "| maintenance_file_count |",
            "graph query did not return a single count row")
    m = re.fullmatch(r"\| ([0-9]+) \|", lines[-1].strip())
    require(m is not None and int(m[1]) == meta["stats"]["files"] > 0,
            "graph file count did not match metadata")
    return {"sha": sha, "nodes": meta["stats"]["nodes"], "verified_files": int(m[1]),
            "fts_indexes": verify_fts(log)}


def main():
    os.umask(0o077)
    host = subprocess.check_output(["/usr/sbin/scutil", "--get", "LocalHostName"], text=True).strip()
    require(host == EXPECTED_HOST, "wrong computer")
    now = datetime.now(RUNTIME.timezone)
    if not RUNTIME.allows(now):
        print(json.dumps({"status": "outside_window"}))
        return 0
    require(STATE.is_dir() and STATE.resolve() == STATE, "invalid state path")
    with (STATE / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"status": "busy"}))
            return 0
        if (STATE / "blocked.json").exists():
            print(json.dumps({"status": "previous_failure_unresolved"}))
            return 2
        path = STATE / now.strftime("%Y%m%dT%H%M%S%f")
        path.mkdir(mode=0o700)
        result = {"checked_at": now.isoformat()}
        phase = "preflight"
        with (path / "run.log").open("x") as log:
            try:
                require(WORK.resolve() == WORK and (WORK / ".git").is_dir()
                        and not (WORK / ".git").is_symlink(), "not the isolated clone")
                require(not (WORK / ".gitnexusrc").exists(), "unexpected GitNexus project config")
                require(git("remote", "get-url", "origin") == REMOTE, "unexpected origin")
                require(git("rev-parse", "--abbrev-ref", "HEAD") in ("HEAD", "main")
                        and not git("status", "--porcelain=v1"), "unexpected branch or dirty checkout")
                require(shutil.disk_usage(WORK).free > 15_000_000_000, "insufficient disk space")
                require(subprocess.check_output([NEXUS, "--version"], cwd=WORK, env=ENV,
                                                text=True, timeout=15).strip() == "1.6.12",
                        "unexpected GitNexus version")
                sha = git("rev-parse", "HEAD")
                index_metadata(sha)
                protected = snapshot()
                phase = "remote"
                ref = git("ls-remote", "--exit-code", "origin", "refs/heads/main")
                target, label = ref.split()
                require(label == "refs/heads/main" and re.fullmatch(r"[0-9a-f]{40}", target),
                        "unexpected main reference")
                if target != sha:
                    phase = "fetch"
                    git("fetch", "--depth=1", "--no-tags", "--no-recurse-submodules",
                        "origin", "+refs/heads/main:refs/remotes/origin/main", timeout=240)
                    require(git("rev-parse", "refs/remotes/origin/main") == target,
                            "main changed during fetch; checkout untouched")
                    rc = subprocess.run([*GIT, "cat-file", "-e", f"{target}:.gitnexusrc"],
                                        cwd=WORK, env=ENV, capture_output=True, check=False)
                    require(rc.returncode == 128 and "does not exist" in rc.stderr.decode(errors="replace"),
                            "cannot establish target has no GitNexus project config")
                    phase = "checkout"
                    git("checkout", "--detach", target, timeout=120)
                    require(not git("status", "--porcelain=v1"), "new checkout is not clean")
                    phase = "index"
                    subprocess.run([NEXUS, "analyze", "--force", "--index-only", "--workers", "4",
                                    "--name", ALIAS, WORK], cwd=WORK, env=ENV,
                                   stdout=log, stderr=subprocess.STDOUT, check=True, timeout=720)
                phase = "verify"
                result.update(verify(target, protected, log))
                result["status"] = "success_updated" if target != sha else "success_verified"
            except (ValueError, KeyError, OSError, subprocess.SubprocessError) as err:
                result.update(status="failed", phase=phase, error=type(err).__name__)
                if isinstance(err, ValueError) and not isinstance(err, json.JSONDecodeError):
                    result["reason"] = str(err)
                if phase in ("checkout", "index", "verify", "preflight"):
                    (STATE / "blocked.json").write_text(json.dumps(result) + "\n")
            (path / "result.json").write_text(json.dumps(result) + "\n")
        print(json.dumps(result))
        return 0 if result["status"].startswith("success_") else 1


if __name__ == "__main__":
    raise SystemExit(main())

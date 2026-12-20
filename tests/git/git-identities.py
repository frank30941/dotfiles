# Copyright (c) 2026 frank30941
"""Offline identity-routing tests. Creates and removes only temporary test repos."""

import pathlib
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "config/git"


def run(args: list[str], env: dict, *, ok: bool = True) -> subprocess.CompletedProcess:
    """Run the requested operation and return its result."""
    p = run_process(
        ["/usr/bin/git", *map(str, args)],
        check=False,
        env=env,
        text=True,
        capture_output=True,
    )
    if ok and p.returncode:
        raise AssertionError(p.stderr)
    return p


with tempfile.TemporaryDirectory(prefix="git-identity-tests-") as tmp:
    home = pathlib.Path(tmp).resolve()
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / "config"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_TEMPLATE_DIR": "",
    }
    private = home / ".config/dotfiles"
    private.mkdir(parents=True, mode=0o700)
    global_config = home / ".gitconfig"
    unknown = home / "unknown"
    run(["init", "-q", unknown], env)

    def check_identity(args: list[str], name: str, email: str) -> None:
        """Compare the resolved Git identity with the fixture values."""
        for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
            if not (
                run([*args, "var", var], env).stdout.startswith(f"{name} <{email}> ")
            ):
                msg = "Resolved Git identity differs from the fixture"
                raise AssertionError(msg)

    roles = ("personal", "work")
    for role in roles:
        entry = SOURCE / (role + ".conf")
        config = run(["config", "--no-includes", "--file", entry, "--list"], env)
        if config.stdout.splitlines() != [
            "user.useconfigonly=true",
            f"include.path=~/.config/dotfiles/git-{role}.conf",
        ]:
            msg = "Unexpected Git profile settings"
            raise AssertionError(msg)
        # No global safety net. A missing private file must not trigger auto-detection.
        args = ["-C", unknown, "-c", f"include.path={entry}"]
        for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
            if run([*args, "var", var], env, ok=False).returncode == 0:
                msg = "Git inferred an identity without a private profile"
                raise AssertionError(msg)
        name, email = f"Example {role}", f"{role}@example.invalid"
        profile = private / f"git-{role}.conf"
        profile.write_text(f"[user]\nname = {name}\nemail = {email}\n")
        check_identity(args, name, email)

    public = SOURCE / "public.conf"
    if run(
        ["config", "--no-includes", "--file", public, "--list"],
        env,
    ).stdout.splitlines() != [
        "user.useconfigonly=true",
        "user.name=",
        "user.email=",
        "include.path=~/.config/dotfiles/git-public.conf",
    ]:
        msg = "Unexpected public Git profile defaults"
        raise AssertionError(msg)
    global_config.write_text("[user]\nname = Other\nemail = other@example.invalid\n")
    target = home / "public"
    run(["init", "-q", target], env)
    run(["-C", target, "config", "--local", "--add", "include.path", public], env)
    for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if run(["-C", target, "var", var], env, ok=False).returncode == 0:
            msg = "Git accepted an incomplete identity"
            raise AssertionError(msg)
    (private / "git-public.conf").write_text(
        "[user]\nname = ExamplePublic\nemail = 123+example@users.noreply.github.com\n",
    )
    check_identity(
        ["-C", target],
        "ExamplePublic",
        "123+example@users.noreply.github.com",
    )
    check_identity(["-C", unknown], "Other", "other@example.invalid")

    global_config.write_text("[user]\nuseConfigOnly = true\n")
    for role in roles:
        name, email = f"Example {role}", f"{role}@example.invalid"
        repo = home / role
        run(["init", "-q", repo], env)
        # Exact main gitdir plus only linked-worktree metadata below it.
        with global_config.open("a") as f:
            for pattern in [str(repo / ".git"), str(repo / ".git/worktrees") + "/**"]:
                f.write(
                    '[includeIf "gitdir:'
                    + pattern
                    + '"]\npath = '
                    + str(SOURCE / (role + ".conf"))
                    + "\n",
                )
        check_identity(["-C", repo], name, email)
        run(
            [
                "-C",
                repo,
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                "test fixture",
            ],
            env,
        )
        wt = home / (role + "-worktree")
        run(
            [
                "-C",
                repo,
                "-c",
                "core.hooksPath=/dev/null",
                "worktree",
                "add",
                "-q",
                "--detach",
                wt,
            ],
            env,
        )
        check_identity(["-C", wt], name, email)
        nested = repo / "nested"
        run(["init", "-q", nested], env)
        if (
            run(["-C", nested, "var", "GIT_AUTHOR_IDENT"], env, ok=False).returncode
            == 0
        ):
            msg = "Nested checkout inherited an unintended identity"
            raise AssertionError(msg)
        run(
            ["-C", repo, "config", "--local", "user.email", "override@example.invalid"],
            env,
        )
        if (
            run(["-C", repo, "config", "user.email"], env).stdout.strip()
            != "override@example.invalid"
        ):
            msg = "Repository email override was lost"
            raise AssertionError(msg)
    if run(["-C", unknown, "var", "GIT_AUTHOR_IDENT"], env, ok=False).returncode == 0:
        msg = "Git inferred an identity for an unknown checkout"
        raise AssertionError(msg)
    run(
        ["-C", unknown, "config", "--local", "include.path", SOURCE / "personal.conf"],
        env,
    )
    check_identity(["-C", unknown], "Example personal", "personal@example.invalid")

    # OpenSSH expands ~ using the account home. Substitute the temporary path
    # before invoking ssh so this test never loads the real private config.
    ssh_entry = (SOURCE / "ssh-github.conf").read_text()
    if ssh_entry.strip() != "Include ~/.config/dotfiles/ssh-git.conf":
        msg = "Expected a single private SSH include"
        raise AssertionError(msg)
    fixture = private / "ssh-git.conf"
    fixture.write_text(
        "".join(
            f"Host {role}\n  HostName {role}.example.invalid\n  User git\n"
            f"  IdentityFile {role}.key\n  IdentitiesOnly yes\n"
            for role in roles
        ),
    )
    config = home / "ssh.conf"
    config.write_text(f'Include "{fixture}"\n')
    for role in roles:
        output = check_output(
            ["/usr/bin/ssh", "-G", "-F", config, role],
            env=env,
            text=True,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        ).splitlines()
        if f"hostname {role}.example.invalid" not in output:
            msg = "Unexpected SSH host mapping"
            raise AssertionError(msg)
        if not ("user git" in output and "identitiesonly yes" in output):
            msg = "SSH user or identity isolation mismatch"
            raise AssertionError(msg)
        if [line for line in output if line.startswith("identityfile ")] != [
            f"identityfile {role}.key",
        ]:
            msg = "Unexpected SSH identity file selection"
            raise AssertionError(msg)
sys.stdout.write(
    "PASS: Git identities, worktrees, missing profiles, local override, SSH routing\n",
)

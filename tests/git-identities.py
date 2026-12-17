"""Offline identity-routing tests. Creates and removes only temporary test repos."""
import pathlib
import subprocess
import tempfile

SOURCE = pathlib.Path(__file__).resolve().parents[1] / "git"

def run(args, env, ok=True):
    p = subprocess.run(["git", *map(str, args)], env=env, text=True, capture_output=True)
    if ok and p.returncode:
        raise AssertionError(p.stderr)
    return p

with tempfile.TemporaryDirectory(prefix="git-identity-tests-") as tmp:
    home = pathlib.Path(tmp).resolve()
    env = dict(PATH="/usr/bin:/bin", HOME=str(home), XDG_CONFIG_HOME=str(home/"config"),
               GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_TEMPLATE_DIR="")
    private = home/".config/dotfiles"
    private.mkdir(parents=True, mode=0o700)
    global_config = home/".gitconfig"
    unknown = home/"unknown"
    run(["init", "-q", unknown], env)

    def check_identity(args, name, email):
        for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
            assert run([*args, "var", var], env).stdout.startswith(f"{name} <{email}> ")

    roles = ("personal", "work")
    for role in roles:
        entry = SOURCE/(role+".conf")
        config = run(["config", "--no-includes", "--file", entry, "--list"], env)
        assert config.stdout.splitlines() == [
            "user.useconfigonly=true",
            f"include.path=~/.config/dotfiles/git-{role}.conf",
        ]
        # No global safety net. A missing private file must not trigger auto-detection.
        args = ["-C", unknown, "-c", f"include.path={entry}"]
        for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
            assert run([*args, "var", var], env, False).returncode != 0
        name, email = f"Example {role}", f"{role}@example.invalid"
        profile = private/f"git-{role}.conf"
        profile.write_text(f"[user]\nname = {name}\nemail = {email}\n")
        check_identity(args, name, email)

    public = SOURCE/"public.conf"
    assert run(["config", "--no-includes", "--file", public, "--list"], env).stdout.splitlines() == [
        "user.useconfigonly=true", "user.name=", "user.email=",
        "include.path=~/.config/dotfiles/git-public.conf",
    ]
    global_config.write_text("[user]\nname = Other\nemail = other@example.invalid\n")
    target = home/"public"
    run(["init", "-q", target], env)
    run(["-C", target, "config", "--local", "--add", "include.path", public], env)
    for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        assert run(["-C", target, "var", var], env, False).returncode != 0
    (private/"git-public.conf").write_text(
        "[user]\nname = ExamplePublic\nemail = 123+example@users.noreply.github.com\n")
    check_identity(["-C", target], "ExamplePublic", "123+example@users.noreply.github.com")
    check_identity(["-C", unknown], "Other", "other@example.invalid")

    global_config.write_text("[user]\nuseConfigOnly = true\n")
    for role in roles:
        name, email = f"Example {role}", f"{role}@example.invalid"
        repo = home/role
        run(["init", "-q", repo], env)
        # Exact main gitdir plus only linked-worktree metadata below it.
        with global_config.open("a") as f:
            for pattern in [str(repo/".git"), str(repo/".git/worktrees")+"/**"]:
                f.write('[includeIf "gitdir:'+pattern+'"]\npath = '+str(SOURCE/(role+".conf"))+'\n')
        check_identity(["-C", repo], name, email)
        run(["-C", repo, "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "test fixture"], env)
        wt = home/(role+"-worktree")
        run(["-C", repo, "-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "--detach", wt], env)
        check_identity(["-C", wt], name, email)
        nested = repo/"nested"
        run(["init", "-q", nested], env)
        assert run(["-C", nested, "var", "GIT_AUTHOR_IDENT"], env, False).returncode != 0
        run(["-C", repo, "config", "--local", "user.email", "override@example.invalid"], env)
        assert run(["-C", repo, "config", "user.email"], env).stdout.strip() == "override@example.invalid"
    assert run(["-C", unknown, "var", "GIT_AUTHOR_IDENT"], env, False).returncode != 0
    run(["-C", unknown, "config", "--local", "include.path", SOURCE/"personal.conf"], env)
    check_identity(["-C", unknown], "Example personal", "personal@example.invalid")

    # OpenSSH expands ~ using the account home. Substitute the temporary path
    # before invoking ssh so this test never loads the real private config.
    ssh_entry = (SOURCE/"ssh-github.conf").read_text()
    if ssh_entry.strip() != "Include ~/.config/dotfiles/ssh-git.conf":
        raise AssertionError("Expected a single private SSH include")
    fixture = private/"ssh-git.conf"
    fixture.write_text("".join(
        f"Host {role}\n  HostName {role}.example.invalid\n  User git\n"
        f"  IdentityFile {role}.key\n  IdentitiesOnly yes\n" for role in roles
    ))
    config = home/"ssh.conf"
    config.write_text(f'Include "{fixture}"\n')
    for role in roles:
        output = subprocess.check_output(
            ["ssh", "-G", "-F", config, role], env=env, text=True,
            stdin=subprocess.DEVNULL, stderr=subprocess.PIPE,
        ).splitlines()
        assert f"hostname {role}.example.invalid" in output
        assert "user git" in output and "identitiesonly yes" in output
        assert [line for line in output if line.startswith("identityfile ")] == [f"identityfile {role}.key"]
print("PASS: Git identities, worktrees, missing profiles, local override, SSH routing")

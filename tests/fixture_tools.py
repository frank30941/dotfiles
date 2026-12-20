# Copyright (c) 2026 frank30941
"""Non-Python tool calls restricted to controlled integration fixtures."""

import ast
import re
import tempfile
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
HOME_EXPRESSION = "c: { inherit (c.home) username homeDirectory; }"
NIX = "/nix/var/nix/profiles/default/bin/nix"
CODEX = (
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/"
    "CodexCLI.app/Contents/MacOS/codex"
)
MISE_NAMES = {
    "pnpm",
    "pnpx",
    "node",
    "npm",
    "npx",
    "corepack",
    "yarn",
    "yarnpkg",
    "adr",
    "pi",
    "prek",
    "editorconfig-checker",
}


def _temporary(value: str, pattern: str) -> bool:
    tmp = Path(tempfile.gettempdir())
    return any(
        re.fullmatch(f"{re.escape(str(base))}/{pattern}", value)
        for base in (tmp, tmp.resolve())
    )


@cache
def _source(name: str) -> ast.Module:
    """Parse fixture definitions without executing their integration checks."""
    return ast.parse((HERE / f"{name}.py").read_text())


@cache
def _assigned(name: str, variable: str) -> str | tuple[str, ...]:
    for node in ast.walk(_source(name)):
        match node:
            case ast.Assign(targets=[ast.Name(id=target)], value=value) if (
                target == variable
            ):
                return ast.literal_eval(value)
    msg = "Missing fixture assignment"
    raise ValueError(msg)


@cache
def _shell_vectors() -> set[tuple[str, str, str]]:
    vectors = {
        (
            flag,
            _assigned("agents/test_context", "script"),
            str(ROOT / "shell/context.zsh"),
        )
        for flag in ("-fc", "-fic")
    }
    vectors.add(
        (
            "-fc",
            _assigned("gitnexus/test_local_settings", "script"),
            str(ROOT / "nix/modules/zsh/aliases.zsh"),
        ),
    )
    for node in ast.walk(_source("governance/test_supply_chain")):
        match node:
            case ast.List(
                elts=[
                    ast.Constant(value="/bin/zsh"),
                    ast.Constant(value=flag),
                    ast.Constant(value=script),
                    ast.Constant(value="test"),
                    ast.Call(
                        func=ast.Name(id="str"),
                        args=[
                            ast.BinOp(
                                left=ast.Name(id="ROOT"),
                                op=ast.Div(),
                                right=ast.Constant(value=module),
                            ),
                        ],
                    ),
                ],
            ):
                vectors.add((flag, script, str(ROOT / module)))
    return vectors


def _substitution(node: ast.FormattedValue) -> str:
    field = ast.unparse(node.value)
    if field == "ROOT":
        return re.escape(str(ROOT))
    if field == "setup":
        return r"(?:compdef\(\) \{ :; \}|unfunction compdef 2>/dev/null)"
    if field == "name":
        return "(?:uv|pnpm)"
    if field == "int(present)":
        return "[01]"
    if field == "prefix" or "expected" in field:
        return r"[a-zA-Z0-9@./_ :+-]*"
    tmp = Path(tempfile.gettempdir())
    roots = rf"(?:{re.escape(str(tmp))}|{re.escape(str(tmp.resolve()))})"
    temporary = roots + r"/[a-zA-Z0-9@./_ +-]+"
    return _module_pattern(roots) if field == "module" else temporary


def _module_pattern(roots: str) -> str:
    startup = re.escape(str(ROOT / "shell/startup-path.zsh"))
    copied = roots + r"/dotfiles-(?:late-shell|local-modules)-[a-z0-9_]+/[a-z-]+\.zsh"
    return f"(?:{copied}|{startup})"


@cache
def _templates(name: str) -> list[re.Pattern]:
    """Match fixture templates with restricted substitutions."""
    templates = []
    if (HERE / f"{name}.py").is_file():
        for node in ast.walk(_source(name)):
            match node:
                case ast.Assign(
                    targets=[ast.Name(id="script")],
                    value=ast.JoinedStr() as script,
                ):
                    pass
                case ast.Call(
                    func=ast.Attribute(attr="run_shell"),
                    args=[ast.JoinedStr() as script],
                ):
                    pass
                case _:
                    continue
            pattern = "".join(
                re.escape(v.value) if isinstance(v, ast.Constant) else _substitution(v)
                for v in script.values
            )
            templates.append(re.compile(pattern))
    return templates


def _zsh(args: list[str]) -> bool:
    versions = (
        "command -v uv uvx pnpm pnpx; uv --version; uvx --version; pnpm --version"
    )
    match args:
        case ["-f", script]:
            return script == str(ROOT / "bin/cortex-mcp") or _temporary(
                script,
                r"dotfiles-lint-test-[a-z0-9_]+/bin/lint",
            )
        case [flag, script, "test", source]:
            return (flag, script, source) in _shell_vectors()
        case ["-lc" | "-c", script]:
            return script == versions
        case ["-fc", script]:
            return any(t.fullmatch(script) for t in _templates("mise/test_mise_only"))
        case ["-fic", script] if "/../" not in script:
            root = Path.home() / ".dotfiles"
            setup = (
                f"source {root}/shell/zshenv; "
                f"source {root}/shell/mise-interactive.zsh; "
            )
            return script == setup + versions or any(
                t.fullmatch(script)
                for name in (
                    "shell/test_late_shell_path",
                    "mise/test_mise_cli",
                    "shell/test_local_modules_pyenv",
                )
                for t in _templates(name)
            )
        case _:
            return False


def _darwin(args: list[str]) -> bool:
    match args:
        case [
            "eval",
            "--offline",
            "--json",
            "--no-update-lock-file",
            "--no-write-lock-file",
            ref,
            "--apply",
            expr,
        ]:
            path, _, target = ref.partition("#")
            return (
                path.startswith("path:")
                and _temporary(path.removeprefix("path:"), "dotfiles-nix-[a-z0-9_]+")
                and expr
                == {
                    "darwinConfigurations.local.config": _assigned(
                        "nix/darwin",
                        "EXPRESSION",
                    ),
                    "homeConfigurations.local.config": HOME_EXPRESSION,
                }.get(target)
            )
        case _:
            return False


def _prompt(prompt: str, prefix: str) -> bool:
    return prompt in {
        "hello",
        prefix + "fixture-guides",
        prefix + "zh-tw-technical-writing",
    }


def _mise_binary(binary: Path, args: list[str]) -> bool:
    base = Path.home() / ".local/share/mise/installs"
    if not binary.is_relative_to(base):
        return False
    rel = str(binary.relative_to(base))
    if re.fullmatch(r"prek/[0-9.]+/(?:bin/|prek-aarch64-apple-darwin/)?prek", rel):
        return args in (
            ["install", "--hook-type", "pre-commit"],
            ["install", "--hook-type", "commit-msg"],
        )
    if re.fullmatch(r"pnpm/[0-9.]+/(?:bin|node_modules/\.bin)/pnp[mx]", rel):
        return args == ["--version"]
    return (
        bool(
            re.fullmatch(
                r"npm-[a-z@_-]+pi-coding-agent/[0-9.]+/(?:bin|node_modules/\.bin)/pi",
                rel,
            ),
        )
        and args[:-1]
        == [
            "--offline",
            "--no-session",
            "--no-extensions",
            "--no-mcp",
            "--tools",
            "read",
            "--no-prompt-templates",
            "--no-themes",
            "--provider",
            "fixture",
            "--model",
            "gpt-5",
            "-p",
        ]
        and _prompt(args[-1], "/skill:")
    )


def _external(binary: str, args: list[str]) -> bool:
    if binary == "/usr/bin/perl":
        return args == [str(ROOT / "nix/modules/darwin/disk-watch.pl")]
    if binary == CODEX:
        return args[:-1] == [
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
        ] and _prompt(args[-1], "$")
    path = Path(binary)
    if path.parent == ROOT / "bin/mise-cli":
        return path.name in _assigned("mise/test_mise_cli", "NAMES") and args in (
            [],
            ["a b", "", "--version"],
        )
    if _temporary(binary, "pii fixture [a-z0-9_]+/checkout/bin/pre-push"):
        return args in ([], ["origin", "hidden-marker"])
    return _mise_binary(path, args)


def _allowed(binary: str, args: list[str]) -> bool:
    if binary == "/bin/zsh":
        return _zsh(args)
    if binary == NIX:
        return _darwin(args)
    if binary == NIX + "-instantiate":
        return args == [
            "--eval",
            "--strict",
            "--json",
            str(ROOT / "nix/homebrew-manifest.nix"),
        ]
    if binary == "/opt/homebrew/bin/mise":
        return args[:-1] == ["which"] and args[-1] in MISE_NAMES
    if binary == "/usr/bin/ssh":
        return (
            args[:2] == ["-G", "-F"]
            and args[3:] in (["work"], ["personal"])
            and _temporary(args[2], r"git-identity-tests-[a-z0-9_]+/ssh\.conf")
        )
    return _external(binary, args)


def validate_command(argv: list[str]) -> None:
    """Reject vectors outside the reviewed test-only tool calls."""
    if not (
        argv
        and all(isinstance(arg, str) and "\0" not in arg for arg in argv)
        and Path(argv[0]).is_absolute()
        and ".." not in Path(argv[0]).parts
        and _allowed(argv[0], argv[1:])
    ):
        msg = "Unsupported fixture tool command"
        raise ValueError(msg)

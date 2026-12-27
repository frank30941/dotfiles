# Copyright (c) 2026 frank30941
"""Check local code-loading edges without importing the inspected modules."""

import ast
import graphlib
import posixpath
import re
import sys
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

# Direct dependencies only. Use exact bin paths and omit .py for lib modules.
EDGES = {
    "bin/check-bootstrap": "lib/backup_example lib/checked_process",
    "bin/check-cve": "lib/checked_process lib/cve_assessment lib/nix_tracker",
    "bin/check-public-commit": "lib/checked_process lib/public_identity",
    "bin/check-supply-chain": "lib/checked_process lib/tool_versions lib/public_skills",
    "bin/check-tool-versions": "lib/tool_versions",
    "bin/dotfiles": (
        "lib/context lib/bootstrap lib/local_account lib/darwin "
        "lib/agent_checks lib/doctor lib/uv_tools bin/dotfiles-secrets bin/dotfiles-pii"
    ),
    "bin/dotfiles-agent-links": "lib/checked_process",
    "bin/dotfiles-homebrew": "lib/checked_process",
    "bin/dotfiles-pii": (
        "lib/checked_process lib/git_records lib/public_identity "
        "lib/pii/push lib/pii/activity lib/pii/chunks lib/pii/instruction "
        "lib/pii/detect lib/pii/policy"
    ),
    "bin/dotfiles-secrets": "lib/git_records lib/gitleaks",
    "bin/gitnexus-main-update.py": "lib/gitnexus/updater",
    "bin/gitnexus-main-scheduled.py": "lib/gitnexus/updater",
    "bin/pii_semantic_worker.py": "lib/pii/semantic",
    "lib/agent_checks": "lib/checked_process",
    "lib/bootstrap": "lib/checked_process lib/shell_loaders",
    "lib/checked_process": "lib/git_commands lib/tool_commands lib/gitnexus/commands",
    "lib/context": "lib/checked_process lib/mise_paths",
    "lib/nix_tracker": "lib/cve_assessment",
    "lib/darwin": "lib/checked_process lib/local_account",
    "lib/doctor/__init__": "lib/doctor/darwin lib/doctor/mise lib/doctor/paths "
    "lib/doctor/privacy lib/doctor/pyinstaller lib/mise_paths lib/tool_versions",
    "lib/doctor/pyinstaller": "lib/doctor/paths lib/uv_tools",
    "lib/doctor/darwin": "lib/checked_process",
    "lib/doctor/mise": "lib/doctor/packages lib/doctor/paths",
    "lib/doctor/packages": "lib/doctor/paths",
    "lib/doctor/paths": "lib/shell_loaders",
    "lib/doctor/privacy": "lib/pii/policy",
    "lib/git_records": "lib/checked_process",
    "lib/gitnexus/commands": "lib/gitnexus/runtime",
    "lib/gitnexus/updater": (
        "lib/gitnexus/local lib/gitnexus/commands lib/gitnexus/runtime "
        "lib/checked_process"
    ),
    "lib/gitleaks": "lib/checked_process",
    "lib/pii/detect": "lib/gitleaks",
    "lib/pii/push": "lib/public_skills",
}
CORE = {
    "zshenv": {"startup-path.zsh", "context.zsh"},
    "zprofile": {"startup-path.zsh"},
    "startup-path.zsh": {"managed-path.zsh", "mise-path.zsh"},
    "managed-path.zsh": {"mise-path.zsh"},
    "mise-path.zsh": set(),
    "context.zsh": set(),
}
LOCAL = {
    "lib",
    "bin",
    "experiments",
    "tests",
    "integrations",
    "governance",
    "templates",
}


def _imports(node: ast.ImportFrom, source: str) -> Iterator[str]:
    base = (node.module or "").replace(".", "/")
    if node.level:
        parent = PurePosixPath(source).parents[node.level - 1]
        base = str(parent / base)
    if base.split("/")[0] not in LOCAL:
        return
    for alias in node.names:
        if alias.name.startswith("_") or alias.name == "*":
            yield "<private or wildcard import>"
        elif (
            base in LOCAL
            or node.module is None
            or (base == "lib/doctor" and alias.name != "diagnose")
        ):
            yield f"{base}/{alias.name}"
        else:
            yield base


def _path(expr: ast.expr, names: dict[str, str]) -> str:
    """Interpret known path operations without evaluating expressions."""

    def part(value: ast.expr) -> str:
        return _path(value, names)

    match expr:
        case ast.Constant(value=str(value)):
            # Keep symbolic values distinct from literal paths in source code.
            return "?" if "<" in value else value
        case ast.Name(id=name):
            return names.get(name, "?")
        case ast.BinOp(
            left=ast.Constant(value="dotfiles-"),
            op=ast.Add(),
            right=selector,
        ) if part(selector) == "<command>":
            return "<scanner>"
        case ast.BinOp(left=a, op=ast.Div(), right=b):
            return posixpath.join(part(a), part(b))
        case ast.Call(func=ast.Name(id="str" | "Path" | "_regular"), args=[arg]):
            return part(arg)
        case _:
            return _relative(expr, names)


def _relative(expr: ast.expr, names: dict[str, str]) -> str:
    def part(value: ast.expr) -> str:
        return _path(value, names)

    match expr:
        case ast.Subscript(value=argv, slice=ast.Constant(value=1)) if (
            _dotted(argv) == "sys.argv"
        ):
            return "<command>"
        case ast.Attribute(value=base, attr="parent"):
            return posixpath.dirname(part(base))
        case ast.Subscript(
            value=ast.Attribute(value=base, attr="parents"),
            slice=ast.Constant(value=int(i)),
        ):
            return str(PurePosixPath(part(base)).parents[i])
        case ast.Call(func=ast.Attribute(value=base, attr="resolve")):
            return part(base)
        case ast.Call(func=ast.Attribute(value=base, attr="with_name"), args=[name]):
            return posixpath.join(posixpath.dirname(part(base)), part(name))
        case _:
            return "?"


def _dotted(expr: ast.expr) -> str:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return f"{_dotted(expr.value)}.{expr.attr}"
    return ""


def _callee(node: ast.Call, names: dict[str, str]) -> str:
    if isinstance(node.func, ast.Name):
        return names.get(node.func.id, node.func.id)
    return node.func.attr if isinstance(node.func, ast.Attribute) else ""


def _loads(node: ast.Call, source: str, names: dict[str, str]) -> Iterator[str]:
    func = _callee(node, names)
    if func in {"import_module", "run_module", "__import__"} and node.args:
        module = _path(node.args[0], names)
        if module.split(".")[0] in LOCAL:
            yield module.replace(".", "/")
    elif func == "_policy" and source == "lib/checked_process":
        args = node.args or [k.value for k in node.keywords if k.arg == "module"]
        yield "lib/" + (_path(args[0], names) if args else "?")
    elif func == "run_path":
        args = node.args or [k.value for k in node.keywords if k.arg == "path_name"]
        target = posixpath.normpath(_path(args[0], names)) if args else "?"
        if source == "bin/dotfiles" and target == "bin/<scanner>":
            yield "bin/dotfiles-pii"
            yield "bin/dotfiles-secrets"
        elif source != "lib/checked_process" or target != "lib/<policy>":
            yield target


def _value(expr: ast.expr, names: dict[str, str]) -> str:
    if isinstance(expr, ast.Call) and _callee(expr, names) == "run_path":
        return "<namespace>"
    return _path(expr, names)


def _module(path: str) -> str:
    return path.removesuffix(".py") if path.startswith("lib/") else path


class _Dependencies(ast.NodeVisitor):
    """Visit loads before assignments and keep local bindings within each scope."""

    def __init__(self, source: str) -> None:
        self.source = _module(source)
        self.names = {"__file__": source, "root": "", "ROOT": "", "LIB": "lib"}
        self.targets: list[tuple[int, str]] = []
        self.class_parent: dict[str, str] | None = None

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if alias.name.split(".")[0] in LOCAL:
                self.targets.append((node.lineno, alias.name.replace(".", "/")))
                self.names[alias.asname or alias.name] = "<module>"

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.targets.extend((node.lineno, t) for t in _imports(node, self.source))
        for alias in node.names:
            if alias.asname:
                self.names[alias.asname] = alias.name

    def visit_Call(self, node: ast.Call) -> None:
        loads = _loads(node, self.source, self.names)
        self.targets.extend((node.lineno, t) for t in loads)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if (
            node.attr.startswith("_")
            and self.names.get(_dotted(node.value)) == "<module>"
        ):
            self.targets.append((node.lineno, "<private module attribute>"))
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        key = node.slice
        if (
            isinstance(key, ast.Constant)
            and str(key.value).startswith("_")
            and _value(node.value, self.names) == "<namespace>"
        ):
            self.targets.append((node.lineno, "<private run_path key>"))
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign | ast.AnnAssign) -> None:
        self.generic_visit(node)
        if node.value is None:
            return
        value = _value(node.value, self.names)
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if isinstance(target, ast.Name):
                self.names[target.id] = value

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self.visit_Assign(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            self.names[node.target.id] = "?"

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        # Class locals are visible in the class body, not captured by methods.
        outer, parent = self.names, self.class_parent
        self.class_parent = parent if parent is not None else outer
        self.names = self.class_parent.copy()
        self.generic_visit(node)
        self.names, self.class_parent = outer, parent

    def generic_visit(self, node: ast.AST) -> None:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            super().generic_visit(node)
            return
        outer, parent = self.names, self.class_parent
        self.names = (parent if parent is not None else outer).copy()
        self.class_parent = None
        for arg in ast.iter_child_nodes(node.args):
            if isinstance(arg, ast.arg):
                self.names[arg.arg] = "" if arg.arg == "root" else "?"
        # Validate the module argument at each _policy call.
        if (
            self.source == "lib/checked_process"
            and getattr(node, "name", "") == "_policy"
            and node.args.args
        ):
            self.names[node.args.args[0].arg] = "<policy>"
        super().generic_visit(node)
        self.names, self.class_parent = outer, parent

    def visit_If(self, node: ast.If) -> None:
        self.visit(node.test)
        before = self.names.copy()
        for statement in node.body:
            self.visit(statement)
        then = self.names
        self.names = before
        for statement in node.orelse:
            self.visit(statement)
        for name in then.keys() | self.names.keys():
            if then.get(name) != self.names.get(name):
                self.names[name] = "?"


def _shell(source: str, code: str) -> Iterator[str]:
    allowed = CORE[PurePosixPath(source).name]
    prefixes = ("$HOME/.dotfiles/shell/", "${${(%):-%x}:A:h}/")
    for number, raw in enumerate(code.splitlines(), 1):
        line = raw.split("# ", 1)[0]
        for target in re.findall(r"""(?:^|\s)(?:source|\.)\s+["']?([^"'\s]+)""", line):
            if not any(target == p + name for p in prefixes for name in allowed):
                yield f"{source}:{number}: unreviewed shell source"
        if re.search(
            r"(?:^|[;|(]|&&)\s*(?:command )?(?:/\S*/)?"
            r"(?:python3?|nix(?:-instantiate)?|mise)(?=\s|$|[;)])",
            line,
        ):
            yield f"{source}:{number}: external startup dependency"


def inspect_source(source: str, code: str) -> list[str]:
    """Report relative filenames and line numbers, never source lines."""
    if source.startswith("shell/"):
        return list(_shell(source, code))
    allowed = EDGES.get(_module(source), "").split()
    issues = []
    try:
        visitor = _Dependencies(source)
        visitor.visit(ast.parse(code))
        for line, target in visitor.targets:
            module = _module(target)
            if module not in allowed:
                issue = f"{source}:{line}: disallowed dependency {module}"
                if source.startswith("lib/") and module.startswith(
                    ("agent-config/", "integrations/"),
                ):
                    issue += " (use checked_process with a reviewed CLI command)"
                issues.append(issue)
    except (SyntaxError, IndexError, ValueError):
        issues.append(f"{source}: invalid syntax or path")
    return issues


def _forbidden(source: str, target: str) -> bool:
    if source in {
        "lib/gitnexus/runtime",
        "lib/mise_paths",
        "lib/local_account",
        "lib/public_identity",
    }:
        return True
    if source.startswith("lib/"):
        return not target.startswith("lib/")
    return not target.startswith(("lib/", "bin/"))


def check_policy(edges: dict[str, str]) -> list[str]:
    """Reject reverse edges and cycles even if added to the dependency table."""
    issues = []
    graph = graphlib.TopologicalSorter()
    for source, targets in edges.items():
        graph.add(source.removesuffix("/__init__"), *targets.split())
        issues.extend(
            f"{source}: forbidden policy edge to {target}"
            for target in targets.split()
            if _forbidden(source, target)
        )
    try:
        graph.prepare()
    except graphlib.CycleError as error:
        issues.append("dependency cycle: " + " -> ".join(error.args[1]))
    return issues


def required_files() -> set[str]:
    """Derive the full checkout contract from the reviewed dependency lists."""
    modules = set(EDGES)
    for targets in EDGES.values():
        modules.update(targets.split())
    shell = set(CORE).union(*CORE.values())
    files = {"shell/" + name for name in shell}
    for module in modules:
        if module.startswith("bin/"):
            files.add(module)
        elif module + "/__init__" not in modules:
            files.add(module + ".py")
    return files


def _present(path: Path) -> bool:
    try:
        return (
            path.resolve() == path
            and path.is_file()
            and bool(path.read_bytes().strip())
        )
    except (OSError, RuntimeError):
        return False


def check(root: Path) -> list[str]:
    """Include new Python files and the noninteractive Zsh startup chain."""
    issues = check_policy(EDGES)
    root = root.resolve()
    issues.extend(
        f"{name}: missing, empty or redirected dependency"
        for name in sorted(required_files())
        if not _present(root / name)
    )
    for folder in ("lib", "bin", "shell"):
        if (root / folder).is_symlink():
            continue
        for path in sorted((root / folder).rglob("*")):
            if any(p.startswith(".") for p in path.relative_to(root).parts):
                continue
            if path.is_symlink() or not path.is_file():
                continue
            if folder == "shell":
                if path.name not in CORE:
                    continue
            elif path.suffix != ".py" and not (folder == "bin" and not path.suffix):
                continue
            source = path.relative_to(root).as_posix()
            code = path.read_text()
            if (
                folder == "bin"
                and source not in EDGES
                and code.startswith("#!")
                and "python" not in code.splitlines()[0]
            ):
                continue
            issues.extend(inspect_source(source, code))
    return issues


if __name__ == "__main__":
    problems = check(Path(__file__).resolve().parents[2])
    if problems:
        sys.exit("\n".join(problems))
    sys.stdout.write("PASS: architecture dependencies\n")

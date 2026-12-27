# Copyright (c) 2026 Dotfiles contributors
"""Exercise the EditorConfig CLI contract with only the Python standard library."""

import runpy
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
run_process = runpy.run_path(str(ROOT / "tests/fixture_process.py"))["run_process"]


def check_paths(
    root: Path,
    *args: str,
    status: int | None,
    paths: list[str],
    **env: str,
) -> None:
    """Compare the actual path vector after the separator and the exit status."""
    result = run_process(
        ["/bin/zsh", "-f", str(root / "bin/lint"), "--editorconfig", *args],
        check=False,
        env={"HOME": str(root), "PATH": f"{root}/tools:/usr/bin:/bin", **env},
        capture_output=True,
        timeout=20,
    )
    # xargs maps a failing checker to different nonzero codes on BSD and GNU.
    failed = result.returncode == 0 if status is None else result.returncode != status
    if failed or result.stdout != b"".join(path.encode() + b"\0" for path in paths):
        expected = "nonzero" if status is None else str(status)
        msg = (
            f"Check bin/lint check_editorconfig: expected {paths!r} after -- "
            f"and exit {expected}, got {result.stdout!r} and {result.returncode}"
        )
        raise RuntimeError(msg)


def test_editorconfig() -> None:
    """Keep multiline paths intact and propagate Git and checker failures."""
    with tempfile.TemporaryDirectory(prefix="dotfiles-lint-test-") as directory:
        root = Path(directory)
        (root / "bin").mkdir()
        shutil.copyfile(ROOT / "bin/lint", root / "bin/lint")
        (root / "directory").mkdir()
        tracked = "tracked file\nname.txt"
        (root / tracked).write_text("fixture\n")
        (root / "file-link").symlink_to(tracked)
        (root / "dir-link").symlink_to("directory")
        (root / "broken-link").symlink_to("deleted.txt")
        tools = root / "tools"
        tools.mkdir()
        git = tools / "git"
        git.write_text(
            "#!/bin/sh\n"
            '[ "$*" = "ls-files -z" ] || exit 98\n'
            "printf '%s\\0' 'deleted.txt' 'directory' 'tracked file\nname.txt'\n"
            "printf '%s\\0' dir-link file-link broken-link\n"
            'exit "${GIT_STATUS:-0}"\n',
        )
        git.chmod(0o755)
        checker = tools / "editorconfig-checker"
        checker.write_text(
            "#!/bin/sh\n"
            'while [ "$#" -gt 0 ] && [ "$1" != -- ]; do shift; done\n'
            '[ "$#" -gt 0 ] || exit 97\n'
            "shift\n"
            'printf "%s\\0" "$@"\n'
            'exit "${CHECK_STATUS:-0}"\n',
        )
        checker.chmod(0o755)
        paths = [tracked, "file-link"]
        check_paths(root, status=0, paths=paths)
        check_paths(root, status=1, paths=paths, GIT_STATUS="1")
        check_paths(root, status=None, paths=paths, CHECK_STATUS="1")
        check_paths(
            root,
            "deleted.txt",
            status=42,
            paths=["deleted.txt"],
            CHECK_STATUS="42",
        )


if __name__ == "__main__":
    test_editorconfig()

# Copyright (c) 2026 frank30941
"""Synthetic fixtures only; do not read external modules or private settings."""

import runpy
import tempfile
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to, is_in

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]


class LocalModulesTests(unittest.TestCase):
    """Regression tests for local modules."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        self.temp = tempfile.TemporaryDirectory(prefix="dotfiles-local-modules-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def module(self, name: str, original: str, replacement: str) -> Path:
        """Copy a shell module and substitute the fixture paths."""
        source = ROOT / "shell" / name
        assert_that(
            bool(source.is_file()),
            equal_to(obj=True),
            "Expected managed module is missing",
        )
        text = source.read_text()
        assert_that(original, is_in(text))
        target = self.base / name
        target.write_text(text.replace(original, str(replacement)))
        return target

    def run_shell(self, script: str) -> None:
        """Execute a controlled shell script and check its status."""
        result = run_process(
            ["/bin/zsh", "-fic", script],
            check=False,
            capture_output=True,
            text=True,
        )
        assert_that(result.returncode, equal_to(0), str(result.stdout + result.stderr))

    def test_module_order_missing_files_and_caller_scope(self) -> None:
        """Verify module order missing files and caller scope."""
        fixture = self.base / ".zsh"
        fixture.mkdir()
        names = ["aliases", "functions", "starship", "nvm"]
        module = self.module("local-modules.zsh", "$HOME", self.base)
        shared = self.base / ".dotfiles/shell"
        shared.mkdir(parents=True)
        (fixture / "aliases.zsh").write_text("events+=(legacy)\n")
        for missing in (None, "functions", "all"):
            with self.subTest(missing=missing):
                for name in names:
                    directory = shared if name == "aliases" else fixture
                    file = directory / (name + ".zsh")
                    file.unlink(missing_ok=True)
                    if missing not in (name, "all"):
                        file.write_text(f"events+=({name})\nFIXTURE_LAST={name}\n")
                expected = [name for name in names if missing not in (name, "all")]
                self.run_shell(f"""
typeset -a events=()
FIXTURE_LAST=untouched
zsh_config=previous
builtin source '{module}'
[[ "${{(j: :)events}}" == '{" ".join(expected)}' ]] || exit 1
[[ $FIXTURE_LAST == '{expected[-1] if expected else "untouched"}' ]] || exit 1
(( ! $+parameters[zsh_config] )) || exit 1
""")

    def test_pyenv_lazy_init_and_argument_forwarding(self) -> None:
        """Verify pyenv lazy init and argument forwarding."""
        root = self.base / "pyenv"
        binary = root / "bin" / "pyenv"
        binary.parent.mkdir(parents=True)
        # This executable records synthetic arguments and emits a harmless wrapper.
        binary.write_text("""#!/bin/sh
printf 'call\\n' >> "$FIXTURE_LOG"
for arg in "$@"; do printf '<%s>\\n' "$arg" >> "$FIXTURE_LOG"; done
if [ "$1" = init ]; then
    printf '%s\\n' 'pyenv() { command pyenv "$@"; }'
fi
""")
        binary.chmod(0o700)
        log = self.base / "calls"
        module = self.module("pyenv-init.zsh", "$HOME/.pyenv", root)
        self.run_shell(f"""
export FIXTURE_LOG='{log}'
export PYENV_ROOT=previous
PATH=/synthetic/caller:/usr/bin:/bin
builtin source '{module}'
[[ $PYENV_ROOT == '{root}' && \
    $path[1] == '{root}/bin' && \
    $path[2] == /synthetic/caller ]] || exit 1
[[ ! -e $FIXTURE_LOG ]] || exit 1
(( $+functions[pyenv] )) || exit 1
pyenv version 'two words' ''
pyenv versions
""")
        assert_that(
            log.read_text(),
            equal_to(
                "call\n<init>\n<->\ncall\n<version>\n<two words>\n"
                "<>\ncall\n<versions>\n",
            ),
        )

    def test_pyenv_absent_and_directory_conditions(self) -> None:
        """Verify pyenv absent and directory conditions."""
        root = self.base / "pyenv"
        module = self.module("pyenv-init.zsh", "$HOME/.pyenv", root)
        for present in (False, True):
            with self.subTest(bin_directory=present):
                if present:
                    (root / "bin").mkdir(parents=True)
                expected = (
                    str(root / "bin") + ":" if present else ""
                ) + "/synthetic/absent"
                self.run_shell(f"""
unfunction pyenv 2>/dev/null
PATH=/synthetic/absent
builtin source '{module}'
[[ $PATH == '{expected}' && $PYENV_ROOT == '{root}' ]] || exit 1
(( ! $+functions[pyenv] )) || exit 1
[[ ${{(t)PYENV_ROOT}} == *export* ]] || exit 1
""")


if __name__ == "__main__":
    unittest.main()

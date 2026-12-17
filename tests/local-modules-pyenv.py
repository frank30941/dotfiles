#!/usr/bin/env python3
"""Synthetic fixtures only; do not read external modules or private settings."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LocalModulesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dotfiles-local-modules-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def module(self, name, original, replacement):
        source = ROOT / "shell" / name
        self.assertTrue(source.is_file(), "Expected managed module is missing")
        text = source.read_text()
        self.assertIn(original, text)
        target = self.base / name
        target.write_text(text.replace(original, str(replacement)))
        return target

    def run_shell(self, script):
        result = subprocess.run(
            ["/bin/zsh", "-fic", script], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_module_order_missing_files_and_caller_scope(self):
        fixture = self.base / "modules"
        fixture.mkdir()
        names = ["aliases", "functions", "starship", "nvm"]
        module = self.module("local-modules.zsh", "$HOME/.zsh", fixture)
        for missing in (None, "functions", "all"):
            with self.subTest(missing=missing):
                for name in names:
                    file = fixture / (name + ".zsh")
                    file.unlink(missing_ok=True)
                    if missing not in (name, "all"):
                        file.write_text(f'events+=({name})\nFIXTURE_LAST={name}\n')
                expected = [name for name in names if missing not in (name, "all")]
                self.run_shell(f'''
typeset -a events=()
FIXTURE_LAST=untouched
zsh_config=previous
builtin source '{module}'
[[ "${{(j: :)events}}" == '{" ".join(expected)}' ]] || exit 1
[[ $FIXTURE_LAST == '{expected[-1] if expected else "untouched"}' ]] || exit 1
(( ! $+parameters[zsh_config] )) || exit 1
''')

    def test_pyenv_lazy_init_and_argument_forwarding(self):
        root = self.base / "pyenv"
        binary = root / "bin" / "pyenv"
        binary.parent.mkdir(parents=True)
        # This executable records synthetic arguments and emits a harmless wrapper.
        binary.write_text('''#!/bin/sh
printf 'call\\n' >> "$FIXTURE_LOG"
for arg in "$@"; do printf '<%s>\\n' "$arg" >> "$FIXTURE_LOG"; done
if [ "$1" = init ]; then
  printf '%s\\n' 'pyenv() { command pyenv "$@"; }'
fi
''')
        binary.chmod(0o700)
        log = self.base / "calls"
        module = self.module("pyenv-init.zsh", "$HOME/.pyenv", root)
        self.run_shell(f'''
export FIXTURE_LOG='{log}'
export PYENV_ROOT=previous
PATH=/synthetic/caller:/usr/bin:/bin
builtin source '{module}'
[[ $PYENV_ROOT == '{root}' && $path[1] == '{root}/bin' && $path[2] == /synthetic/caller ]] || exit 1
[[ ! -e $FIXTURE_LOG ]] || exit 1
(( $+functions[pyenv] )) || exit 1
pyenv version 'two words' ''
pyenv versions
''')
        self.assertEqual(log.read_text(),
                         "call\n<init>\n<->\ncall\n<version>\n<two words>\n<>\ncall\n<versions>\n")

    def test_pyenv_absent_and_directory_conditions(self):
        root = self.base / "pyenv"
        module = self.module("pyenv-init.zsh", "$HOME/.pyenv", root)
        for present in (False, True):
            with self.subTest(bin_directory=present):
                if present:
                    (root / "bin").mkdir(parents=True)
                expected = (str(root / "bin") + ":" if present else "") + "/synthetic/absent"
                self.run_shell(f'''
unfunction pyenv 2>/dev/null
PATH=/synthetic/absent
builtin source '{module}'
[[ $PATH == '{expected}' && $PYENV_ROOT == '{root}' ]] || exit 1
(( ! $+functions[pyenv] )) || exit 1
[[ ${{(t)PYENV_ROOT}} == *export* ]] || exit 1
''')


if __name__ == "__main__":
    unittest.main()

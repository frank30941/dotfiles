#!/usr/bin/env python3
"""Exercise both read-only context entry points without loading daily shell files."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ContextTests(unittest.TestCase):
    def test_process_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            shims = home / '.local/share/mise/shims'
            shims.mkdir(parents=True)
            probe = shims / 'node'
            probe.write_text('#!/bin/sh\n> "$HOME/executed"\n')
            probe.chmod(0o700)
            env = {'HOME': str(home), 'PATH': str(shims)}

            def report(cwd):
                output = subprocess.check_output([sys.executable, ROOT / 'bin/dotfiles', 'context'],
                                                 cwd=cwd, env=env)
                return json.loads(output)

            self.assertTrue(report(ROOT / 'shell')['repo']['is_dotfiles'])
            data = report(home)
            self.assertEqual(data['repo'], {'root': None, 'is_dotfiles': False})
            self.assertEqual(data['tools']['node'], {'path': '~/.local/share/mise/shims/node',
                                                     'source': 'mise-shim'})
            self.assertEqual(data['tools']['python3'], {'path': None, 'source': 'missing'})
            self.assertFalse((home / 'executed').exists())
            subprocess.run(['/usr/bin/git', 'init', '-q', '--template=', home], check=True)
            self.assertEqual(report(home)['repo'], {'root': '~', 'is_dotfiles': False})

    def test_summary_preserves_entry_order_and_hides_unknown_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            custom = home / 'unlisted-private-dir'
            data = home / 'custom mise'
            direct = data / 'installs/pnpm/1.2.3/bin'
            for entry in (custom / 'uv', direct / 'pnpm', data / 'shims/uv'):
                entry.parent.mkdir(parents=True)
                entry.write_text('#!/bin/sh\n> "$HOME/executed"\n')
                entry.chmod(0o700)
            protected = ROOT / 'bin/mise-only'
            for path, uv, pnpm in (
                (f'{protected}:{custom}:{direct}', 'mise-only', 'mise-only'),
                (f'{custom}:{direct}:{protected}', 'unknown', 'mise-install'),
                (str(data / 'shims'), 'mise-shim', 'missing'),
            ):
                env = {'HOME': str(home), 'MISE_DATA_DIR': str(data), 'PATH': path}
                cmd = [sys.executable, '-IB', ROOT / 'bin/dotfiles', 'context']
                output = subprocess.check_output([*cmd, '--summary'], cwd=ROOT, env=env, text=True)
                self.assertEqual(output, f'worktree=dotfiles node=missing python3=missing uv={uv} pnpm={pnpm}\n')
                tools = json.loads(subprocess.check_output(cmd, cwd=ROOT, env=env))['tools']
                self.assertEqual(tools['uv']['source'], 'other' if uv == 'unknown' else uv)
                self.assertEqual(tools['pnpm']['source'], pnpm)
                if pnpm == 'mise-only':
                    self.assertEqual(tools['pnpm']['path'], str(protected / 'pnpm'))
            self.assertFalse((home / 'executed').exists())

    def test_zsh_context(self):
        script = """
source "$1"
alias node=': private-value'
python3() { return 99; }
alias uv=': private-value'
pnpm() { return 99; }
_dotfiles_mise_path() { return 99; }
precmd_functions=(private_hook _dotfiles_mise_path)
dotfiles-shell-context
"""
        for flags, interactive in [('-fc', 'off'), ('-fic', 'on')]:
            with self.subTest(flags=flags):
                output = subprocess.check_output(['/bin/zsh', flags, script, 'test',
                                                  ROOT / 'shell/context.zsh'], text=True,
                                                 env={'PATH': '/usr/bin:/bin'})
                self.assertEqual(output.splitlines(), [
                    f'interactive={interactive}', 'mise.precmd=registered', 'mise.chpwd=absent',
                    'node: alias', 'python3: function', 'uv: alias', 'pnpm: function'])


if __name__ == '__main__':
    unittest.main()

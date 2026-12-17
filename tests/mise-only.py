"""Exercise the real mise resolver with isolated configs and fake executables."""
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MiseOnlyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        (self.home / '.dotfiles').symlink_to(ROOT)
        self.data = self.home / 'data'
        config = ROOT / 'mise/development-tools.toml'
        tools = tomllib.loads(config.read_text())['tools']
        self.uv = tools['uv']
        self.pnpm = tools['pnpm']
        self.env = dict(HOME=str(self.home), PATH=f'{self.home}/caller:/usr/bin:/bin',
                        MISE_DATA_DIR=str(self.data), MISE_TRUSTED_CONFIG_PATHS=str(self.home),
                        MISE_GLOBAL_CONFIG_FILE=str(config),
                        MISE_SYSTEM_CONFIG_FILE=str(self.home / 'empty.toml'),
                        MISE_NO_HOOKS='1', MISE_NO_ENV='1', MISE_OFFLINE='1', MISE_AUTO_INSTALL='0')
        for name in ('uv', 'pnpm'):
            self.stub(self.home / 'caller' / name, 'exit 88')
        self.stub(self.data / 'installs/npm-corepack' / tools['npm:corepack'] / 'bin/pnpm', 'exit 89')

    def stub(self, path, script):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('#!/bin/sh\n' + script + '\n')
        path.chmod(0o700)

    def invoke(self, name):
        script = f'''
set -eu
source ~/.dotfiles/shell/startup-path.zsh
VIRTUAL_ENV=$HOME/project
path=("$VIRTUAL_ENV/bin" "$HOME/caller" $path)
source ~/.dotfiles/shell/node-path.zsh
[[ $path[1] == "$HOME/.dotfiles/bin/mise-only" && $path[2] == "$VIRTUAL_ENV/bin" ]]
command {name} 'a b' ''
'''
        return subprocess.run(['/bin/zsh', '-fc', script], cwd=self.home, env=self.env,
                              capture_output=True, text=True)

    def test_selection(self):
        for name, version in [('uv', self.uv), ('pnpm', self.pnpm),
                              ('uv', '0.12.1'), ('pnpm', '10.33.2')]:
            self.stub(self.data / 'installs' / name / version / ('uv-aarch64-apple-darwin' if name == 'uv' else 'bin') / name,
                      f'echo "{version}:$#:$1:${{npm_config_manage_package_manager_versions:-}}"')
        for project, uv, pnpm in [(False, self.uv, self.pnpm), (True, '0.12.1', '10.33.2')]:
            if project:
                (self.home / 'mise.toml').write_text(f'[tools]\nuv="{uv}"\npnpm="{pnpm}"\n')
            for name, expected in [('uv', f'{uv}:2:a b:'), ('pnpm', f'{pnpm}:2:a b:false')]:
                result = self.invoke(name)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), expected)

    def test_missing_tools_never_use_caller_or_corepack(self):
        for name in ('uv', 'pnpm'):
            result = self.invoke(name)
            self.assertEqual(result.returncode, 127, result.stderr)

    def test_redirect_outside_installation(self):
        target = self.data / 'installs/uv' / self.uv / 'uv-aarch64-apple-darwin/uv'
        target.parent.mkdir(parents=True)
        target.symlink_to(self.home / 'caller/uv')
        self.assertEqual(self.invoke('uv').returncode, 127)


if __name__ == '__main__':
    unittest.main()

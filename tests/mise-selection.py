#!/usr/bin/env python3
"""Resolve synthetic installations with mise; never execute a CLI or external hook."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MISE = Path('/opt/homebrew/bin/mise')

@unittest.skipUnless(MISE.is_file(), 'requires the existing Homebrew mise resolver')
class SelectionTests(unittest.TestCase):
    def test_default_providers_and_project_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            data = home / 'data'
            source = home / '.dotfiles/mise'
            source.mkdir(parents=True)
            for name in ('config.toml', 'development-tools.toml'):
                (source / name).write_bytes((ROOT / 'mise' / name).read_bytes())
            config = home / '.config/mise/config.toml'
            config.parent.mkdir(parents=True)
            config.symlink_to(source / 'config.toml')
            node_version = '24.22.3'
            project_node_version = '22.23.0'
            node_commands = ('node', 'npm', 'npx')
            for tool, version, commands in (
                ('node', node_version, (*node_commands, 'corepack')),
                ('node', project_node_version, node_commands),
                ('pnpm', '10.34.10', ('pnpm', 'pnpx')),
                ('npm-corepack', '0.34.6', ('corepack', 'pnpm', 'pnpx', 'yarn', 'yarnpkg')),
                ('npm-adr', '1.5.2', ('adr',)), ('npm-adr', '1.5.1', ('adr',))):
                for name in commands:
                    entry = data / 'installs' / tool / version / 'bin' / name
                    entry.parent.mkdir(parents=True, exist_ok=True)
                    entry.write_text('#!/bin/sh\nexit 99\n')
                    entry.chmod(0o700)
            env = dict(HOME=tmp, PATH='/usr/bin:/bin', MISE_DATA_DIR=str(data),
                       MISE_GLOBAL_CONFIG_FILE=str(config), MISE_SYSTEM_CONFIG_FILE=str(home/'empty.toml'),
                       MISE_CONFIG_DIR=str(home/'config'), MISE_CACHE_DIR=str(home/'cache'),
                       MISE_STATE_DIR=str(home/'state'), MISE_NO_HOOKS='1', MISE_NO_ENV='1',
                       MISE_OFFLINE='1', MISE_AUTO_INSTALL='0', MISE_TRUSTED_CONFIG_PATHS=tmp,
                       MISE_DISABLE_TOOLS='yarn')
            def resolve(name, directory):
                result = subprocess.run([str(MISE), 'which', name], cwd=directory, env=env,
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                return Path(result.stdout.strip())
            for name in ('pnpm', 'pnpx'):
                self.assertEqual(resolve(name, home), data/'installs/pnpm/10.34.10/bin'/name)
            for name in ('yarn', 'yarnpkg'):
                self.assertEqual(resolve(name, home), data/'installs/npm-corepack/0.34.6/bin'/name)
            for name in (*node_commands, 'corepack'):
                self.assertEqual(resolve(name, home), data/'installs/node'/node_version/'bin'/name)
            self.assertEqual(resolve('adr', home), data/'installs/npm-adr/1.5.2/bin/adr')
            project = home/'project'; project.mkdir()
            (project/'mise.toml').write_text(f'[tools]\n"npm:adr"="1.5.1"\nnode="{project_node_version}"\n')
            self.assertEqual(resolve('adr', project), data/'installs/npm-adr/1.5.1/bin/adr')
            self.assertEqual(resolve('pnpm', project), data/'installs/pnpm/10.34.10/bin/pnpm')
            for name in node_commands:
                self.assertEqual(resolve(name, project), data/'installs/node'/project_node_version/'bin'/name)

if __name__ == '__main__':
    unittest.main()

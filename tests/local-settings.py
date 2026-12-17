"""Offline tests for local defaults. Never run a server, a scheduled job or Nix."""
from datetime import datetime
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import types
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class LocalSettings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='local settings ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.config = self.home / '.config/dotfiles'
        self.config.mkdir(mode=0o700, parents=True)
        env = patch.dict(os.environ, {'HOME': str(self.home), 'PATH': '/usr/bin:/bin'}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_state_directory(self):
        state = runpy.run_path(str(ROOT / 'bin/dotfiles'))['state_directory']
        self.assertEqual(state(), self.home / '.local/state/dotfiles')
        os.environ['DOTFILES_STATE_DIR'] = str(self.home / 'old state')
        self.assertEqual(state(), self.home / 'old state')
        self.assertFalse(state().exists())
        for invalid in ('', 'relative', '/some/../other'):
            os.environ['DOTFILES_STATE_DIR'] = invalid
            with self.assertRaises(ValueError):
                state()

    def test_state_lock_and_record(self):
        prepare = runpy.run_path(str(ROOT / 'bin/dotfiles'))['prepare_state']
        state = prepare()
        self.assertEqual(state.stat().st_mode & 0o777, 0o700)
        state.chmod(0o777)
        with self.assertRaises(RuntimeError):
            prepare()
        state.chmod(0o700)
        for name in ('lock', 'last-switch.json'):
            link = state / name
            link.symlink_to(self.home / 'unrelated')
            with self.assertRaises(RuntimeError):
                prepare()
            link.unlink()

    def test_gitnexus_runtime(self):
        load = runpy.run_path(str(ROOT / 'bin/gitnexus_local.py'))['load_runtime']
        path = self.config.parent / 'dotfiles-local-tools/gitnexus-runtime.json'
        path.parent.mkdir(mode=0o700)
        with self.assertRaises(FileNotFoundError):
            load()
        good = dict(storage='isolated-test', timezone='UTC', start_hour=7, end_hour=13)
        path.write_text(json.dumps(good))
        path.chmod(0o600)
        runtime = load()
        self.assertEqual(runtime.storage, 'isolated-test')
        for day, hour, expected in [(1, 6, False), (1, 7, True), (1, 12, True),
                                    (1, 13, False), (6, 8, False)]:
            self.assertEqual(runtime.allows(datetime(2024, 1, day, hour, tzinfo=runtime.timezone)), expected)
        for invalid in [dict(storage='..'), dict(storage='/other'), dict(start_hour=True),
                        dict(end_hour=25), dict(start_hour=13)]:
            path.write_text(json.dumps(good | invalid))
            with self.assertRaises(ValueError):
                load()
        path.write_text(json.dumps(good))
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            load()

    def test_gitnexus_entries_share_checkout_and_lock(self):
        directory = self.config.parent / 'dotfiles-local-tools'
        directory.mkdir(mode=0o700)
        settings = {
            'gitnexus.json': dict(alias='fixture', remote='example.invalid',
                                  hostnames=dict(scheduled='host-a', update='host-b')),
            'gitnexus-runtime.json': dict(storage='isolated', timezone='UTC', start_hour=1, end_hour=3),
        }
        for name, data in settings.items():
            path = directory / name
            path.write_text(json.dumps(data))
            path.chmod(0o600)
        module = types.ModuleType('gitnexus_local')
        module.__dict__.update(runpy.run_path(str(ROOT / 'bin/gitnexus_local.py')))
        with patch.dict(sys.modules, gitnexus_local=module), patch('subprocess.Popen', side_effect=AssertionError):
            for entry, host in settings['gitnexus.json']['hostnames'].items():
                # Import declarations only. Never invoke main or access a real checkout.
                config = runpy.run_path(str(ROOT / f'bin/gitnexus-main-{entry}.py'))
                self.assertEqual(config['WORK'], self.home / '.local/share/isolated/fixture')
                self.assertEqual(config['STATE'], self.home / '.local/state/isolated')
                self.assertEqual(config['EXPECTED_HOST'], host)

    def test_cortex_uses_only_selected_stub(self):
        def launch(**extra):
            return subprocess.run(['/bin/zsh', '-f', ROOT / 'bin/cortex-mcp'],
                                  env=dict(os.environ, **extra), capture_output=True, text=True)
        self.assertNotEqual(launch().returncode, 0)
        path = self.config / 'cortex-mcp-server.path'
        for name in ('local stub', 'env stub'):
            server = self.home / name
            python = server / '.venv/bin/python'
            python.parent.mkdir(parents=True)
            python.write_text('#!/bin/sh\necho "${PWD##*/} $MCP_TRANSPORT $MCP_WRITE_TOOLS_ENABLED $MCP_ISOLATE_ENDPOINT_TOOL_ENABLED"\n')
            python.chmod(0o700)
            (server / 'src').mkdir()
            (server / 'src/main.py').touch()
            (server / '.env').touch()
        path.write_text(str(self.home / 'local stub') + '\n')
        path.chmod(0o600)
        self.assertEqual(launch().stdout, 'local stub stdio false false\n')
        self.assertEqual(launch(CORTEX_MCP_SERVER_DIR=str(server)).stdout, 'env stub stdio false false\n')
        self.assertNotEqual(launch(CORTEX_MCP_SERVER_DIR='relative').returncode, 0)
        path.chmod(0o644)
        self.assertNotEqual(launch().returncode, 0)
        path.chmod(0o600)
        self.config.chmod(0o755)
        self.assertNotEqual(launch().returncode, 0)
        self.config.chmod(0o700)
        path.write_text(str(server) + '\nother')
        self.assertNotEqual(launch().returncode, 0)

    def test_aliases(self):
        (self.config / 'obsidian-vault.path').write_text('/sample vault\n')
        (self.config / 'android-avd').write_text('test-device\n')
        for name in ('obsidian-vault.path', 'android-avd'):
            (self.config / name).chmod(0o600)
        emulator = self.home / 'test sdk/emulator/emulator'
        emulator.parent.mkdir(parents=True)
        emulator.write_text('#!/bin/sh\necho "$# $*"\n')
        emulator.chmod(0o700)
        script = """set -eu
open() { shift 2; print -r -- "$# $*"; }
source "$1"
eval 'cbp --reuse-window'
ANDROID_HOME="$HOME/test sdk"
eval 'laphone -no-audio'
ANDROID_AVD=override
eval laphone
"""
        result = subprocess.run(['/bin/zsh', '-fc', script, 'test', ROOT / 'nix/modules/zsh/aliases.zsh'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.config / 'obsidian-vault.path').chmod(0o644)
        rejected = subprocess.run(['/bin/zsh', '-fc', script, 'test', ROOT / 'nix/modules/zsh/aliases.zsh'],
                                  capture_output=True, text=True)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(rejected.stdout, '')
        self.assertEqual(result.stdout.splitlines(), [
            '2 /sample vault/boilerplates --reuse-window', '3 -avd test-device -no-audio', '2 -avd override'])


if __name__ == '__main__':
    unittest.main()

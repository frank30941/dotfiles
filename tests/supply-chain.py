#!/usr/bin/env python3
"""Offline boundary tests; never run installers, real activation, or private hooks."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('dotfiles_manager', str(ROOT / 'bin/dotfiles'))
spec = importlib.util.spec_from_loader(loader.name, loader)
manager = importlib.util.module_from_spec(spec)
loader.exec_module(manager)


class SourceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='dotfiles-source-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / 'nix', self.root / 'nix')
        (self.root / 'bin').mkdir()
        shutil.copy2(ROOT / 'bin/dotfiles', self.root / 'bin/dotfiles')
        (self.root / '.gitignore').write_text('nix/ignored-extra\n')
        self.env = {'HOME': str(self.root), 'PATH': '/usr/bin:/bin', 'TMPDIR': tempfile.gettempdir(),
                    'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null'}
        for args in (['init', '-q'], ['add', '--', 'nix', 'bin/dotfiles', '.gitignore'],
                     ['-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                      '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture']):
            subprocess.run(['/usr/bin/git', *args], cwd=self.root, env=self.env,
                           check=True, capture_output=True)

    def preflight(self):
        result = subprocess.run([sys.executable, '-B', str(self.root / 'bin/dotfiles'), 'preflight'],
                                cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertFalse((self.root / '.local').exists(), 'preflight must not create activation state')
        return result

    def test_preflight_accepts_reviewed_clean_source_without_building(self):
        result = self.preflight()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_preflight_rejects_uncommitted_source(self):
        with (self.root / 'nix/home.nix').open('a') as f:
            f.write('\n# unreviewed change\n')
        result = self.preflight()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('working tree is not clean', result.stderr)

    def test_preflight_rejects_ignored_extra_input(self):
        (self.root / 'nix/ignored-extra').write_text('unreviewed fixture')
        result = self.preflight()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('file list changed', result.stderr)

    def test_preflight_rejects_source_symlink(self):
        target = self.root / 'nix/home.nix'
        target.unlink()
        target.symlink_to(ROOT / 'nix/home.nix')
        result = self.preflight()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Symlink', result.stderr)

    def test_account_requires_matching_home_and_non_root_uid(self):
        user = SimpleNamespace(pw_name='fixture', pw_dir=str(self.root))
        with patch.dict(os.environ, self.env, clear=True), patch('pwd.getpwuid', return_value=user):
            with patch('os.getuid', return_value=0), self.assertRaises(RuntimeError):
                manager.local_account()
            with patch('os.getuid', return_value=501):
                self.assertEqual(manager.local_account()['username'], 'fixture')
                user.pw_dir = str(self.root / 'other')
                with self.assertRaises(RuntimeError):
                    manager.local_account()

    def test_unreviewed_account_file_rejected_before_evaluation(self):
        (self.root / 'nix/account.json').write_text('{}')
        with patch.object(manager, 'ROOT', self.root), self.assertRaisesRegex(RuntimeError, 'file list'):
            with manager.nix_source():
                self.fail('unreviewed source accepted')

    def test_nix_commands_reject_dirty_source(self):
        (self.root / 'unreviewed').touch()
        with patch.object(manager, 'ROOT', self.root), patch.dict(os.environ, self.env, clear=True):
            for mode in manager.NIX_COMMANDS:
                with self.subTest(mode=mode), self.assertRaisesRegex(RuntimeError, 'not clean'):
                    manager.nix_output(mode)

    def test_nix_commands_preserve_lock_and_stage_only_reviewed_inputs(self):
        # Stop at the Nix process boundary: no daemon access or actual build.
        user = SimpleNamespace(pw_name='fixture', pw_dir=str(self.root))
        with patch.object(manager, 'ROOT', self.root), patch.dict(os.environ, self.env, clear=True), \
             patch('pwd.getpwuid', return_value=user), patch('os.getuid', return_value=501):
            original = manager.subprocess.check_output
            def stop_at_nix(args, **kwargs):
                if args[0] == manager.NIX:
                    self.assertIn('--no-update-lock-file', args)
                    self.assertIn('--no-write-lock-file', args)
                    self.assertNotIn('--impure', args)
                    self.assertEqual('--offline' in args, mode == 'build')
                    self.assertEqual('--dry-run' in args, mode.endswith('-preview'))
                    self.assertEqual(args[1], 'eval' if mode == 'darwin-brewfile' else 'build')
                    if args[1] == 'build':
                        self.assertIn('--no-link', args)
                    path, attr = args[-1].removeprefix('path:').split('#')
                    self.assertEqual(attr, expected)
                    source = Path(path)
                    self.assertEqual({str(p.relative_to(source)) for p in source.rglob('*') if p.is_file()},
                                     manager.FILES | {'account.json'})
                    self.assertEqual(json.loads((source / 'account.json').read_text()),
                                     {'username': 'fixture', 'homeDirectory': str(self.root)})
                    self.assertEqual((source / 'flake.lock').read_bytes(), (self.root / 'nix/flake.lock').read_bytes())
                    raise RuntimeError('stopped before Nix')
                return original(args, **kwargs)
            with patch.object(manager.subprocess, 'check_output', side_effect=stop_at_nix):
                for mode, expected in {
                    'build': 'homeConfigurations.local.activationPackage',
                    'home-preview': 'homeConfigurations.local.activationPackage',
                    'home-build': 'homeConfigurations.local.activationPackage',
                    'darwin-preview': 'darwinConfigurations.local.system',
                    'darwin-build': 'darwinConfigurations.local.system',
                    'darwin-brewfile': 'darwinConfigurations.local.config.homebrew.brewfile',
                }.items():
                    with self.subTest(mode=mode), self.assertRaisesRegex(RuntimeError, 'stopped before Nix'):
                        if mode == 'build':
                            manager.build()
                        else:
                            manager.nix_output(mode)


class ShellBoundaryTests(unittest.TestCase):
    def test_vault_aliases_quote_home_and_override(self):
        result = subprocess.run(
            ['/bin/zsh', '-fc', """source "$1"
open() { shift 2; print -l -- "$#:$1"; }
OBSIDIAN_VAULT="/example home/vault"
eval cbp
OBSIDIAN_VAULT="/custom vault"
eval cpr
""", 'test', str(ROOT / 'nix/modules/zsh/aliases.zsh')],
            env={'HOME': '/example home', 'PATH': '/usr/bin:/bin'}, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.splitlines(),
                         ['1:/example home/vault/boilerplates', '1:/custom vault/projects'])

    def test_shadow_mise_is_not_executed(self):
        with tempfile.TemporaryDirectory(prefix='dotfiles-shadow-test-') as directory:
            root = Path(directory)
            fake = root / 'mise'
            fake.write_text('#!/bin/sh\nprintf "SHADOW_EXECUTED\\n" >&2\nprintf "print SHADOW_EVAL\\n"\n')
            fake.chmod(0o755)
            result = subprocess.run(['/bin/zsh', '-fic', 'source "$1"', 'test',
                                     str(ROOT / 'shell/mise-interactive.zsh')],
                                    env={'HOME': directory, 'PATH': directory + ':/usr/bin:/bin'},
                                    capture_output=True, text=True)
            self.assertNotIn('SHADOW_EXECUTED', result.stderr)
            self.assertNotIn('SHADOW_EVAL', result.stdout)
            self.assertNotEqual(result.returncode, 0)

    def test_bazel_alias_requires_explicit_version_and_preserves_arguments(self):
        with tempfile.TemporaryDirectory(prefix='dotfiles-bazel-test-') as directory:
            fake = Path(directory) / 'bazelisk'
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$USE_BAZEL_FALLBACK_VERSION" "$USE_BAZEL_VERSION" "$@"\n')
            fake.chmod(0o755)
            result = subprocess.run(['/bin/zsh', '-fc', 'source "$1"\neval \'bazel query "two words"\'',
                                     'test', str(ROOT / 'nix/modules/zsh/aliases.zsh')],
                                    env={'HOME': directory, 'PATH': directory + ':/usr/bin:/bin',
                                         'USE_BAZEL_VERSION': '9.3.2'}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ['error:', '9.3.2', 'query', 'two words'])


if __name__ == '__main__':
    unittest.main()

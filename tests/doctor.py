#!/usr/bin/env python3
"""Doctor fixtures never invoke installed tools or private startup files."""
from hashlib import sha256
from pathlib import Path
import json
import os
import plistlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
diagnose = runpy.run_path(str(ROOT / 'bin/dotfiles-doctor'))['diagnose']


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.root = self.home / '.dotfiles'
        (self.root / 'bin').mkdir(parents=True)
        (self.root / 'mise').mkdir()
        for name in ('bin/pii_policy.py', 'bin/pii_detect.py', 'config/privacy/gitleaks-pii.toml',
                     'config/privacy/policy.toml', '.pre-commit-config.yaml', 'mise/gitleaks/mise.toml',
                     'nix/flake.nix', 'nix/flake.lock', 'nix/homebrew-manifest.nix',
                     'nix/hosts/darwin.nix', 'nix/modules/darwin/homebrew.nix', 'nix/modules/darwin/disk-watch.nix',
                     'nix/modules/darwin/disk-watch.pl', 'shell/zshenv', 'shell/zprofile'):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, self.root / name)
        shutil.copy(ROOT / 'bin/pre-push', self.root / 'bin/pre-push')
        for name in ('zshenv', 'zprofile'):
            (self.home / f'.{name}').write_text(f'source "$HOME/.dotfiles/shell/{name}"\n')
        for name in ('dotfiles', 'dotfiles-doctor', 'check-tool-versions', 'dotfiles-pii',
                     'dotfiles-secrets', 'check-public-commit', 'pii_push.py'):
            shutil.copyfile(ROOT / 'bin' / name, self.root / 'bin' / name)
        self.config = self.root / 'mise/config.toml'
        self.config.write_text('[tools]\nnode="24.22.3"\n"npm:openwiki"="0.5.2"\n')
        self.data = self.home / '.local/share/mise'
        self.node = self.data / 'installs/node/24.22.3/bin/node'
        self.shim = self.data / 'shims/openwiki'
        self.wrapper = self.root / 'bin/mise-cli/openwiki'
        node_entries = [directory / name for directory in (self.shim.parent, self.wrapper.parent)
                        for name in ('node', 'npm', 'npx')]
        for file in (self.node, self.shim, self.wrapper, *node_entries):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('#!/bin/sh\nexit 99\n')
            file.chmod(0o700)
        meta = self.data / 'installs/npm-openwiki/0.5.2/node_modules/openwiki/package.json'
        meta.parent.mkdir(parents=True)
        meta.write_text(json.dumps({'name':'openwiki','version':'0.5.2'}))
        self.env = {'HOME': str(self.home), 'PATH': f'{self.wrapper.parent}:{self.shim.parent}'}

    def run_doctor(self):
        lines = []
        with patch.object(sys, 'platform', 'linux'), \
             patch('subprocess.Popen', side_effect=AssertionError('must not execute tools')):
            status = diagnose(self.root, self.home, self.env, lines.append, lines.append)
        return status, '\n'.join(lines)

    def test_pii_default_hooks_and_binary(self):
        hooks = self.root / '.git/hooks'
        hooks.mkdir(parents=True)
        (hooks / 'pre-push').symlink_to('../../bin/pre-push')
        (hooks / 'commit-msg').write_text('never run or display this')
        (hooks / 'commit-msg').chmod(0o700)
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        for check in ('PASS PII policy', 'PASS PII detector', 'PASS PII hook declarations',
                      'WARN PII Gitleaks', 'WARN PII default pre-commit', 'PASS PII default pre-push',
                      'UNKNOWN PII default commit-msg', 'UNKNOWN PII hooks'):
            self.assertIn(check + ':', text)
        self.assertNotIn('never run or display this', text)
        pin = tomllib.loads((self.root / 'mise/gitleaks/mise.toml').read_text())
        version = pin['tools']['github:gitleaks/gitleaks']['version']
        binary = (self.home / '.local/share/dotfiles/mise-gitleaks/installs'
                  / 'github-gitleaks-gitleaks' / version / 'gitleaks')
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b'fixture')
        binary.chmod(0o700)
        digest = sha256(b'fixture').hexdigest()
        (self.root / 'bin/dotfiles-secrets').write_text(f"BINARY_SHA256 = '{digest}'")
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('PASS PII Gitleaks:', text)
        binary.write_bytes(b'corrupt')
        (hooks / 'commit-msg').chmod(0o600)
        status, text = self.run_doctor()
        self.assertEqual(status, 1)
        self.assertIn('FAIL PII Gitleaks:', text)
        self.assertIn('FAIL PII default commit-msg:', text)

    def test_pii_broken_declarations(self):
        (self.root / 'config/privacy/policy.toml').write_text('version = 1')
        (self.root / 'config/privacy/gitleaks-pii.toml').write_text('corrupt')
        (self.root / '.git').write_text('gitdir: private-value')
        for name, token in [('.pre-commit-config.yaml', 'pii staged'),
                            ('.pre-commit-config.yaml', 'pii message'), ('bin/pre-push', 'pii push')]:
            path = self.root / name
            source = path.read_text()
            path.write_text(source.replace(token, 'other'))
            status, text = self.run_doctor()
            self.assertEqual(status, 1)
            self.assertIn('FAIL PII policy:', text)
            self.assertIn('FAIL PII detector:', text)
            self.assertIn('FAIL PII hook declarations:', text)
            self.assertIn('UNKNOWN PII hooks:', text)
            self.assertNotIn('private-value', text)
            path.write_text(source)

    def test_missing_collector_fails_repo_declaration_check(self):
        (self.root / 'nix/modules/darwin/disk-watch.pl').unlink()
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        self.assertIn('FAIL Darwin source:', text)

    def test_darwin_host_must_be_wired_into_the_flake(self):
        (self.root / 'nix/flake.nix').write_text('{ outputs = { self }: {}; }\n')
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        self.assertIn('FAIL Darwin source:', text)

    def test_darwin_primary_user_must_come_from_local_account(self):
        host = self.root / 'nix/hosts/darwin.nix'
        host.write_text(host.read_text().replace('account.username', '"other"'))
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        self.assertIn('FAIL Darwin source:', text)

    def test_home_loaders_are_checked_without_reading_redirected_or_private_files(self):
        (self.home / '.zshrc').write_text('private contents must not be read')
        (self.home / '.zshenv').unlink()
        (self.home / '.zshenv').symlink_to(self.home / '.zshrc')
        original = Path.open

        def guarded(path, *args, **kwargs):
            self.assertNotEqual(path.resolve(), self.home / '.zshrc')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'open', guarded):
            status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('UNKNOWN .zshenv:', text)
        self.assertIn('PASS .zprofile:', text)

    def test_managed_and_registered_launch_agent_are_distinct_checks(self):
        store = self.home / 'store'
        generation = store / 'reviewed-darwin-system'
        label = 'org.nixos.dotfiles-disk-watch'
        plist = generation / 'user/Library/LaunchAgents' / (label + '.plist')
        plist.parent.mkdir(parents=True)
        (generation / 'activate').touch()
        payload = (self.root / 'nix/modules/darwin/disk-watch.pl').read_text()
        plist.write_bytes(plistlib.dumps({
            'Label': label, 'ProcessType': 'Background',
            'ProgramArguments': ['/usr/bin/perl', '-e', payload],
            'StartCalendarInterval': {'Weekday': 1, 'Hour': 10, 'Minute': 0},
        }))
        current, profile = (self.home / name for name in ('current', 'profile'))
        for link in (current, profile):
            link.symlink_to(generation)
        installed = self.home / 'Library/LaunchAgents' / plist.name
        installed.parent.mkdir(parents=True)
        shutil.copyfile(plist, installed)
        paths = dict(DARWIN_STORE=store, DARWIN_CURRENT=current, DARWIN_PROFILE=profile)
        response = subprocess.CompletedProcess([], 0, f'\tpath = {installed}\n', '')
        uid = os.getuid()
        lines = []
        with patch.dict(diagnose.__globals__, paths), patch.object(sys, 'platform', 'darwin'), \
             patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(self.home), pw_name='fixture-user')), \
             patch('subprocess.run', return_value=response) as launchctl:
            status = diagnose(self.root, self.home, self.env, lines.append, lines.append)
            self.assertEqual(status, 0)
            self.assertTrue(any(line.startswith('PASS Darwin source:') for line in lines))
            self.assertTrue(any(line.startswith('PASS Darwin generation:') for line in lines))
            self.assertTrue(any(line.startswith('PASS disk-watch plist:') for line in lines))
            self.assertTrue(any(line.startswith('PASS disk-watch launchd:') for line in lines))
            self.assertTrue(any(line.startswith('PASS disk-watch launchd source:') for line in lines))
            self.assertEqual(launchctl.call_args.args[0], ['/bin/launchctl', 'print', f'gui/{uid}/{label}'])

            lines.clear()
            installed.write_bytes(b'<?xml version="1.0"?><plist>')
            status = diagnose(self.root, self.home, self.env, lines.append, lines.append)
            self.assertEqual(status, 0)
            self.assertTrue(any(line.startswith('UNKNOWN disk-watch plist:') for line in lines))

            lines.clear()
            installed.unlink()
            status = diagnose(self.root, self.home, self.env, lines.append, lines.append)
            self.assertEqual(status, 1)
            self.assertTrue(any(line.startswith('FAIL disk-watch plist:') for line in lines))

            lines.clear()
            shutil.copyfile(plist, installed)
            plist.unlink()
            status = diagnose(self.root, self.home, self.env, lines.append, lines.append)
            self.assertEqual(status, 0)
            self.assertTrue(any(line.startswith('WARN disk-watch generation:') for line in lines))
            self.assertTrue(any(line.startswith('PASS disk-watch launchd:') for line in lines))
            self.assertTrue(any(line.startswith('WARN disk-watch launchd source:') for line in lines))

            lines.clear()
            response.returncode = 113
            response.stderr = 'Could not find domain for'
            diagnose(self.root, self.home, self.env, lines.append, lines.append)
            self.assertTrue(any(line.startswith('UNKNOWN disk-watch launchd:') for line in lines))

    def test_read_only_success_and_unknown_scope(self):
        before = sorted(str(p.relative_to(self.home)) for p in self.home.rglob('*'))
        with patch.object(Path, 'mkdir', side_effect=AssertionError('must not mkdir')), \
             patch.object(Path, 'write_text', side_effect=AssertionError('must not write')):
            status, text = self.run_doctor()
        self.assertEqual(status, 0)
        for name in ('node', 'npm', 'npx'):
            self.assertIn(f'PASS {name}: PATH selects expected entry: repo/bin/mise-cli/{name}', text)
        self.assertIn('UNKNOWN scope:', text)
        self.assertEqual(before, sorted(str(p.relative_to(self.home)) for p in self.home.rglob('*')))

    def test_path_inventory_deduplicates_aliases_and_redacts_names(self):
        private = self.home / 'private directory'
        private.mkdir()
        alias = self.home / 'private alias'
        alias.symlink_to(private)
        cmd = private / 'unlisted-private-command'
        cmd.write_text('never run')
        cmd.chmod(0o700)
        (private / 'node').symlink_to(cmd)
        (private / 'broken-private-link').symlink_to(private / 'gone')
        self.env['PATH'] += f':{private}:{alias}:{private}:{private}/gone:{cmd}'
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('entries=7 unique_dirs=3', text)
        self.assertIn('duplicates=2', text)
        self.assertIn('node=1,2,3', text)
        self.assertIn('WARN PATH[4]: same directory as PATH[3]', text)
        self.assertIn('WARN PATH[5]: same directory as PATH[3]', text)
        self.assertIn('WARN PATH[6]: missing directory', text)
        self.assertIn('WARN PATH[7]: not a directory', text)
        self.assertIn('WARN PATH[3]: dangling links=1', text)
        self.assertNotIn(str(self.home), text)
        self.assertNotIn('private-', text)

    def test_path_unsafe_components_and_incomplete_scan(self):
        public = self.home / 'shared'
        public.mkdir()
        public.chmod(0o777)
        self.env['PATH'] += f'::relative-private:{public}'
        original = os.scandir
        def guarded(directory):
            if Path(directory) == public:
                raise PermissionError('private scan error')
            return original(directory)
        with patch('os.scandir', guarded):
            status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('WARN PATH[3]: empty', text)
        self.assertIn('WARN PATH[4]: relative', text)
        self.assertIn('WARN PATH[5]: world-writable', text)
        self.assertIn('UNKNOWN PATH[5]:', text)
        self.assertNotIn('private', '\n'.join(line for line in text.splitlines() if 'PATH[' in line))

    def test_path_unknown_directory_does_not_abort_lookup(self):
        loop = self.home / 'private-loop'
        loop.symlink_to(loop)
        self.env['PATH'] = f'{loop}:' + self.env['PATH']
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('UNKNOWN PATH[1]: directory metadata unavailable', text)
        self.assertIn('PASS node: PATH selects expected entry', text)
        self.assertNotIn('private-loop', text)

    def test_unset_path_is_not_a_current_directory_inventory(self):
        del self.env['PATH']
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        self.assertIn('WARN PATH: unset', text)
        self.assertIn('PATH inventory: entries=0 unique_dirs=0', text)
        self.assertIn('FAIL node: not found on inherited PATH', text)

    def test_path_version_comparison_respects_tool_and_multiple_versions(self):
        self.config.write_text(self.config.read_text() + 'lean=["4.36.0","4.35.0"]\n')
        for name in ('node/24.13.1/bin', 'lean/4.35.0/lean-bin', 'node/24.22.3/bin'):
            directory = self.data / 'installs' / name
            directory.mkdir(parents=True, exist_ok=True)
            self.env['PATH'] += ':' + str(directory)
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('WARN PATH[3]: node differs from global mise declaration', text)
        self.assertNotIn('WARN PATH[4]', text)
        self.assertNotIn('WARN PATH[5]', text)
        self.assertIn('mise_dirs=3', text)

    def test_old_package_shadow_warns_without_reading_its_metadata(self):
        old = self.data / 'installs/node/24.13.1'
        command = old / 'bin/openwiki'
        command.parent.mkdir(parents=True)
        command.write_text('#!/bin/sh\nexit 99\n'); command.chmod(0o700)
        meta = old / 'lib/node_modules/openwiki/package.json'
        meta.parent.mkdir(parents=True)
        meta.write_text(json.dumps({'name':'openwiki','version':'0.6.1'}))
        self.env['PATH'] = str(command.parent)+':'+self.env['PATH']
        shadow_metadata = meta.resolve()
        original = Path.read_text

        def guarded(path, *args, **kwargs):
            if path.resolve() == shadow_metadata:
                self.fail('shadowing package metadata must not be read')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'read_text', guarded):
            status, text = self.run_doctor()
        self.assertEqual(status, 0)
        self.assertIn('WARN openwiki: another PATH entry takes precedence', text)
        self.assertNotIn(str(old), text)

    def test_node_install_precedence_may_be_project_override(self):
        project_node = self.data / 'installs/node/22.0.0/bin/node'
        project_node.parent.mkdir(parents=True)
        project_node.symlink_to(self.node)
        self.env['PATH'] = f'{project_node.parent}:{self.env["PATH"]}'
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('WARN node: another PATH entry takes precedence', text)
        self.assertIn('UNKNOWN scope: project overrides', text)
        self.assertNotIn(str(project_node), text)

    def test_node_shims_are_checked_individually(self):
        (self.shim.parent / 'npm').unlink()
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        self.assertIn('FAIL npm: mise shim missing', text)
        self.assertIn('PASS npx: PATH selects expected entry', text)

    def test_invalid_declaration_and_broken_entry_fail(self):
        self.config.write_text('[tools]\nnode="latest"\n"npm:openwiki"="0.5.2"\n')
        self.shim.unlink(); self.shim.symlink_to(self.home / 'missing')
        status, text = self.run_doctor()
        self.assertEqual(status, 1)
        self.assertIn('invalid fixed version', text)
        self.assertIn('mise shim missing', text)

    def test_external_metadata_not_read(self):
        meta = self.data / 'installs/npm-openwiki/0.5.2/node_modules/openwiki/package.json'
        meta.unlink(); meta.symlink_to(self.home / 'private.json')
        (self.home / 'private.json').write_text('DO NOT READ')
        original = Path.read_text
        def guarded(path, *args, **kwargs):
            if path.resolve() == self.home / 'private.json':
                raise AssertionError('private metadata read')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'read_text', guarded):
            status, text = self.run_doctor()
        self.assertEqual(status, 0)
        self.assertIn('outside managed installations; not read', text)
        self.assertNotIn('DO NOT READ', text)

    def test_entrypoint_never_creates_activation_state(self):
        result = subprocess.run([sys.executable, '-I', '-B', str(self.root/'bin/dotfiles'), 'doctor'],
                                cwd=self.home, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertIn('Summary:', result.stdout)
        self.assertFalse((self.home/'.local/state').exists())
        self.assertFalse(list(self.root.rglob('__pycache__')))
        (self.root / 'bin/check-tool-versions').unlink()
        result = subprocess.run([sys.executable, '-I', '-B', str(self.root/'bin/dotfiles'), 'doctor'],
                                cwd=self.home, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('ERROR doctor:', result.stderr)
        self.assertNotIn('ERROR doctor:', result.stdout)

    def test_incomplete_diagnostic_returns_two(self):
        (self.root / 'bin/check-tool-versions').unlink()
        status, text = self.run_doctor()
        self.assertEqual(status, 2)
        self.assertIn('could not complete', text)

    def test_lib_node_modules_layout(self):
        install = self.data / 'installs/npm-openwiki/0.5.2'
        source = install / 'node_modules/openwiki/package.json'
        target = install / 'lib/node_modules/openwiki/package.json'
        target.parent.mkdir(parents=True)
        source.rename(target)
        status, text = self.run_doctor()
        self.assertEqual(status, 0)
        self.assertIn('declared package version 0.5.2; declaration 0.5.2', text)
        self.assertNotIn('openwiki: declared package metadata unavailable', text)

    def test_both_layouts_are_checked(self):
        target = self.data / 'installs/npm-openwiki/0.5.2/lib/node_modules/openwiki/package.json'
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps({'name':'openwiki','version':'0.6.1'}))
        status, text = self.run_doctor()
        self.assertEqual(status, 0)
        self.assertIn('WARN openwiki: declared package version 0.6.1', text)

    def test_asyncapi_scoped_package_and_entry(self):
        self.config.write_text(self.config.read_text() + '"npm:@asyncapi/cli"="6.3.1"\n')
        meta = self.data / 'installs/npm-asyncapi-cli/6.3.1/lib/node_modules/@asyncapi/cli/package.json'
        meta.parent.mkdir(parents=True)
        meta.write_text(json.dumps({'name':'@asyncapi/cli','version':'6.3.1'}))
        for file in (self.root / 'bin/mise-cli/asyncapi', self.data / 'shims/asyncapi'):
            file.write_text('#!/bin/sh\nexit 99\n')
            file.chmod(0o700)
        status, text = self.run_doctor()
        self.assertEqual(status, 0)
        self.assertIn('PASS asyncapi: PATH selects expected entry', text)
        self.assertIn('declared package version 6.3.1; declaration 6.3.1', text)


    def migrated_fixture(self):
        self.config.write_text(self.config.read_text() + '"npm:@googleworkspace/cli"="0.22.5"\n')
        base = self.data / 'installs/npm-googleworkspace-cli/0.22.5/lib/node_modules/@googleworkspace/cli'
        base.mkdir(parents=True)
        (base / 'package.json').write_text(json.dumps(dict(name='@googleworkspace/cli', version='0.22.5', bin={'gws':'run.js'})))
        target = base / 'run.js'
        target.write_text('must never execute'); target.chmod(0o700)
        entry = base.parents[3] / 'bin/gws'
        entry.parent.mkdir(); entry.symlink_to(target)
        for entry in (self.root / 'bin/mise-cli/gws', self.data / 'shims/gws'):
            entry.write_text('#!/bin/sh\nexit 99\n'); entry.chmod(0o700)
        return base

    def test_migrated_package_entry_without_execution(self):
        self.migrated_fixture()
        status, text = self.run_doctor()
        self.assertEqual(status, 0)
        self.assertIn('PASS gws: PATH selects expected entry', text)
        self.assertIn('PASS gws: installed entry matches package mapping', text)

    def test_scoped_npm_bin_wrapper_needs_package_target(self):
        base = self.migrated_fixture()
        (base.parents[3] / 'bin/gws').unlink()
        new = base.parents[3] / 'node_modules/@googleworkspace/cli'
        new.parent.mkdir(parents=True)
        base.rename(new)
        entry = new.parents[1] / '.bin/gws'
        entry.parent.mkdir()
        entry.write_text('#!/bin/sh\nexit 99\n')
        entry.chmod(0o700)
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('PASS gws: installed wrapper and package command target exist', text)
        (new / 'run.js').unlink()
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        self.assertIn('FAIL gws: installed entry missing', text)

    def test_missing_npm_install_and_shim_despite_repo_wrapper(self):
        self.config.write_text(self.config.read_text() + '"npm:sql-cli"="0.6.2"\n')
        shutil.copy(self.wrapper, self.wrapper.parent / 'mssql')
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        self.assertIn('FAIL mssql: mise shim missing', text)
        self.assertIn('WARN mssql: declared installation directory not found; repo wrapper has no usable shim', text)

    def test_migrated_wrong_entry_fails(self):
        base = self.migrated_fixture()
        entry = base.parents[3] / 'bin/gws'
        entry.unlink(); entry.symlink_to(self.node)
        status, text = self.run_doctor()
        self.assertEqual(status, 1)
        self.assertIn('FAIL gws: installed entry missing or does not match', text)

    def test_migrated_metadata_escape_not_read(self):
        base = self.migrated_fixture()
        meta = base / 'package.json'
        meta.unlink()
        secret = self.home / 'private.json'
        secret.write_text('DO NOT READ'); meta.symlink_to(secret)
        original = Path.read_text
        def guarded(path, *args, **kwargs):
            if path.resolve() == secret:
                raise AssertionError('private metadata read')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'read_text', guarded):
            status, text = self.run_doctor()
        self.assertEqual(status, 0)
        self.assertIn('outside managed installations; not read', text)

    def test_bundled_corepack_invalid_inventory(self):
        (self.root / 'mise/retained-cli.toml').write_text('[current_corepack]\nnode_version="../../private"\nversion="0.36.0"\n')
        status, text = self.run_doctor()
        self.assertEqual(status, 1)
        self.assertIn('invalid inventory; installations not inspected', text)

    def test_bundled_corepack_shim_and_activated_node_entry(self):
        (self.root / 'mise/retained-cli.toml').write_text('[current_corepack]\nnode_version="24.22.3"\nversion="0.36.0"\n')
        package = self.node.parent.parent / 'lib/node_modules/corepack'
        package.mkdir(parents=True)
        (package / 'package.json').write_text(json.dumps(dict(name='corepack', version='0.36.0', bin='corepack.js')))
        target = package / 'corepack.js'
        target.write_text('must never execute')
        target.chmod(0o700)
        (self.node.parent / 'corepack').symlink_to(target)
        (self.shim.parent / 'corepack').symlink_to(target)
        self.env['PATH'] = f'{self.wrapper.parent}:{self.shim.parent}'
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('PASS corepack: retained package version 0.36.0', text)
        self.assertIn('PASS corepack: PATH selects expected entry: mise/shims/corepack', text)
        self.env['PATH'] = f'{self.wrapper.parent}:{self.node.parent}:{self.shim.parent}'
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('PASS corepack: PATH selects declared installation entry', text)

    def install_pnpm(self, *, storage='pnpm', wrappers=False):
        protected = self.root / 'bin/mise-only'
        protected.mkdir()
        shutil.copy(ROOT / 'bin/mise-only/pnpm', protected)
        self.env['PATH'] = f'{protected}:{self.env["PATH"]}'
        self.config.write_text(self.config.read_text() + 'pnpm="10.34.9"\n')
        install = self.data / 'installs' / storage / '10.34.9'
        package = install / 'node_modules/pnpm'
        (package / 'bin').mkdir(parents=True)
        bins = {'pnpm': 'bin/pnpm.cjs', 'pnpx': 'bin/pnpx.cjs'}
        (package / 'package.json').write_text(json.dumps(dict(name='pnpm', version='10.34.9', bin=bins)))
        entry_dir = install / ('node_modules/.bin' if wrappers else 'bin')
        entry_dir.mkdir()
        for name, relative in bins.items():
            target = package / relative
            target.write_text('must never execute')
            target.chmod(0o700)
            shim = self.data / 'shims' / name
            shim.write_text('#!/bin/sh\nexit 99\n')
            shim.chmod(0o700)
            entry = entry_dir / name
            if wrappers:
                entry.write_text(f'#!/bin/sh\nexec node "$(dirname "$0")/../pnpm/{relative}" "$@"\n')
                entry.chmod(0o700)
            else:
                entry.symlink_to(target)
        return package, entry_dir

    def test_pnpm_long_name_copy_cannot_satisfy_short_name_declaration(self):
        self.install_pnpm(storage='npm-pnpm')
        status, text = self.run_doctor()
        self.assertEqual(status, 1)
        self.assertIn('FAIL pnpm: declared installation directory not found', text)
        self.assertNotIn('PASS pnpm: declared package version', text)
        self.assertNotIn('PASS pnpx: declared package version', text)

    def test_pnpm_short_name_symlink_entries(self):
        _, entries = self.install_pnpm()
        self.env['PATH'] = f'{self.root}/bin/mise-only:{entries}:{self.env["PATH"]}'
        status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        for name in ('pnpm', 'pnpx'):
            self.assertIn(f'PASS {name}: installed entry matches package mapping', text)
        self.assertIn('PASS pnpm: PATH selects expected entry: repo/bin/mise-only/pnpm', text)
        self.assertIn('PASS pnpx: PATH selects declared installation entry', text)

    def test_pnpm_regular_wrappers_and_path_override(self):
        _, entries = self.install_pnpm(wrappers=True)
        override = self.home / 'override'
        override.mkdir()
        (override / 'pnpm').symlink_to(entries / 'pnpm')
        self.env['PATH'] = f'{override}:{entries}:{self.env["PATH"]}'
        status, text = self.run_doctor()
        self.assertEqual(status, 1, text)
        for name in ('pnpm', 'pnpx'):
            self.assertIn(f'PASS {name}: installed wrapper and package command target', text)
        self.assertIn('FAIL pnpm: PATH bypasses required mise-only entry', text)
        self.assertIn('PASS pnpx: PATH selects declared installation entry', text)

    def test_pnpx_requires_own_package_command_mapping(self):
        package, _ = self.install_pnpm()
        metadata = package / 'package.json'
        value = json.loads(metadata.read_text())
        value['bin'] = 'bin/pnpm.cjs'
        metadata.write_text(json.dumps(value))
        status, text = self.run_doctor()
        self.assertEqual(status, 1)
        self.assertIn('FAIL pnpx: package command mapping missing', text)
        self.assertIn('PASS pnpm: installed entry matches package mapping', text)

    def test_pnpx_requires_installed_entry_and_shim(self):
        _, entries = self.install_pnpm(wrappers=True)
        (entries / 'pnpx').unlink()
        (self.data / 'shims/pnpx').unlink()
        status, text = self.run_doctor()
        self.assertEqual(status, 1)
        self.assertIn('FAIL pnpx: installed entry missing or does not match', text)
        self.assertIn('FAIL pnpx: mise shim missing', text)
        self.assertIn('PASS pnpm: installed wrapper and package command target', text)

    def test_pnpm_metadata_from_another_installation_is_never_read(self):
        package, _ = self.install_pnpm()
        metadata = package / 'package.json'
        outside = self.data / 'installs/pnpm/10.33.2/package.json'
        outside.parent.mkdir()
        outside.write_text(metadata.read_text())
        metadata.unlink()
        metadata.symlink_to(outside)
        original = Path.read_text

        def guarded(path, *args, **kwargs):
            if path.resolve() == outside.resolve():
                raise AssertionError('metadata from another installation read')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'read_text', guarded):
            status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        self.assertIn('UNKNOWN pnpm: declared package metadata outside declared installation; not read', text)
        self.assertIn('UNKNOWN pnpx: declared package metadata outside declared installation; not read', text)

    def test_pnpm_metadata_redirect_to_another_file_inside_installation_is_never_read(self):
        package, _ = self.install_pnpm()
        metadata = package / 'package.json'
        redirected = package / 'private.json'
        metadata.rename(redirected)
        metadata.symlink_to(redirected)
        original = Path.read_text

        def guarded(path, *args, **kwargs):
            if path.resolve() == redirected.resolve():
                raise AssertionError('metadata redirected to another file')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'read_text', guarded):
            status, text = self.run_doctor()
        self.assertEqual(status, 0, text)
        for name in ('pnpm', 'pnpx'):
            self.assertIn(f'UNKNOWN {name}: declared package metadata redirected; not read', text)


if __name__ == '__main__':
    unittest.main()

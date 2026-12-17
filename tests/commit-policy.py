#!/usr/bin/env python3
"""Check staged policy in temporary Git repos, without installing tools."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PIN = '[tools]\nexample = { version = "1.2.3", checksum = "sha256:' + 'ab' * 32 + '" }\n'


class CommitPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='dotfiles-policy-test-')
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.env = {'HOME': str(self.repo), 'PATH': '/usr/bin:/bin',
                    'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
                    'TMPDIR': tempfile.gettempdir()}
        self.git('init', '-q')
        self.git('config', 'user.name', 'Policy test')
        self.git('config', 'user.email', 'policy@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.write('bin/dotfiles', "FILES = {'home.nix'}\n", stage=True)
        self.write('nix/home.nix', '{}\n', stage=True)
        self.write('mise/tools.toml', PIN, stage=True)
        self.git('commit', '-qm', 'baseline')

    def git(self, *args):
        return subprocess.check_output(['/usr/bin/git', *args], cwd=self.repo, env=self.env)

    def write(self, name, text, stage=False):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if stage:
            self.git('add', '--', name)

    def policy(self, ok=True, message=''):
        before = self.git('status', '--porcelain')
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'bin/check-supply-chain')],
                                cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        self.assertIn(message, result.stdout + result.stderr)
        self.assertEqual(self.git('status', '--porcelain'), before)

    def test_normal_commit_ignores_unstaged_and_untracked_drafts(self):
        self.write('README.md', 'docs update\n', stage=True)
        self.write('mise/tools.toml', '[tools]\nexample = "latest"\n')
        self.write('nix/untracked.nix', 'draft')
        self.policy()

    def test_staged_floating_version_cannot_hide_behind_worktree_pin(self):
        self.write('mise/tools.toml', PIN.replace('1.2.3', 'lts'), stage=True)
        self.write('mise/tools.toml', PIN)
        self.policy(False, 'example')

    def test_empty_version_array_is_rejected(self):
        self.write('mise/tools.toml', '[tools]\nexample = []\n', stage=True)
        self.policy(False, 'example')

    def test_checksum_removal_or_empty_value_is_rejected(self):
        for declaration in ('"1.2.4"', '{ version = "1.2.4", checksum = "" }'):
            with self.subTest(declaration=declaration):
                self.write('mise/tools.toml', '[tools]\nexample = ' + declaration + '\n', stage=True)
                self.policy(False, 'checksum')

    def test_version_and_checksum_update_is_allowed(self):
        self.write('mise/tools.toml', PIN.replace('1.2.3', '1.2.4').replace('ab' * 32, 'cd' * 32), stage=True)
        self.write('nix/home.nix', '{ description = "normal edit"; }\n', stage=True)
        self.policy()

    def test_tool_deletion_is_allowed(self):
        self.write('mise/tools.toml', '[tools]\n', stage=True)
        self.policy()

    def test_move_preserves_checksum_requirement(self):
        self.git('mv', 'mise/tools.toml', 'mise/renamed.toml')
        self.write('mise/renamed.toml', '[tools]\nexample = "1.2.3"\n', stage=True)
        self.policy(False, 'checksum')

    def test_extra_nix_file_is_rejected_without_reading_contents(self):
        (self.repo / 'nix/extra.nix').write_bytes(b'\xff\x00')
        self.git('add', '--', 'nix/extra.nix')
        self.policy(False, 'allowlist')

    def test_nix_symlink_is_rejected(self):
        path = self.repo / 'nix/home.nix'
        path.unlink()
        path.symlink_to('/nonexistent/private')
        self.git('add', '--', 'nix/home.nix')
        self.policy(False, 'regular file')

    def test_whitelist_update_must_be_staged_with_new_module(self):
        self.write('bin/dotfiles', "FILES = {'home.nix', 'new.nix'}\n")
        self.write('nix/new.nix', '{}\n', stage=True)
        self.policy(False, 'allowlist')
        self.git('add', '--', 'bin/dotfiles')
        self.policy()

    def test_missing_whitelisted_file_is_rejected(self):
        self.git('rm', '--', 'nix/home.nix')
        self.policy(False, 'allowlist')

    def test_initial_commit_has_no_baseline(self):
        self.git('update-ref', '-d', 'HEAD')
        self.policy()


if __name__ == '__main__':
    unittest.main()

"""Offline tests with disposable indexes and synthetic identities only."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / 'bin/check-public-commit'
EMAIL = '12345+sample-user@users.noreply.github.com'


class PublicCommitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='public commit ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / 'checkout'
        self.env = dict(HOME=str(self.home), PATH='/usr/bin:/bin', GIT_CONFIG_NOSYSTEM='1',
                        GIT_CONFIG_GLOBAL='/dev/null', GIT_TEMPLATE_DIR='', GIT_OPTIONAL_LOCKS='0',
                        TMPDIR=str(self.home))
        self.repo.mkdir()
        self.git('init', '-q')
        shutil.copyfile(ROOT / '.gitignore', self.repo / '.gitignore')
        (self.repo / 'git').mkdir()
        for name in ('public', 'personal', 'work', 'ssh-github'):
            file = f'git/{name}.conf'
            shutil.copyfile(ROOT / file, self.repo / file)
            self.git('add', '--', file)
        self.profile = self.home / '.config/dotfiles/git-public.conf'
        self.profile.parent.mkdir(parents=True, mode=0o700)
        self.write_profile(EMAIL)
        self.git('config', '--local', '--add', 'include.path', str(self.repo / 'git/public.conf'))

    def write_profile(self, email):
        self.profile.write_text(f'[user]\nname = Sample User\nemail = {email}\n')
        self.profile.chmod(0o600)

    def git(self, *args, **overrides):
        return subprocess.check_output(['/usr/bin/git', *args], cwd=self.repo,
                                       env=self.env | overrides, stderr=subprocess.PIPE)

    def check(self, ok, **overrides):
        before = self.git('ls-files', '--stage', '-z', **overrides)
        result = subprocess.run([sys.executable, '-IB', CHECK], cwd=self.repo,
                                env=self.env | overrides, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        self.assertIn('PASS:' if ok else 'FAIL:', result.stdout + result.stderr)
        for value in ('Sample User', 'private-value', 'example.invalid', 'noreply.github.com', str(self.home)):
            self.assertNotIn(value, result.stdout + result.stderr)
        self.assertEqual(before, self.git('ls-files', '--stage', '-z', **overrides))

    def test_public_profile_and_examples(self):
        for name in ('.env.example', 'docs/.env.example', 'docs/key.md', 'bin/credentials.mjs'):
            path = self.repo / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
            self.git('add', '--', name)
        (self.repo / 'git-personal.conf').touch()
        self.check(True)
        self.write_profile('sample-user@users.noreply.github.com')
        self.check(True)

    def test_wrong_author_or_committer_even_with_another_noreply(self):
        for role in ('AUTHOR', 'COMMITTER'):
            for field, value in [('NAME', 'private-value'), ('EMAIL', 'private-value@example.invalid'),
                                 ('EMAIL', '234+other@users.noreply.github.com')]:
                with self.subTest(role=role, field=field, value=value):
                    self.check(False, **{f'GIT_{role}_{field}': value})
        self.check(False, GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='user.email',
                   GIT_CONFIG_VALUE_0='private-value@example.invalid')

    def test_requires_local_profile_and_valid_noreply(self):
        for email in ('private-value@example.invalid', EMAIL + '.invalid', '123+@users.noreply.github.com'):
            self.write_profile(email)
            self.check(False)
        self.write_profile(EMAIL)
        self.profile.chmod(0o644)
        self.check(False)
        self.profile.chmod(0o600)
        self.profile.parent.chmod(0o755)
        self.check(False)
        self.profile.parent.chmod(0o700)
        self.profile.unlink()
        self.check(False)
        self.write_profile(EMAIL)
        self.git('config', '--local', '--unset-all', 'include.path')
        self.git('config', '--local', 'user.name', 'Sample User')
        self.git('config', '--local', 'user.email', EMAIL)
        self.check(False)

    def test_profile_symlink_is_rejected(self):
        target = self.home / 'private-value'
        self.profile.rename(target)
        self.profile.symlink_to(target)
        self.check(False)

    def test_ignored_and_force_added_paths(self):
        for name in ('git-personal.conf', 'git-public.conf', 'git-work.conf', 'ssh-git.conf',
                     'gitnexus.json', 'gitnexus-runtime.json', 'openviking.json', 'android-avd',
                     'obsidian-vault.path', 'cortex-mcp-server.path', 'local.env', '.env',
                     '.env.production', 'secrets.zsh', 'monorepo-test-env.zsh', 'key.pem',
                     'test.key', 'test.p12', 'test.pfx', 'private-backup/data',
                     '.config/dotfiles/extra', '.config/dotfiles-local-tools/extra', 'git/other.conf'):
            with self.subTest(name=name):
                rel = name if name.startswith('git/') else 'private-value/' + name
                path = self.repo / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                self.git('check-ignore', '--', rel)
                self.git('add', '-f', '--', rel)
                path.unlink()  # The proposed index still contains it.
                self.check(False)
                self.git('update-index', '--force-remove', '--', rel)
        self.check(True)

    def test_alternate_index_and_symlink(self):
        name = 'private-value\ncopy/GIT-PUBLIC.CONF'
        path = self.repo / name
        path.parent.mkdir()
        path.symlink_to('missing')
        index = str(self.home / 'alternate-index')
        self.git('add', '-f', '--', name, GIT_INDEX_FILE=index)
        self.check(False, GIT_INDEX_FILE=index)
        self.check(True)


if __name__ == '__main__':
    unittest.main()

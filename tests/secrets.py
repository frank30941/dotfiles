"""Run the pinned scanner offline on disposable Git repos with synthetic data."""
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCANNER = runpy.run_path(str(ROOT / 'bin/dotfiles-secrets'))
# Build a deliberately invalid fixture in memory. No usable credential is stored.
SAMPLE = b'gh' + b'p_' + b'aB1cD2eF3gH4iJ5kL6mN7oP8qR9sT0uV1wX2'
LEAK = b'example = "' + SAMPLE + b'"\n'
CLEAN = b'ordinary text\n'


class SecretTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = SCANNER['scanner']()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='scanner fixture ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / 'checkout'
        self.repo.mkdir()
        self.env = dict(PATH='/usr/bin:/bin', HOME=str(self.home), TMPDIR=str(self.home),
                        GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_TEMPLATE_DIR='',
                        GIT_AUTHOR_NAME='Fixture', GIT_AUTHOR_EMAIL='fixture@example.invalid',
                        GIT_COMMITTER_NAME='Fixture', GIT_COMMITTER_EMAIL='fixture@example.invalid')
        self.git('init', '-q')
        self.git('config', 'core.hooksPath', '/dev/null')
        for name in ('bin/dotfiles', 'bin/dotfiles-secrets', 'mise/gitleaks/mise.toml'):
            self.write(name, (ROOT / name).read_bytes())
        self.link = self.home / self.tool.relative_to(Path.home())
        self.link.parent.mkdir(parents=True)
        self.link.symlink_to(self.tool)

    def git(self, *args):
        return subprocess.check_output(['/usr/bin/git', *args], cwd=self.repo,
                                       env=self.env, stderr=subprocess.PIPE)

    def write(self, name, data, stage=False):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if stage:
            self.git('add', '--', name)

    def check(self, mode, status, **extra):
        before = self.git('ls-files', '--stage', '-z')
        result = subprocess.run([sys.executable, '-IB', self.repo / 'bin/dotfiles', 'secrets', mode],
                                cwd=self.repo, env=self.env | extra, capture_output=True)
        output = result.stdout + result.stderr
        self.assertNotIn(SAMPLE, output)
        self.assertNotIn(b'private-example', output)
        self.assertEqual(result.returncode, status, output.decode())
        self.assertEqual(self.git('ls-files', '--stage', '-z'), before)
        return output

    def test_index_not_worktree_and_no_local_suppression(self):
        self.check('staged', 0)
        self.write('private-example.txt', LEAK.rstrip() + b' # gitleaks:allow\n', True)
        self.write('private-example.txt', CLEAN)
        self.assertIn(b'github-pat', self.check('staged', 1, GITLEAKS_CONFIG='/missing'))
        self.check('current', 0)
        self.git('add', '--', 'private-example.txt')
        self.write('private-example.txt', LEAK)
        self.check('staged', 0)
        self.check('current', 1)

    def test_alternate_index(self):
        self.write('alternate.txt', LEAK)
        index = str(self.home / 'alternate index')
        subprocess.run(['/usr/bin/git', 'add', '--', 'alternate.txt'], cwd=self.repo,
                       env=self.env | {'GIT_INDEX_FILE': index}, check=True, capture_output=True)
        self.check('staged', 1, GIT_INDEX_FILE=index)
        self.check('staged', 0)

    def test_exact_exceptions(self):
        for name, prefix in (('tests/openviking-vendor.py', b'"credentials.mjs":'),
                             ('experiments/agent-queue/go.sum', b'go.temporal.io/api v1.63.5 h1:')):
            with self.subTest(name=name):
                line, = (row for row in (ROOT / name).read_bytes().splitlines()
                         if row.lstrip().startswith(prefix))
                self.write(name, line + b'\n', True)
                self.assertIn(b'1 reviewed', self.check('staged', 0))
                self.write(name, line + b'\n' + LEAK, True)
                self.check('staged', 1)
                offset = line.index(b'h1:') + 3 if name.endswith('.sum') else line.index(b': "') + 3
                changed = line[:offset] + b'9' + line[offset + 1:]
                self.assertNotEqual(changed, line)
                self.write(name, changed + b'\n', True)
                self.check('staged', 1)
                self.write(name, line + b'\n', True)
                self.write('other.txt', line + b'\n', True)
                self.check('staged', 1)
                self.write('other.txt', CLEAN, True)
                self.write(name, CLEAN, True)

    def test_history_includes_deleted_and_other_refs(self):
        self.write('data', CLEAN, True)
        self.git('commit', '-qm', 'fixture base')
        self.write('data', LEAK, True)
        self.git('commit', '-qm', 'fixture only')
        self.git('rm', '-q', '--', 'data')
        self.git('commit', '-qm', 'fixture deletion')
        self.git('checkout', '-q', '-b', 'clean', 'HEAD~2')
        self.check('current', 0)
        self.check('history', 1)
        self.check('all', 1)

    def test_untracked_ignored_and_external_link(self):
        self.write('.gitignore', b'ignored.txt\n')
        self.write('ignored.txt', LEAK)
        outside = self.home / 'outside'
        outside.write_bytes(LEAK)
        (self.repo / 'link').symlink_to(outside)
        self.check('current', 0)
        self.write('untracked.txt', LEAK)
        self.check('current', 1)

    def test_no_fallback_or_download(self):
        self.link.unlink()
        self.check('staged', 2)
        self.assertFalse(self.link.exists())
        self.link.write_text('not the pinned binary')
        self.check('current', 2)
        self.check('invalid', 2)


if __name__ == '__main__':
    unittest.main()

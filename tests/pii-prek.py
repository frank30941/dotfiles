"""Run the real local prek hooks only in a disposable Git checkout."""
import ast
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
fixtures = runpy.run_path(str(ROOT / 'tests/pii.py'))


class PrekTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures['PiiTests'].setUpClass()

    def setUp(self):
        case = fixtures['PiiTests']()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.repo, self.git = case.repo, case.git
        self.env = case.env
        self.env.update(PATH=str(Path(sys.executable).parent) + ':/usr/bin:/bin',
                        PREK_HOME=str(case.home / 'cache'))
        self.git('config', '--unset', 'core.hooksPath')
        profile = case.home / '.config/dotfiles/git-public.conf'
        profile.parent.mkdir(parents=True, mode=0o700)
        profile.write_text('[user]\nname = Hidden-Marker\nemail = ' + fixtures['PUBLIC'] + '\n')
        profile.chmod(0o600)
        self.git('config', '--local', 'include.path', str(profile))
        for name in ('.pre-commit-config.yaml', 'bin/check-commit-message', 'bin/check-supply-chain',
                     'bin/check-tool-versions'):
            shutil.copyfile(ROOT / name, self.repo / name)
        # Seed only the staged allowlist and inert placeholders before enabling hooks.
        tree = ast.parse((self.repo / 'bin/dotfiles').read_text())
        files = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                     and getattr(n.targets[0], 'id', '') == 'FILES')
        for name in files:
            target = self.repo / 'nix' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        self.git('add', '-f', '--', 'bin/dotfiles', 'nix', '.pre-commit-config.yaml')
        self.git('commit', '-qm', 'fixture')
        prek = shutil.which('prek')
        self.assertIsNotNone(prek, 'Run with the reviewed prek binary on PATH')
        for stage in ('pre-commit', 'commit-msg'):
            subprocess.run([prek, 'install', '--hook-type', stage], cwd=self.repo, env=self.env,
                           check=True, capture_output=True, timeout=20)

    def attempt(self, content, subject, expected=None):
        before = self.git('rev-parse', 'HEAD')
        (self.repo / 'fixture').write_text(content)
        self.git('add', '--', 'fixture')
        result = subprocess.run(['/usr/bin/git', 'commit', '-qm', subject], cwd=self.repo,
                                env=self.env, capture_output=True, timeout=45)
        output = (result.stdout + result.stderr).decode()
        for value in (fixtures['EMAIL'], fixtures['ADDRESS'], fixtures['PUBLIC']):
            self.assertNotIn(value, output)
        self.assertEqual(result.returncode == 0, expected is None, output)
        self.assertEqual(before == self.git('rev-parse', 'HEAD'), expected is not None)
        if expected:
            self.assertIn(expected, output)

    def test_git_commit(self):
        subject = '✨ Add synthetic fixture'
        self.attempt(fixtures['EMAIL'], subject, 'BLOCK staged')
        self.attempt('clean', subject + '\n\n' + fixtures['EMAIL'], 'BLOCK message')
        self.attempt('clean', subject + ' ' + fixtures['ADDRESS'], 'REVIEW message')
        self.attempt('clean', 'missing emoji', 'Gitmoji')
        self.attempt('clean', subject)


if __name__ == '__main__':
    unittest.main()

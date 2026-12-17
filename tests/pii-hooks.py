"""Exercise message and pre-push checks offline, without invoking git push."""
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import unittest

FIXTURE = runpy.run_path(str(Path(__file__).with_name('pii.py')))
ROOT = FIXTURE['ROOT']
EMAIL = FIXTURE['EMAIL']
ADDRESS = FIXTURE['ADDRESS']
ZERO = '0' * 40
BRANCH = 'refs/heads/hidden-marker'


def update(tip, base=ZERO, ref=BRANCH):
    local = '(delete)' if tip == ZERO else ref
    return f'{local} {tip} {ref} {base}\n'


class HookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        FIXTURE['PiiTests'].setUpClass()

    def setUp(self):
        fixture = FIXTURE['PiiTests']()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.git, self.write = fixture.git, fixture.write
        self.repo, self.env = fixture.repo, fixture.env
        self.env['PATH'] = f'{Path(sys.executable).parent}:/usr/bin:/bin'
        for name in ('bin/pii_push.py', 'bin/pre-push'):
            shutil.copy(ROOT / name, self.repo / name)

    def commit(self, message='fixture', **extra):
        self.git('commit', '--allow-empty', '-qm', message, **extra)
        return self.git('rev-parse', 'HEAD').decode().strip()

    def check(self, decision, data='', *, hook=False, message=None, rule=None):
        if hook:
            command = ['bin/pre-push', 'origin', 'hidden-marker']
        else:
            command = [sys.executable, '-IB', 'bin/dotfiles', 'pii']
            command += ['push'] if message is None else ['message', message]
        result = subprocess.run(command, cwd=self.repo, env=self.env, input=data,
                                text=True, capture_output=True, timeout=30)
        output = result.stdout + result.stderr
        for value in ('hidden-marker', self.env['HOME'], ADDRESS, FIXTURE['PUBLIC'], 'Traceback'):
            self.assertNotIn(value.lower(), output.lower())
        if hook and decision != 'ALLOW':
            self.assertGreater(result.returncode, 0, output)
        else:
            self.assertEqual(result.returncode, FIXTURE['CODES'][decision], output)
        self.assertIn(decision, output)
        if rule:
            self.assertIn(rule, output)

    def test_message_body_and_review(self):
        path = self.repo / '.git/COMMIT_EDITMSG'
        path.write_text('fixture\n')
        self.check('ALLOW', message='.git/COMMIT_EDITMSG')
        path.write_text(f'fixture\n\n{EMAIL}\n')
        self.check('BLOCK', message=path, rule='PII-001')
        self.assertEqual(path.read_text(), f'fixture\n\n{EMAIL}\n')
        path.write_text(ADDRESS)
        self.check('REVIEW', message=path, rule='PII-007')

    def test_message_unavailable_or_symlink(self):
        path = self.repo / '.git/COMMIT_EDITMSG'
        self.check('ERROR', message=path)
        target = self.repo.parent / 'hidden-marker'
        target.write_text('fixture')
        path.symlink_to(target)
        self.check('ERROR', message=path)

    def test_new_branch_includes_ancestors_incremental_ignores_unchanged_files(self):
        self.write('old', EMAIL, True)
        base = self.commit(EMAIL)
        self.write('new', 'fixture', True)
        tip = self.commit()
        self.check('ALLOW', update(tip, base))
        self.check('ALLOW', update(tip, base), hook=True)
        self.check('BLOCK', update(tip), rule='PII-001')
        self.check('BLOCK', update(tip, 'a' * 40), rule='PII-001')
        self.check('ALLOW', update(ZERO, tip), hook=True)

    def test_deleted_between_commits_and_multiple_refs(self):
        base = self.commit()
        self.write('hidden-marker', EMAIL, True)
        self.commit()
        self.git('rm', '-q', '--', 'hidden-marker')
        tip = self.commit()
        refs = update(base, ref='refs/heads/clean') + update(tip, base)
        self.check('BLOCK', refs, rule='PII-001')
        self.check('BLOCK', refs, hook=True, rule='PII-001')

    def test_remote_ref_name(self):
        tip = self.commit()
        self.check('BLOCK', update(tip, ref='refs/heads/' + EMAIL), hook=True, rule='PII-001')

    def test_existing_push_checks_still_run(self):
        base = self.commit()
        for name in ('shell/test', 'bin/mise-cli/test', 'nix/modules/zsh/test',
                     'tests/late-shell-path.py', 'tests/mise-cli.py'):
            (self.repo / name).parent.mkdir(exist_ok=True, parents=True)
            self.write(name, 'raise SystemExit(7)' if name.endswith('mise-cli.py') else '')
            self.git('add', '-f', '--', name)
        tip = self.commit()
        result = subprocess.run(['bin/pre-push'], cwd=self.repo, env=self.env, text=True,
                                input=update(tip, base), capture_output=True, timeout=30)
        self.assertIn('ALLOW', result.stdout)
        self.assertEqual(result.returncode, 7, result.stderr)

    def test_push_metadata(self):
        base = self.commit()
        tip = self.commit(EMAIL)
        self.check('BLOCK', update(tip, base), rule='PII-001')
        bad_identity = self.commit(GIT_AUTHOR_EMAIL='user@example.invalid')
        self.check('BLOCK', update(bad_identity, tip), rule='PII-009')

    def test_ref_ranges_are_independent(self):
        base = self.commit(EMAIL)
        tip = self.commit()
        refs = update(tip, base) + update(base, ref='refs/heads/new')
        self.check('BLOCK', refs, rule='PII-001')

    def test_hook_review_blocks(self):
        tip = self.commit(ADDRESS)
        self.check('REVIEW', update(tip), rule='PII-007')
        self.check('REVIEW', update(tip), hook=True, rule='PII-007')

    def test_tags(self):
        tip = self.commit()
        self.check('ALLOW', update(tip, ref='refs/tags/lightweight'))
        for tag, message, email, rule in (
                ('note', EMAIL, FIXTURE['PUBLIC'], 'PII-001'),
                ('identity', 'fixture', 'user@example.invalid', 'PII-009')):
            self.git('tag', '-a', tag, '-m', message, GIT_COMMITTER_EMAIL=email)
            oid = self.git('rev-parse', tag).decode().strip()
            self.check('BLOCK', update(oid, ref=f'refs/tags/{tag}'), hook=True, rule=rule)

    def test_malformed_or_unavailable_object(self):
        refs = update(self.commit()) + 'hidden-marker malformed\n'
        self.check('ERROR', refs)
        self.check('ERROR', refs, hook=True)
        self.check('ERROR', update('a' * 40))


if __name__ == '__main__':
    unittest.main()

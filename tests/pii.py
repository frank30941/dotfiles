"""Exercise the offline PII CLI in disposable repositories with reviewed fixtures."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "123+fixture@users.noreply.github.com"
EMAIL = 'hidden-marker@' + 'synthetic.test'
ADDRESS = '192.168.' + '73.29'
FILE = 'hidden-marker.txt'
POLICY = 'config/privacy/policy.toml'
CODES = {'ALLOW': 0, 'BLOCK': 1, 'ERROR': 2, 'REVIEW': 3}


class PiiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = runpy.run_path(str(ROOT / 'bin/dotfiles-secrets'))['scanner']()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='pii fixture ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / 'checkout'
        self.repo.mkdir()
        self.rules = self.home / '.config/dotfiles/pii-rules.json'
        self.env = dict(PATH='/usr/bin:/bin', HOME=str(self.home), TMPDIR=str(self.home),
                        GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_TEMPLATE_DIR='',
                        GIT_AUTHOR_NAME='Hidden-Marker', GIT_AUTHOR_EMAIL=PUBLIC,
                        GIT_COMMITTER_NAME='Hidden-Marker', GIT_COMMITTER_EMAIL=PUBLIC)
        self.git('init', '-q')
        self.git('config', 'core.hooksPath', '/dev/null')
        self.write('.gitignore', '/bin/\n/mise/\n/config/\n/ignored.txt\n')
        for name in ('bin/dotfiles', 'bin/dotfiles-secrets', 'bin/dotfiles-pii',
                     'bin/pii_detect.py', 'bin/pii_policy.py', 'bin/check-public-commit',
                     'mise/gitleaks/mise.toml', POLICY, 'config/privacy/gitleaks-pii.toml'):
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.link = self.home / self.tool.relative_to(Path.home())
        self.link.parent.mkdir(parents=True)
        self.link.symlink_to(self.tool)

    def git(self, *args, **extra):
        return subprocess.check_output(['/usr/bin/git', *args], cwd=self.repo,
                                       env=self.env | extra, stderr=subprocess.PIPE)

    def write(self, name, text, stage=False):
        (self.repo / name).write_text(text)
        if stage:
            self.git('add', '--', name)

    def check(self, mode, decision, *rules, private=False, **extra):
        index = Path(extra.get('GIT_INDEX_FILE', self.repo / '.git/index'))
        before = index.read_bytes() if index.exists() else None
        command = [sys.executable, '-IB', self.repo / 'bin/dotfiles', 'pii', mode]
        if private:
            command.append('--private')
        result = subprocess.run(command, cwd=self.repo, env=self.env | extra,
                                capture_output=True, text=True, timeout=30)
        output = result.stdout + result.stderr
        for value in ('hidden-marker', PUBLIC, ADDRESS, str(self.home), 'Traceback', '合成組織'):
            self.assertNotIn(value.lower(), output.lower())
        self.assertEqual(index.read_bytes() if index.exists() else None, before)
        self.assertEqual(result.returncode, CODES[decision], output)
        self.assertIn(decision, output)
        if decision != 'ERROR':
            self.assertIn('private=on' if private else 'private=off', output)
        for rule in rules:
            self.assertIn(rule, output)
        return output

    def test_partial_staging_and_redaction(self):
        self.check('staged', 'ALLOW')
        self.write(FILE, f'header\n{EMAIL} # gitleaks:allow\n', True)
        self.write(FILE, 'user@example.invalid\n')
        output = self.check('staged', 'BLOCK', 'PII-001', GITLEAKS_CONFIG='/missing')
        self.assertRegex(output, r'BLOCK staged path-id=[0-9a-f]{12} line=2 rule=PII-001')
        self.check('current', 'ALLOW')
        self.git('add', '--', FILE)
        self.write(FILE, EMAIL)
        self.check('staged', 'ALLOW')
        self.check('current', 'BLOCK', 'PII-001')

    def test_alternate_index(self):
        self.write(FILE, EMAIL)
        index = str(self.home / 'alternate index')
        self.git('add', '--', FILE, GIT_INDEX_FILE=index)
        self.check('staged', 'BLOCK', 'PII-001', GIT_INDEX_FILE=index)
        self.check('staged', 'ALLOW')

    def test_untracked_ignored_and_links(self):
        self.write('ignored.txt', EMAIL)
        (self.home / 'outside').write_text(EMAIL)
        (self.repo / 'link').symlink_to('../outside')
        self.check('current', 'ALLOW')
        (self.repo / FILE).symlink_to('/Users/' + 'hidden-marker/data')
        self.check('current', 'BLOCK', 'PII-002')
        self.write('untracked', '~/.ssh/' + 'id_ed25519')
        self.check('current', 'BLOCK', 'PII-005')

    def test_filename_in_direct_tree_ref(self):
        self.write(EMAIL, '', True)
        self.assertIn('line=0', self.check('staged', 'BLOCK', 'PII-001'))
        tree = self.git('write-tree').decode().strip()
        self.git('update-ref', 'refs/snapshots/fixture', tree)
        self.assertIn('line=0', self.check('current', 'BLOCK', 'PII-001'))
        self.check('history', 'BLOCK', 'PII-001')

    def test_private_filename(self):
        self.write('hidden-marker.pem', EMAIL, True)
        self.write('pii-rules.json', EMAIL, True)
        self.git('commit', '-qm', 'fixture')
        self.write('pii-rules.json', EMAIL + '\n', True)
        output = self.check('all', 'BLOCK', 'rule=private-path')
        self.assertEqual(output.count('rule=private-path'), 5)
        self.assertNotIn('PII-001', output)

    def test_mixed_line_and_newline_filename(self):
        self.write(FILE, f'{PUBLIC} user@example.invalid localhost $HOME\n', True)
        self.check('staged', 'ALLOW')
        self.write(FILE, f'{PUBLIC} {EMAIL}\r\n', True)
        self.check('staged', 'BLOCK', 'line=1 rule=PII-001')
        name = 'prefix\n' + EMAIL
        self.write(name, '', True)
        label = sha256(name.encode()).hexdigest()[:12]
        self.check('staged', 'BLOCK', f'path-id={label} line=0 rule=PII-001')

    def test_quoted_noreply(self):
        self.write(FILE, f"'{PUBLIC}'", True)
        self.check('staged', 'ALLOW')
        self.write(FILE, f"'{PUBLIC}' '{EMAIL}'", True)
        self.check('staged', 'BLOCK', 'PII-001')

    def test_ssh_path_skips_private_contents(self):
        (self.repo / '.ssh').mkdir()
        name = '.ssh/' + 'id_ed25519'
        self.write(name + '.pub', 'fixture', True)
        self.check('staged', 'ALLOW')
        self.write(name, EMAIL, True)
        output = self.check('staged', 'BLOCK', 'rule=private-path', 'PII-005')
        self.assertNotIn('PII-001', output)

    def test_detector_integrity_on_empty_index(self):
        config = self.repo / 'config/privacy/gitleaks-pii.toml'
        config.write_text('title = "hidden-marker"\n')
        self.check('staged', 'ERROR')
        config.unlink()
        self.check('staged', 'ERROR')

    def test_deleted_content_and_aggregate(self):
        self.write(FILE, EMAIL, True)
        self.git('commit', '-qm', 'fixture')
        self.git('rm', '-q', '--', FILE)
        self.git('commit', '-qm', 'deletion')
        self.write(FILE, ADDRESS)
        self.check('current', 'REVIEW', 'PII-007')
        self.check('history', 'BLOCK', 'PII-001')
        self.check('all', 'BLOCK', 'PII-001', 'PII-007')
        self.write('.git/shallow', self.git('rev-parse', 'HEAD').decode())
        self.check('all', 'ERROR')

    def test_commit_body_and_identity(self):
        self.git('commit', '--allow-empty', '-qm', 'fixture')
        self.check('history', 'ALLOW')
        self.git('commit', '--allow-empty', '-qm', 'fixture', '-m', EMAIL)
        self.check('history', 'BLOCK', 'PII-001')

    def test_author_email(self):
        self.git('commit', '--allow-empty', '-qm', 'fixture', GIT_AUTHOR_EMAIL='user@example.invalid')
        self.check('history', 'BLOCK', 'PII-009')

    def test_committer_email(self):
        self.git('commit', '--allow-empty', '-qm', 'fixture', GIT_COMMITTER_EMAIL='user@example.invalid')
        self.check('history', 'BLOCK', 'PII-009')

    def test_private_identifiers(self):
        self.rules.parent.mkdir(mode=0o700, parents=True)
        self.rules.write_text(json.dumps({'version': 1, 'identifiers': {
            'names': ['Hidden-Marker'], 'organizations': ['合成組織'], 'domains': ['hidden-marker.invalid'],
        }}))
        self.rules.chmod(0o600)
        self.git('commit', '--allow-empty', '-qm', 'fixture')
        self.write('plain', '合成組織\nhidden-marker.invalid\n')
        self.check('all', 'ALLOW')
        self.check('history', 'BLOCK', 'PII-003', private=True)
        self.check('current', 'BLOCK', 'PII-004', 'PII-006', private=True)

    def test_invalid_private_rules_fail_closed_only_when_requested(self):
        self.check('current', 'ERROR', private=True)
        self.rules.parent.mkdir(mode=0o700, parents=True)
        self.rules.write_text('hidden-marker')
        self.rules.chmod(0o600)
        self.check('current', 'ALLOW')
        self.check('current', 'ERROR', private=True)
        self.rules.write_text(json.dumps({'version': 1, 'identifiers': {'accounts': ['hidden-marker']}}))
        self.check('current', 'ALLOW', private=True)
        self.rules.chmod(0o644)
        self.check('current', 'ERROR', private=True)
        self.rules.chmod(0o600)
        self.rules.parent.chmod(0o755)
        self.check('current', 'ERROR', private=True)
        self.rules.parent.chmod(0o700)
        target = self.rules.rename(self.home / 'hidden-marker')
        self.rules.symlink_to(target)
        self.check('current', 'ERROR', private=True)

    def test_reviewed_email_false_positives(self):
        # Pin the reviewed examples independently of policy hashes and local edits.
        yq = 'mise where yq@' + '4.54.1'
        fixtures = {
            'docs/tools/mise-tools.md': [
                f'在新機上先檢視該設定，再執行以下指令。安裝完成後，`{yq}` 會列出 prek 使用的版本目錄。',
                yq,
            ],
            'docs/tools/pi.md': [
                'NPM_CONFIG_IGNORE_SCRIPTS=true mise install npm:@earendil-works/pi-coding-agent@'
                '1.5.0',
            ],
            'tests/public-commit.py': [
                "        for email in ('private-value@example.invalid', EMAIL + '.invalid', "
                "'123+@" "users.noreply.github.com'):",
            ],
        }
        for path, lines in fixtures.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            self.write(path, '\n'.join(lines) + '\n', True)
        self.check('staged', 'ALLOW', 'excluded=4')
        self.git('commit', '-qm', 'reviewed examples')
        self.check('history', 'ALLOW', 'excluded=4')

        # Neither a copied line nor a changed line may inherit the exception.
        copies = [line for lines in fixtures.values() for line in lines]
        self.write(FILE, '\n'.join(copies) + '\n', True)
        output = self.check('staged', 'BLOCK', 'excluded=0')
        self.assertEqual(output.count('rule=PII-001'), 4)
        self.write(FILE, 'clean\n', True)
        self.write('docs/tools/pi.md', fixtures['docs/tools/pi.md'][0].replace('1.5.0', '1.10.0') + '\n', True)
        self.check('staged', 'BLOCK', 'PII-001', 'excluded=0')
        for path, lines in fixtures.items():
            self.write(path, ''.join(f'{line} {EMAIL}\n' for line in lines), True)
        output = self.check('staged', 'BLOCK', 'excluded=0')
        self.assertEqual(output.count('rule=PII-001'), 4)

    def test_exact_exception(self):
        with (self.repo / POLICY).open('a') as policy:
            policy.write(f'\n[[exceptions]]\nrule = "PII-001"\npath = "{FILE}"\n'
                         f'sha256 = "{sha256(EMAIL.encode()).hexdigest()}"\nreason = "fixture"\n')
        self.write(FILE, EMAIL + '\n', True)
        self.check('staged', 'ALLOW')
        self.write(FILE, EMAIL + '\nother ' + EMAIL + '\n', True)
        self.check('staged', 'BLOCK', 'PII-001')
        self.write(FILE, EMAIL + '\n', True)
        self.write('other', EMAIL + '\n', True)
        self.check('staged', 'BLOCK', 'PII-001')
        self.git('commit', '-qm', 'same blob at two paths')
        self.check('history', 'BLOCK', 'PII-001')

    def test_tool_and_policy_fail_closed(self):
        self.write(FILE, EMAIL, True)
        self.write(POLICY, 'hidden-marker')
        self.check('staged', 'ERROR')
        self.write(POLICY, (ROOT / POLICY).read_text().replace('PII-001 = "BLOCK"', 'PII-001 = "ALLOW"'))
        self.check('staged', 'ERROR')
        shutil.copyfile(ROOT / POLICY, self.repo / POLICY)
        self.link.unlink()
        self.check('staged', 'ERROR')
        self.assertFalse(self.link.exists())


if __name__ == '__main__':
    unittest.main()

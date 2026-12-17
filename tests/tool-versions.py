#!/usr/bin/env python3
"""Exercise the version policy on temporary TOML; never invoke mise."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ToolVersionTests(unittest.TestCase):
    def check_config(self, content):
        with tempfile.TemporaryDirectory(prefix='dotfiles-version-test-') as directory:
            config = Path(directory) / 'tools.toml'
            config.write_text(content)
            return subprocess.run([sys.executable, '-B', str(ROOT / 'bin/check-tool-versions'), str(config)],
                                  capture_output=True, text=True)

    def test_accepts_pins_and_ignores_comments_and_other_fields(self):
        result = self.check_config('''# latest is prohibited in versions
[tools]
node = "24.13.1"
uv = ["0.13.7", "0.12.1"]
"github:owner/tool" = { version = "1.2.3", asset_pattern = "latest-build" }
[settings]
example = "latest"
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_latest_in_each_supported_declaration_shape(self):
        for declaration in ('"latest"', '{ version = "latest" }',
                            '["1.2.3", "latest"]', '[{ version = "latest" }]',
                            '"latest:24"', '"prefix:latest"', '" LATEST "'):
            with self.subTest(declaration=declaration):
                result = self.check_config('[tools]\nnode = ' + declaration + '\n')
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('tools.toml', result.stderr)
                self.assertIn('node', result.stderr)
                self.assertIn('latest', result.stderr.lower())

    def test_rejects_implicit_or_invalid_versions(self):
        for declaration in ('{}', '{ bin = "tool" }', '[]', 'true', '""'):
            with self.subTest(declaration=declaration):
                result = self.check_config('[tools]\nnode = ' + declaration + '\n')
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('node', result.stderr)

    def test_rejects_other_floating_requests(self):
        for version in ('lts', 'lts/iron', 'stable', 'nightly', '*', '24', '24.13',
                        '24.x', '^24.13.1', '~24.13.1', '>=24.0.0',
                        'prefix:24', 'ref:main', 'main', 'master'):
            with self.subTest(version=version):
                result = self.check_config(f'[tools]\nnode = "{version}"\n')
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('node', result.stderr)

    def test_accepts_full_release_and_commit_versions(self):
        for version in ('24.13.1', 'v1.2.3', '1.2.3-rc.1', '1.2.3+build.4',
                        '3.13.1t', '2026.11.10', 'ref:' + 'a1' * 20):
            with self.subTest(version=version):
                result = self.check_config(f'[tools]\nnode = "{version}"\n')
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_toml_fails(self):
        result = self.check_config('[tools\n')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('tools.toml', result.stderr)

    def test_lint_rejects_latest_in_new_nested_config(self):
        with tempfile.TemporaryDirectory(prefix='dotfiles-lint-test-') as directory:
            root = Path(directory)
            (root / 'bin').mkdir()
            for name in ('lint', 'check-tool-versions', 'dotfiles', 'dotfiles-homebrew',
                         'dotfiles-secrets', 'cortex-mcp', 'mise-only-exec'):
                shutil.copy2(ROOT / 'bin' / name, root / 'bin' / name)
            (root / 'mise/nested').mkdir(parents=True)
            shutil.copytree(ROOT / 'mise/gitleaks', root / 'mise/gitleaks')
            config = root / 'mise/nested/new-tools.toml'
            config.write_text('[tools]\n"npm:example" = "latest"\n')
            toolbin = root / 'toolbin'
            toolbin.mkdir()
            (toolbin / 'python3').symlink_to(sys.executable)
            parser = toolbin / 'nix-instantiate'
            parser.write_text('#!/bin/sh\nexit 99\n')
            parser.chmod(0o755)
            env = {'HOME': directory, 'PATH': str(toolbin) + ':/usr/bin:/bin'}
            result = subprocess.run(['/bin/zsh', '-f', str(root / 'bin/lint')],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn('new-tools.toml', result.stderr)
            self.assertIn('npm:example', result.stderr)
            config.write_text('[tools]\n"npm:example" = "1.2.3"\n')
            result = subprocess.run(['/bin/zsh', '-f', str(root / 'bin/lint')],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()

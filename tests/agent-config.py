#!/usr/bin/env python3
"""Verify the link entry point without touching the real HOME."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AgentConfigTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.codex = self.home / '.codex'
        self.pi = self.home / '.pi/agent'
        self.skill = self.codex / 'skills/zh-tw-technical-writing'
        self.skill.mkdir(parents=True)
        (self.skill / 'SKILL.md').write_text('synthetic skill; no installed content\n')
        (self.codex / 'skills/unlisted').mkdir()

    def links(self, mode, **env):
        return subprocess.run(
            [sys.executable, '-B', str(ROOT / 'bin/dotfiles-agent-links'), mode],
            env={'HOME': str(self.home), **env}, capture_output=True, text=True,
        )

    def test_links_only_the_shared_rules_and_listed_local_skill(self):
        self.assertNotEqual(self.links('check').returncode, 0)
        for _ in range(2):
            result = self.links('link')
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.links('check').returncode, 0)
        for profile in (self.codex, self.pi):
            self.assertEqual((profile / 'AGENTS.md').resolve(), ROOT / 'agent-config/AGENTS.md')
        self.assertEqual((self.pi / 'skills/zh-tw-technical-writing').resolve(), self.skill)
        self.assertFalse((self.pi / 'skills/unlisted').exists())

    def test_refuses_existing_rule_before_modifying_the_other_profile(self):
        self.pi.mkdir(parents=True)
        existing = self.pi / 'CLAUDE.md'
        existing.write_text('synthetic existing global context\n')
        self.assertNotEqual(self.links('link').returncode, 0)
        self.assertEqual(existing.read_text(), 'synthetic existing global context\n')
        self.assertFalse((self.codex / 'AGENTS.md').exists())

    def test_refuses_custom_profile_and_skips_missing_skill_without_installing(self):
        self.assertNotEqual(self.links('link', PI_CODING_AGENT_DIR='/custom').returncode, 0)
        self.assertFalse((self.codex / 'AGENTS.md').exists())
        (self.skill / 'SKILL.md').unlink()
        self.skill.rmdir()
        self.assertEqual(self.links('link').returncode, 0)
        self.assertFalse(os.path.lexists(self.pi / 'skills/zh-tw-technical-writing'))
        self.assertIn('local skill missing', self.links('check').stdout)


if __name__ == '__main__':
    unittest.main()

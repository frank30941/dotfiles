# Copyright (c) 2026 frank30941
"""Exercise isolated dotfiles links and Skills Manager deployments."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to, is_in, not_

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_fixture import PUBLIC, SAMPLE, add_sample, links, prepare


class AgentConfigTests(unittest.TestCase):
    """Regression tests for agent config."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.source = prepare(self.home)
        self.codex = self.home / ".codex"
        self.pi = self.home / ".pi/agent"

    def test_deploy_and_repeat_in_empty_profiles(self) -> None:
        """Verify deploy and repeat in empty profiles."""
        assert_that(links(self.home, "check").returncode, not_(equal_to(0)))
        assert_that(links(self.home, "plan").returncode, equal_to(0))
        for profile in (self.codex, self.pi):
            assert_that(bool((profile / "AGENTS.md").exists()), equal_to(obj=False))
            assert_that(
                os.path.lexists(profile / "skills" / PUBLIC),
                equal_to(obj=False),
            )
        for _ in range(2):
            result = links(self.home, "link")
            assert_that(result.returncode, equal_to(0), str(result.stderr))
        assert_that(links(self.home, "check").returncode, equal_to(0))
        for profile in (self.codex, self.pi):
            assert_that(
                (profile / "AGENTS.md").resolve(),
                equal_to(self.source / "AGENTS.md"),
            )
            skill = profile / "skills" / PUBLIC
            assert_that(skill.is_symlink(), equal_to(obj=True))
            assert_that(skill.resolve(), equal_to(self.source / "skills" / PUBLIC))
        assert_that('"changed_pairs": 0', is_in(result.stdout))

    def test_adopts_existing_links_and_preserves_unlisted_skills(self) -> None:
        """Verify adopts existing links and preserves unlisted skills."""
        add_sample(self.source)
        for profile in (self.codex, self.pi):
            skills = profile / "skills"
            (skills / "other").mkdir(parents=True)
            (skills / "other/SKILL.md").write_text("keep")
            (skills / PUBLIC).symlink_to(self.source / "skills" / PUBLIC)
        result = links(self.home, "link")
        assert_that(result.returncode, equal_to(0), str(result.stderr))
        for profile in (self.codex, self.pi):
            for name in (PUBLIC, SAMPLE):
                skill = profile / "skills" / name
                assert_that(skill.is_symlink(), equal_to(obj=True))
                assert_that(skill.resolve(), equal_to(self.source / "skills" / name))
            assert_that(
                (profile / "skills/other/SKILL.md").read_text(),
                equal_to("keep"),
            )
        assert_that('"changed_pairs": 4', is_in(result.stdout))

    def test_external_deployment_survives_public_updates(self) -> None:
        """Keep an unrelated local library linked across public deployment."""
        external = self.home / "other-library" / SAMPLE
        external.mkdir(parents=True)
        (external / "SKILL.md").write_text("keep")
        for profile in (self.codex, self.pi):
            (profile / "skills").mkdir()
            (profile / "skills" / SAMPLE).symlink_to(external)
        for mode in ("plan", "link", "check"):
            result = links(self.home, mode)
            assert_that(result.returncode, equal_to(0), str(result.stderr))
            for profile in (self.codex, self.pi):
                entry = profile / "skills" / SAMPLE
                assert_that(entry.readlink(), equal_to(external))
                assert_that((entry / "SKILL.md").read_text(), equal_to("keep"))

    def test_existing_entry_blocks_both_profiles(self) -> None:
        """Verify existing entry blocks both profiles."""
        for path in (
            self.pi / "CLAUDE.md",
            self.codex / "skills" / PUBLIC,
            self.pi / "skills" / PUBLIC,
        ):
            with self.subTest(path=path):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("keep")
                assert_that(links(self.home, "link").returncode, not_(equal_to(0)))
                assert_that(path.read_text(), equal_to("keep"))
                assert_that(
                    bool(self.home.joinpath(".skills-manager").exists()),
                    equal_to(obj=False),
                )
                path.unlink()

    def test_rejects_missing_and_symlinked_repo_source(self) -> None:
        """Verify rejects missing and symlinked repo source."""
        entry = self.source / "skills" / PUBLIC / "SKILL.md"
        entry.unlink()
        for case in ("missing", "linked"):
            if case == "linked":
                entry.symlink_to(self.source / "AGENTS.md")
            assert_that("repo skill source", is_in(links(self.home, "link").stderr))
            assert_that(bool((self.codex / "AGENTS.md").exists()), equal_to(obj=False))

    def test_missing_cli_does_not_fall_back_to_manual_links(self) -> None:
        """Verify missing cli does not fall back to manual links."""
        (self.home / ".local/bin/skills-manager-cli").unlink()
        assert_that(links(self.home, "link").returncode, not_(equal_to(0)))
        assert_that(bool(any(self.codex.iterdir())), equal_to(obj=False))
        assert_that(bool(any(self.pi.iterdir())), equal_to(obj=False))

    def test_missing_profile_blocks_deployment(self) -> None:
        """Verify missing profile blocks deployment."""
        self.pi.rmdir()
        result = links(self.home, "plan")
        assert_that(result.returncode, not_(equal_to(0)))
        assert_that(bool(any(self.codex.iterdir())), equal_to(obj=False))

    def test_refuses_custom_profiles(self) -> None:
        """Verify refuses custom profiles."""
        for key in ("PI_CODING_AGENT_DIR", "CODEX_HOME"):
            assert_that(
                links(self.home, "link", **{key: "/custom"}).returncode,
                not_(equal_to(0)),
            )
        assert_that(bool(any(self.codex.iterdir())), equal_to(obj=False))


if __name__ == "__main__":
    unittest.main()

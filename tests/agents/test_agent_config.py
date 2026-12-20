# Copyright (c) 2026 frank30941
"""Exercise isolated dotfiles links and Skills Manager deployments."""

import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest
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

    def run_ok(self, mode: str) -> str:
        """Run one fixture operation and report only its diagnostic on failure."""
        result = links(self.home, mode)
        assert_that(result.returncode, equal_to(0), result.stderr)
        return result.stdout

    def test_redirected_registration(self) -> None:
        """Never deploy to, or replace, a custom target using another path."""
        api = runpy.run_path(str(self.home / "checkout/bin/dotfiles-agent-links"))
        validate = api["validate_agents"]
        expected = api["targets"](self.home, shared=True)
        record = {
            "key": "public-shared",
            "installed": True,
            "enabled": True,
            "skills_dir": str(self.home / "other"),
            "is_custom": True,
        }
        with patch.dict(validate.__globals__, manager=lambda *_args: [record]):
            for register in (False, True):
                with pytest.raises(
                    ValueError,
                    match="unexpected Skills Manager target",
                ):
                    validate(self.home, expected, register=register)

    def test_shared_round_trip(self) -> None:
        """Exercise both layouts with the real CLI and repeat each operation."""
        add_sample(self.source)
        shared = self.home / ".agents/skills"
        assert_that("public-shared", is_in(self.run_ok("plan")))
        assert_that(os.path.lexists(shared / PUBLIC), equal_to(obj=False))
        assert_that("register public-shared", is_in(self.run_ok("plan")))
        self.run_ok("link")
        for _ in range(2):
            self.run_ok("rollback")
            assert_that("legacy", is_in(self.run_ok("check")))
            for name in (PUBLIC, SAMPLE):
                assert_that(os.path.lexists(shared / name), equal_to(obj=False))
                for profile in (self.codex, self.pi):
                    assert_that(
                        (profile / "skills" / name).resolve(),
                        equal_to(self.source / "skills" / name),
                    )
        planned = self.run_ok("plan")
        assert_that('"changed_pairs": 2', is_in(planned))
        assert_that('"action": "undeploy"', is_in(planned))
        assert_that("legacy", is_in(self.run_ok("check")))
        self.run_ok("link")
        assert_that("shared", is_in(self.run_ok("check")))
        assert_that('"changed_pairs": 0', is_in(self.run_ok("link")))
        for name in (PUBLIC, SAMPLE):
            assert_that(
                (shared / name).resolve(),
                equal_to(self.source / "skills" / name),
            )
            for profile in (self.codex, self.pi):
                assert_that(
                    os.path.lexists(profile / "skills" / name),
                    equal_to(obj=False),
                )

    def test_rollback_requires_deployment(self) -> None:
        """A rollback on an empty profile must not deploy anything."""
        assert_that(links(self.home, "rollback").returncode, not_(equal_to(0)))
        assert_that((self.home / ".skills-manager").exists(), equal_to(obj=False))

    def test_retirement_requires_verified_replacement(self) -> None:
        """Never remove entries when the proposed replacement chains through them."""
        self.run_ok("link")
        self.run_ok("rollback")
        shared = self.home / ".agents/skills" / PUBLIC
        shared.parent.mkdir(parents=True, exist_ok=True)
        shared.symlink_to(self.pi / "skills" / PUBLIC)
        assert_that(links(self.home, "link").returncode, not_(equal_to(0)))
        assert_that(
            (self.pi / "skills" / PUBLIC).resolve(),
            equal_to(self.source / "skills" / PUBLIC),
        )

    def test_failed_replacement_retains_existing_links(self) -> None:
        """A successful CLI result alone must never trigger removal."""
        self.run_ok("link")
        api = runpy.run_path(str(self.home / "checkout/bin/dotfiles-agent-links"))
        migrate = api["migrate"]
        with (
            patch.dict(
                migrate.__globals__,
                check_output=lambda *_args, **_kwargs: "skills-manager-cli 1.46.0",
                validate_agents=lambda *_args, **_kwargs: True,
                change=lambda *_args, **_kwargs: 1,
            ),
            pytest.raises(ValueError, match="replacement deployment not verified"),
        ):
            migrate(self.home, [PUBLIC], "rollback")
        assert_that("shared", is_in(self.run_ok("check")))

    def test_mixed_layout_needs_review(self) -> None:
        """Do not report a partially migrated profile as clean."""
        self.run_ok("link")
        for profile in (self.codex, self.pi):
            (profile / "skills").mkdir(exist_ok=True)
            (profile / "skills" / PUBLIC).symlink_to(self.source / "skills" / PUBLIC)
            assert_that(links(self.home, "check").returncode, not_(equal_to(0)))
        assert_that(links(self.home, "link").returncode, not_(equal_to(0)))
        assert_that(
            (self.home / ".agents/skills" / PUBLIC).is_symlink(),
            equal_to(obj=True),
        )

    def test_wrong_or_broken_entry(self) -> None:
        """Protect foreign links and do not change the default library."""
        shared = self.home / ".agents/skills"
        shared.mkdir(parents=True, exist_ok=True)
        foreign = self.home / "unrelated"
        for name in (PUBLIC, "other"):
            link = shared / name
            link.symlink_to(foreign)
            result = links(self.home, "link")
            assert_that(result.returncode, not_(equal_to(0)))
            assert_that(link.readlink(), equal_to(foreign))
            link.unlink()
        foreign.mkdir()
        (shared / PUBLIC).symlink_to(foreign)
        assert_that(links(self.home, "link").returncode, not_(equal_to(0)))
        assert_that((shared / PUBLIC).readlink(), equal_to(foreign))

    def test_public_name_must_match(self) -> None:
        """Never deploy a public source under a different declared name."""
        (self.source / "skills" / PUBLIC / "SKILL.md").write_text(
            "---\nname: different\n---\n",
        )
        assert_that(links(self.home, "link").returncode, not_(equal_to(0)))
        assert_that((self.home / ".skills-manager").exists(), equal_to(obj=False))

    def test_external_library_stays_separate(self) -> None:
        """A separate library link survives both migration and rollback."""
        foreign = self.home / "other-source"
        foreign.mkdir()
        (foreign / "SKILL.md").write_text("---\nname: example-extra\n---\n")
        link = self.codex / "skills/example-extra"
        link.parent.mkdir()
        link.symlink_to(foreign)
        for mode in ("link", "rollback", "link"):
            self.run_ok(mode)
            assert_that(link.readlink(), equal_to(foreign))
            assert_that(
                os.path.lexists(self.home / ".agents/skills/example-extra"),
                equal_to(obj=False),
            )

    def test_nested_collision(self) -> None:
        """Do not overlook a different folder inside a group."""
        entry = self.pi / "skills/group/alias/SKILL.md"
        entry.parent.mkdir(parents=True)
        entry.write_text(f"---\nname: {PUBLIC}\n---\n")
        assert_that(links(self.home, "link").returncode, not_(equal_to(0)))
        assert_that((self.home / ".skills-manager").exists(), equal_to(obj=False))

    def test_name_collision(self) -> None:
        """Reject alternate folders without naming the unrelated source."""
        for root in (self.codex, self.pi, self.home / ".agents"):
            entry = root / "skills/unrelated/SKILL.md"
            entry.parent.mkdir(parents=True)
            entry.write_text(f'---\nname: "{PUBLIC}" # alias\n---\n')
            result = links(self.home, "link")
            assert_that(result.returncode, not_(equal_to(0)))
            assert_that("unrelated", not_(is_in(result.stdout + result.stderr)))
            assert_that(
                os.path.lexists(self.home / ".agents/skills" / PUBLIC),
                equal_to(obj=False),
            )
            entry.unlink()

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
            assert_that(
                os.path.lexists(profile / "skills" / PUBLIC),
                equal_to(obj=False),
            )
        skill = self.home / ".agents/skills" / PUBLIC
        assert_that(skill.is_symlink(), equal_to(obj=True))
        assert_that(skill.resolve(), equal_to(self.source / "skills" / PUBLIC))
        assert_that('"changed_pairs": 0', is_in(result.stdout))

    def test_refuses_unmanaged_legacy_removal(self) -> None:
        """A matching symlink alone does not prove ownership."""
        for profile in (self.codex, self.pi):
            (profile / "skills").mkdir()
            (profile / "skills" / PUBLIC).symlink_to(self.source / "skills" / PUBLIC)
        for mode in ("plan", "link"):
            assert_that(links(self.home, mode).returncode, not_(equal_to(0)))
        for profile in (self.codex, self.pi):
            assert_that((profile / "skills" / PUBLIC).is_symlink(), equal_to(obj=True))
        assert_that(
            os.path.lexists(self.home / ".agents/skills" / PUBLIC),
            equal_to(obj=False),
        )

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

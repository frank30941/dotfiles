# Copyright (c) 2026 frank30941
"""Exercise message and pre-push checks offline, without invoking git push."""

import json
import runpy
import shutil
import sys
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to, greater_than, is_in, not_

run_process = runpy.run_path(
    str(Path(__file__).resolve().with_name("fixture_process.py")),
)["run_process"]

FIXTURE = runpy.run_path(str(Path(__file__).with_name("pii.py")))
ROOT = FIXTURE["ROOT"]
EMAIL = FIXTURE["EMAIL"]
ADDRESS = FIXTURE["ADDRESS"]
ZERO = "0" * 40
BRANCH = "refs/heads/hidden-marker"
MARKER = "synthetic-private-term"


def update(tip: str, base: str = ZERO, ref: str = BRANCH) -> str:
    """Format one pre-push reference update."""
    local = "(delete)" if tip == ZERO else ref
    return f"{local} {tip} {ref} {base}\n"


class HookTests(unittest.TestCase):
    """Regression tests for hook."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the shared test dependencies once for this suite."""
        FIXTURE["PiiTests"].setUpClass()

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        fixture = FIXTURE["PiiTests"]()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.git, self.write = fixture.git, fixture.write
        self.repo, self.env = fixture.repo, fixture.env
        self.rules = fixture.rules
        self.env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
        for name in ("bin/pii_push.py", "bin/pre-push", "bin/public_skills.py"):
            shutil.copy(ROOT / name, self.repo / name)

    def commit(self, message: str = "fixture", **extra: str | Path) -> str:
        """Create a fixture commit and return its object identifier."""
        self.git("commit", "--allow-empty", "-q", message=message, **extra)
        return self.git("rev-parse", "HEAD").decode().strip()

    def check(
        self,
        decision: str,
        data: str = "",
        *,
        hook: bool = False,
        message: str | None = None,
        rule: str | None = None,
    ) -> None:
        """Verify the command result against the expected outcome."""
        if hook:
            command = [self.repo / "bin/pre-push", "origin", "hidden-marker"]
        else:
            command = [sys.executable, "-IB", self.repo / "bin/dotfiles", "pii"]
            command += ["push"] if message is None else ["message", message]
        result = run_process(
            command,
            check=False,
            cwd=self.repo,
            env=self.env,
            input=data,
            text=True,
            capture_output=True,
            timeout=30,
        )
        output = result.stdout + result.stderr
        for value in (
            "hidden-marker",
            MARKER,
            self.env["HOME"],
            ADDRESS,
            FIXTURE["PUBLIC"],
            "Traceback",
        ):
            assert_that(value.lower(), not_(is_in(output.lower())))
        if hook and decision != "ALLOW":
            assert_that(result.returncode, greater_than(0), str(output))
        else:
            assert_that(
                result.returncode,
                equal_to(FIXTURE["CODES"][decision]),
                str(output),
            )
        assert_that(decision, is_in(output))
        if rule:
            assert_that(rule, is_in(output))

    def test_message_body_and_review(self) -> None:
        """Verify message body and review."""
        path = self.repo / ".git/COMMIT_EDITMSG"
        path.write_text("fixture\n")
        self.check("ALLOW", message=".git/COMMIT_EDITMSG")
        path.write_text(f"fixture\n\n{EMAIL}\n")
        self.check("BLOCK", message=path, rule="PII-001")
        assert_that(path.read_text(), equal_to(f"fixture\n\n{EMAIL}\n"))
        path.write_text(ADDRESS)
        self.check("REVIEW", message=path, rule="PII-007")

    def test_message_unavailable_or_symlink(self) -> None:
        """Verify message unavailable or symlink."""
        path = self.repo / ".git/COMMIT_EDITMSG"
        self.check("ERROR", message=path)
        target = self.repo.parent / "hidden-marker"
        target.write_text("fixture")
        path.symlink_to(target)
        self.check("ERROR", message=path)

    def test_new_branch_includes_ancestors_incremental_ignores_unchanged_files(
        self,
    ) -> None:
        """Verify new branch includes ancestors incremental ignores unchanged files."""
        self.write("old", EMAIL, stage=True)
        base = self.commit(EMAIL)
        self.write("new", "fixture", stage=True)
        tip = self.commit()
        self.check("ALLOW", update(tip, base))
        self.check("ALLOW", update(tip, base), hook=True)
        self.check("BLOCK", update(tip), rule="PII-001")
        self.check("BLOCK", update(tip, "a" * 40), rule="PII-001")
        self.check("ALLOW", update(ZERO, tip), hook=True)

    def test_deleted_between_commits_and_multiple_refs(self) -> None:
        """Verify deleted between commits and multiple refs."""
        base = self.commit()
        self.write("hidden-marker", EMAIL, stage=True)
        self.commit()
        self.git("rm", "-q", "--", "hidden-marker")
        tip = self.commit()
        refs = update(base, ref="refs/heads/clean") + update(tip, base)
        self.check("BLOCK", refs, rule="PII-001")
        self.check("BLOCK", refs, hook=True, rule="PII-001")

    def test_remote_ref_name(self) -> None:
        """Verify remote ref name."""
        tip = self.commit()
        self.check(
            "BLOCK",
            update(tip, ref="refs/heads/" + EMAIL),
            hook=True,
            rule="PII-001",
        )

    def test_push_rejects_a_transient_unlisted_skill(self) -> None:
        """Validate each incoming skill tree even when the tip removed the skill."""
        schema = "agent-config/skills/.skills-manager/schema.json"
        (self.repo / schema).parent.mkdir(parents=True)
        self.write(schema, (ROOT / schema).read_text(), stage=True)
        self.write("agent-config/local-skills.txt", "", stage=True)
        base = self.commit()
        name = "agent-config/skills/hidden-marker/SKILL.md"
        (self.repo / name).parent.mkdir(parents=True)
        self.write(name, "synthetic", stage=True)
        self.check("ALLOW", update(base), hook=True)
        self.commit()
        self.git("rm", "-q", "--", name)
        tip = self.commit()
        self.check("ERROR", update(tip, base), hook=True)

    def test_deleted_skill_manifest_cannot_bypass_push_review(self) -> None:
        """A deletion-only commit must not orphan a previously listed skill."""
        fixture = runpy.run_path(str(ROOT / "tests/agent_fixture.py"))
        _, files = fixture["sample_library"]()
        for name, content in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            self.write(name, content, stage=True)
        base = self.commit()
        self.git("rm", "-q", "--", "agent-config/local-skills.txt")
        tip = self.commit()
        self.check("ALLOW", update(base), hook=True)
        self.check("ERROR", update(tip, base), hook=True)

    def test_legacy_manifest_needs_no_library_but_must_be_regular(self) -> None:
        """Keep old local-only manifests readable without accepting redirects."""
        manifest = "agent-config/local-skills.txt"
        (self.repo / "agent-config").mkdir()
        self.write(manifest, "fixture-skill\n", stage=True)
        base = self.commit()
        self.check("ALLOW", update(base), hook=True)
        entry = self.repo / manifest
        entry.unlink()
        entry.symlink_to("hidden-marker")
        self.git("add", "--", manifest)
        self.check("ERROR", update(self.commit(), base), hook=True)

    def test_push_checks_local_rules_across_outgoing_commits(self) -> None:
        """Scan names, messages and deleted content without exposing local terms."""
        self.rules.parent.mkdir(mode=0o700, parents=True)
        self.rules.write_text(
            json.dumps({"version": 1, "identifiers": {"accounts": [MARKER]}}),
        )
        self.rules.chmod(0o600)
        base = self.commit()
        self.check("ALLOW", update(base), hook=True)
        for refs in (
            update(base, ref="refs/heads/" + MARKER),
            update(self.commit(MARKER), base),
        ):
            self.check("BLOCK", refs, hook=True, rule="PII-003")
        clean = self.commit()
        self.write("plain", MARKER, stage=True)
        self.commit()
        self.git("rm", "-q", "--", "plain")
        tip = self.commit()
        self.check("BLOCK", update(tip, clean), hook=True, rule="PII-003")
        self.rules.write_text(MARKER)
        self.check("ERROR", update(base), hook=True)

    def test_existing_push_checks_still_run(self) -> None:
        """Verify existing push checks still run."""
        base = self.commit()
        for name in (
            "shell/test",
            "bin/mise-cli/test",
            "nix/modules/zsh/test",
            "tests/late-shell-path.py",
            "tests/mise-cli.py",
        ):
            (self.repo / name).parent.mkdir(exist_ok=True, parents=True)
            self.write(
                name,
                "raise SystemExit(7)" if name.endswith("mise-cli.py") else "",
            )
            self.git("add", "-f", "--", name)
        tip = self.commit()
        self.check_snapshot_exit(tip, base)
        self.git("add", "-f", "--", "bin/checked_process.py")
        self.write(
            "tests/mise-cli.py",
            "from pathlib import Path\n"
            "import runpy\n"
            "root = Path(__file__).parents[1]\n"
            "runpy.run_path(str(root / 'bin/checked_process.py'))\n"
            "raise SystemExit(7)\n",
        )
        self.git("add", "-f", "--", "tests/mise-cli.py")
        previous = self.commit()
        self.check_snapshot_exit(previous, tip)
        for name in ("tests/fixture_process.py", "tests/fixture_tools.py"):
            shutil.copyfile(ROOT / name, self.repo / name)
            self.git("add", "-f", "--", name)
        self.write(
            "tests/mise-cli.py",
            "from pathlib import Path\n"
            "import runpy\n"
            "fixture = Path(__file__).with_name('fixture_process.py')\n"
            "check = runpy.run_path(str(fixture))['validate_fixture']\n"
            "check(['/bin/zsh', '-c', 'command -v uv uvx pnpm pnpx; "
            "uv --version; uvx --version; pnpm --version'])\n"
            "raise SystemExit(7)\n",
        )
        self.git("add", "-f", "--", "tests/mise-cli.py")
        self.check_snapshot_exit(self.commit(), previous)

    def check_snapshot_exit(self, tip: str, base: str) -> None:
        """Check all suite layouts from the tip."""
        result = run_process(
            [self.repo / "bin/pre-push"],
            check=False,
            cwd=self.repo,
            env=self.env,
            text=True,
            input=update(tip, base),
            capture_output=True,
            timeout=30,
        )
        assert_that("ALLOW", is_in(result.stdout))
        assert_that(result.returncode, equal_to(7), str(result.stderr))

    def test_push_metadata(self) -> None:
        """Verify push metadata."""
        base = self.commit()
        tip = self.commit(EMAIL)
        self.check("BLOCK", update(tip, base), rule="PII-001")
        bad_identity = self.commit(GIT_AUTHOR_EMAIL="user@example.invalid")
        self.check("BLOCK", update(bad_identity, tip), rule="PII-009")

    def test_ref_ranges_are_independent(self) -> None:
        """Verify ref ranges are independent."""
        base = self.commit(EMAIL)
        tip = self.commit()
        refs = update(tip, base) + update(base, ref="refs/heads/new")
        self.check("BLOCK", refs, rule="PII-001")

    def test_hook_review_blocks(self) -> None:
        """Verify hook review blocks."""
        tip = self.commit(ADDRESS)
        self.check("REVIEW", update(tip), rule="PII-007")
        self.check("REVIEW", update(tip), hook=True, rule="PII-007")

    def test_tags(self) -> None:
        """Verify tags."""
        tip = self.commit()
        self.check("ALLOW", update(tip, ref="refs/tags/lightweight"))
        for tag, message, email, rule in (
            ("note", EMAIL, FIXTURE["PUBLIC"], "PII-001"),
            ("identity", "fixture", "user@example.invalid", "PII-009"),
        ):
            self.git("tag", "-a", tag, message=message, GIT_COMMITTER_EMAIL=email)
            oid = self.git("rev-parse", tag).decode().strip()
            self.check(
                "BLOCK",
                update(oid, ref=f"refs/tags/{tag}"),
                hook=True,
                rule=rule,
            )

    def test_malformed_or_unavailable_object(self) -> None:
        """Verify malformed or unavailable object."""
        refs = update(self.commit()) + "hidden-marker malformed\n"
        self.check("ERROR", refs)
        self.check("ERROR", refs, hook=True)
        self.check("ERROR", update("a" * 40))


if __name__ == "__main__":
    unittest.main()

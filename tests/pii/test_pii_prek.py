# Copyright (c) 2026 frank30941
"""Run the real local prek hooks only in a disposable Git checkout."""

import ast
import json
import runpy
import shutil
import sys
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to, is_in, not_

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

ROOT = Path(__file__).resolve().parents[2]
fixtures = runpy.run_path(str(ROOT / "tests/pii/test_pii.py"))
MARKER = "synthetic-private-term"


class PrekTests(unittest.TestCase):
    """Regression tests for prek."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the shared test dependencies once for this suite."""
        fixtures["PiiTests"].setUpClass()

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        case = fixtures["PiiTests"]()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.repo, self.git = case.repo, case.git
        self.rules = case.rules
        self.env = case.env
        self.env.update(
            PATH=str(Path(sys.executable).parent) + ":/usr/bin:/bin",
            PREK_HOME=str(case.home / "cache"),
        )
        self.git("config", "--unset", "core.hooksPath")
        profile = case.home / ".config/dotfiles/git-public.conf"
        profile.parent.mkdir(parents=True, mode=0o700)
        profile.write_text(
            "[user]\nname = Hidden-Marker\nemail = " + fixtures["PUBLIC"] + "\n",
        )
        profile.chmod(0o600)
        self.git("config", "--local", "include.path", str(profile))
        for name in (
            ".pre-commit-config.yaml",
            "bin/check-commit-message",
            "bin/check-public-commit",
            "bin/check-supply-chain",
            "lib/public_skills.py",
            "lib/darwin.py",
            "bin/dotfiles-secrets",
            "lib/tool_versions.py",
        ):
            shutil.copyfile(ROOT / name, self.repo / name)
        # Stage the complete bootstrap contract before installing the hooks.
        for name in runpy.run_path(str(ROOT / "bin/check-bootstrap"))["REQUIRED"]:
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
            self.git("add", "-f", "--", name)
        checker = "tests/governance/architecture.py"
        shutil.copyfile(ROOT / checker, self.repo / checker)
        for name in runpy.run_path(str(ROOT / checker))["required_files"]():
            target = self.repo / name
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("# fixture\n")
        self.git("add", "-f", "--", "lib/darwin.py")
        tree = ast.parse((self.repo / "lib/darwin.py").read_text())
        files = next(
            ast.literal_eval(n.value)
            for n in tree.body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "FILES"
        )
        for name in files:
            target = self.repo / "nix" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        self.git("add", "-f", "--", "bin/dotfiles", "nix", ".pre-commit-config.yaml")
        self.git("commit", "-qm", "fixture")
        shutil.copyfile(ROOT / ".editorconfig", self.repo / ".editorconfig")
        tools = case.home / "tools"
        tools.mkdir()
        (tools / "editorconfig-checker").symlink_to(self._tool("editorconfig-checker"))
        self.env["PATH"] = f"{tools}:{self.env['PATH']}"
        prek = self._tool("prek")
        for stage in ("pre-commit", "commit-msg"):
            run_process(
                [prek, "install", "--hook-type", stage],
                cwd=self.repo,
                env=self.env,
                check=True,
                capture_output=True,
                timeout=20,
            )

    @staticmethod
    def _tool(name: str) -> str:
        """Resolve pinned tools offline outside the synthetic HOME."""
        binary = check_output(
            ["/opt/homebrew/bin/mise", "which", name],
            cwd=ROOT,
            env={
                "HOME": str(Path.home()),
                "PATH": "/usr/bin:/bin",
                "MISE_NO_ENV": "1",
                "MISE_NO_HOOKS": "1",
                "MISE_AUTO_INSTALL": "0",
                "MISE_OFFLINE": "1",
            },
            text=True,
            timeout=10,
        ).strip()
        assert_that(
            Path(binary).is_absolute() and Path(binary).is_file(),
            equal_to(obj=True),
            f"The pinned {name} executable must be installed",
        )
        return binary

    def attempt(self, content: str, subject: str, expected: str | None = None) -> None:
        """Check whether the fixture commit is accepted or rejected."""
        (self.repo / "fixture").write_text(content + "\n")
        self.git("add", "--", "fixture")
        self.attempt_staged(subject, expected)

    def attempt_staged(self, subject: str, expected: str | None) -> None:
        """Exercise the installed hooks with only the current index changes."""
        before = self.git("rev-parse", "HEAD")
        result = run_process(
            ["/usr/bin/git", "commit", "-q", "-F", "-"],
            input=subject.encode(),
            check=False,
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            timeout=45,
        )
        output = (result.stdout + result.stderr).decode()
        for value in (
            fixtures["EMAIL"],
            fixtures["ADDRESS"],
            fixtures["PUBLIC"],
            MARKER,
            str(self.rules),
        ):
            assert_that(value, not_(is_in(output)))
        assert_that(result.returncode == 0, equal_to(expected is None), str(output))
        assert_that(
            before == self.git("rev-parse", "HEAD"),
            equal_to(expected is not None),
        )
        if expected:
            assert_that(expected, is_in(output))

    def test_missing_public_identity(self) -> None:
        """The public commit hook fails closed when its rules are removed."""
        (self.repo / "lib/public_identity.py").unlink()
        self.attempt(
            "clean",
            "✨ Update synthetic fixture",
            "cannot verify public Git identity",
        )

    def test_bootstrap_deletion_and_rename(self) -> None:
        """Reject a lone deletion and a rename outside the bootstrap paths."""
        name = "lib/context.py"
        subject = "✨ Update synthetic fixture"
        self.git("rm", "-q", "--", name)
        self.attempt_staged(subject, name)
        shutil.copyfile(ROOT / name, self.repo / "renamed")
        self.git("add", "--", "renamed")
        self.attempt_staged(subject, name)

    def test_optional_cli_imports(self) -> None:
        """Reject direct loads of both optional CLIs before committing."""
        name = "lib/agent_checks.py"
        for script in (
            "agent-config/skills/pi-judge/scripts/judge.py",
            "integrations/tlc/check.py",
        ):
            (self.repo / name).write_text(f'runpy.run_path(str(ROOT / "{script}"))\n')
            self.git("add", "-f", "--", name)
            self.attempt_staged("✨ Update diagnostics", "use checked_process")

    def test_git_commit(self) -> None:
        """Verify git commit."""
        subject = "✨ Add synthetic fixture"
        self.attempt(fixtures["EMAIL"], subject, "BLOCK staged")
        self.attempt("clean", subject + "\n\n" + fixtures["EMAIL"], "BLOCK message")
        self.attempt("clean", subject + " " + fixtures["ADDRESS"], "REVIEW message")
        self.attempt("clean", "missing emoji", "Gitmoji")
        self.attempt("clean", subject)

    def test_local_rules_cover_index_and_message(self) -> None:
        """Check private terms in staged content, paths and message bodies."""
        subject = "✨ Add synthetic fixture"
        self.rules.write_text(
            json.dumps({"version": 1, "identifiers": {"accounts": [MARKER]}}),
        )
        self.rules.chmod(0o600)
        self.attempt(MARKER, subject, "BLOCK staged")
        self.attempt("clean", subject + "\n\n" + MARKER, "BLOCK message")
        (self.repo / MARKER).write_text("clean")
        self.git("add", "--", MARKER)
        self.attempt("clean", subject, "BLOCK staged")
        self.git("update-index", "--force-remove", "--", MARKER)
        self.rules.write_text(MARKER)
        self.attempt("clean", subject, "incomplete scan")
        self.rules.unlink()
        marker = Path(self.env["HOME"]) / ".dotfiles-pii-required"
        marker.mkdir(mode=0o700)
        self.attempt("clean", subject, "incomplete scan")
        marker.rmdir()
        self.attempt("clean", subject)


if __name__ == "__main__":
    unittest.main()

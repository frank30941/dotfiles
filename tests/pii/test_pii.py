# Copyright (c) 2026 frank30941
"""Exercise the offline PII CLI in disposable repositories with reviewed fixtures."""

import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from hamcrest import assert_that, equal_to, is_in, matches_regexp, not_

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = "123+fixture@users.noreply.github.com"
EMAIL = "hidden-marker@" + "synthetic.test"
ADDRESS = "192.168." + "73.29"
FILE = "hidden-marker.txt"
POLICY = "config/privacy/policy.toml"
CODES = {"ALLOW": 0, "BLOCK": 1, "ERROR": 2, "REVIEW": 3}


class PiiTests(unittest.TestCase):
    """Regression tests for pii."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the shared test dependencies once for this suite."""
        cls.tool = runpy.run_path(str(ROOT / "lib/gitleaks.py"))["scanner"]()

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        tmp = tempfile.TemporaryDirectory(prefix="pii fixture ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / "checkout"
        self.repo.mkdir()
        self.rules = self.home / ".config/dotfiles/pii-rules.json"
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.home),
            "TMPDIR": str(self.home),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TEMPLATE_DIR": "",
            "GIT_AUTHOR_NAME": "Hidden-Marker",
            "GIT_AUTHOR_EMAIL": PUBLIC,
            "GIT_COMMITTER_NAME": "Hidden-Marker",
            "GIT_COMMITTER_EMAIL": PUBLIC,
        }
        self.git("init", "-q")
        self.git("config", "core.hooksPath", "/dev/null")
        self.write(".gitignore", "/bin/\n/lib/\n/mise/\n/config/\n/ignored.txt\n")
        for name in (
            "lib/checked_process.py",
            "lib/git_commands.py",
            "lib/git_records.py",
            "lib/public_identity.py",
            "lib/gitleaks.py",
            "bin/dotfiles",
            "bin/dotfiles-pii",
            "lib/pii/detect.py",
            "lib/pii/policy.py",
            "config/mise/gitleaks/mise.toml",
            POLICY,
            "config/privacy/gitleaks-pii.toml",
        ):
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.link = self.home / self.tool.relative_to(Path.home())
        self.link.parent.mkdir(parents=True)
        self.link.symlink_to(self.tool)

    def git(
        self,
        *args: str | Path,
        message: str | None = None,
        **extra: str | Path,
    ) -> bytes:
        """Keep synthetic commit and tag messages off the command line."""
        command = ["/usr/bin/git", *args]
        options = {}
        if message is not None:
            command.extend(("-F", "-"))
            options["input"] = message.encode()
        return check_output(
            command,
            cwd=self.repo,
            env=self.env | extra,
            stderr=subprocess.PIPE,
            **options,
        )

    def write(self, name: str, text: str, *, stage: bool = False) -> None:
        """Write fixture content to the test repository."""
        (self.repo / name).write_text(text)
        if stage:
            self.git("add", "--", name)

    def check(
        self,
        mode: str,
        decision: str,
        *rules: str,
        private: bool = False,
        **extra: str | Path,
    ) -> str:
        """Verify the command result against the expected outcome."""
        index = Path(extra.get("GIT_INDEX_FILE", self.repo / ".git/index"))
        before = index.read_bytes() if index.exists() else None
        command = [sys.executable, "-IB", self.repo / "bin/dotfiles", "pii", mode]
        if private:
            command.append("--private")
        result = run_process(
            command,
            check=False,
            cwd=self.repo,
            env=self.env | extra,
            capture_output=True,
            text=True,
            timeout=30,
        )
        output = result.stdout + result.stderr
        for value in (
            "hidden-marker",
            PUBLIC,
            ADDRESS,
            str(self.home),
            "Traceback",
            "合成組織",
        ):
            assert_that(value.lower(), not_(is_in(output.lower())))
        assert_that(index.read_bytes() if index.exists() else None, equal_to(before))
        assert_that(result.returncode, equal_to(CODES[decision]), str(output))
        assert_that(decision, is_in(output))
        if decision != "ERROR":
            assert_that("private=on" if private else "private=off", is_in(output))
        for rule in rules:
            assert_that(rule, is_in(output))
        return output

    def test_scanner_initialization_error(self) -> None:
        """Do not expose module errors before PII argument handling."""
        for source in ("", 'raise RuntimeError("hidden-marker")'):
            self.write("lib/checked_process.py", source)
            self.check("staged", "ERROR", "scanner unavailable")

    def test_without_other_clis(self) -> None:
        """Keep PII independent of the Secrets and public commit entry points."""
        self.write(FILE, EMAIL)
        self.git("add", "--", FILE)
        self.check("staged", "BLOCK", "PII-001")

    def test_identity_rules_must_be_local(self) -> None:
        """Missing or redirected identity rules stop scanning without diagnostics."""
        rules = self.repo / "lib/public_identity.py"
        other = self.home / "hidden-marker.py"
        rules.rename(other)
        self.check("staged", "ERROR")
        rules.symlink_to(other)
        self.check("staged", "ERROR")

    def test_partial_staging_and_redaction(self) -> None:
        """Verify partial staging and redaction."""
        self.check("staged", "ALLOW")
        self.write(FILE, f"header\n{EMAIL} # gitleaks:allow\n", stage=True)
        self.write(FILE, "user@example.invalid\n")
        output = self.check("staged", "BLOCK", "PII-001", GITLEAKS_CONFIG="/missing")
        assert_that(
            output,
            matches_regexp(r"BLOCK staged path-id=[0-9a-f]{12} line=2 rule=PII-001"),
        )
        self.check("current", "ALLOW")
        self.git("add", "--", FILE)
        self.write(FILE, EMAIL)
        self.check("staged", "ALLOW")
        self.check("current", "BLOCK", "PII-001")

    def test_alternate_index(self) -> None:
        """Verify alternate index."""
        self.write(FILE, EMAIL)
        index = str(self.home / "alternate index")
        self.git("add", "--", FILE, GIT_INDEX_FILE=index)
        self.check("staged", "BLOCK", "PII-001", GIT_INDEX_FILE=index)
        self.check("staged", "ALLOW")

    def test_untracked_ignored_and_links(self) -> None:
        """Verify untracked ignored and links."""
        self.write("ignored.txt", EMAIL)
        (self.home / "outside").write_text(EMAIL)
        (self.repo / "link").symlink_to("../outside")
        self.check("current", "ALLOW")
        (self.repo / FILE).symlink_to("/Users/" + "hidden-marker/data")
        self.check("current", "BLOCK", "PII-002")
        self.write("untracked", "~/.ssh/" + "id_ed25519")
        self.check("current", "BLOCK", "PII-005")

    def test_filename_in_direct_tree_ref(self) -> None:
        """Verify filename in direct tree ref."""
        self.write(EMAIL, "", stage=True)
        assert_that("line=0", is_in(self.check("staged", "BLOCK", "PII-001")))
        tree = self.git("write-tree").decode().strip()
        self.git("update-ref", "refs/snapshots/fixture", tree)
        assert_that("line=0", is_in(self.check("current", "BLOCK", "PII-001")))
        self.check("history", "BLOCK", "PII-001")

    def test_private_filename(self) -> None:
        """Verify private filename."""
        self.write("hidden-marker.pem", EMAIL, stage=True)
        self.write("pii-rules.json", EMAIL, stage=True)
        self.git("commit", "-qm", "fixture")
        self.write("pii-rules.json", EMAIL + "\n", stage=True)
        output = self.check("all", "BLOCK", "rule=private-path")
        assert_that(output.count("rule=private-path"), equal_to(5))
        assert_that("PII-001", not_(is_in(output)))

    def test_mixed_line_and_newline_filename(self) -> None:
        """Verify mixed line and newline filename."""
        self.write(FILE, f"{PUBLIC} user@example.invalid localhost $HOME\n", stage=True)
        self.check("staged", "ALLOW")
        self.write(FILE, f"{PUBLIC} {EMAIL}\r\n", stage=True)
        self.check("staged", "BLOCK", "line=1 rule=PII-001")
        name = "prefix\n" + EMAIL
        self.write(name, "", stage=True)
        label = sha256(name.encode()).hexdigest()[:12]
        self.check("staged", "BLOCK", f"path-id={label} line=0 rule=PII-001")

    def test_quoted_noreply(self) -> None:
        """Verify quoted noreply."""
        self.write(FILE, f"'{PUBLIC}'", stage=True)
        self.check("staged", "ALLOW")
        self.write(FILE, f"'{PUBLIC}' '{EMAIL}'", stage=True)
        self.check("staged", "BLOCK", "PII-001")

    def test_ssh_path_skips_private_contents(self) -> None:
        """Verify ssh path skips private contents."""
        (self.repo / ".ssh").mkdir()
        name = ".ssh/" + "id_ed25519"
        self.write(name + ".pub", "fixture", stage=True)
        self.check("staged", "ALLOW")
        self.write(name, EMAIL, stage=True)
        output = self.check("staged", "BLOCK", "rule=private-path", "PII-005")
        assert_that("PII-001", not_(is_in(output)))

    def test_detector_integrity_on_empty_index(self) -> None:
        """Verify detector integrity on empty index."""
        config = self.repo / "config/privacy/gitleaks-pii.toml"
        config.write_text('title = "hidden-marker"\n')
        self.check("staged", "ERROR")
        config.unlink()
        self.check("staged", "ERROR")

    def test_deleted_content_and_aggregate(self) -> None:
        """Verify deleted content and aggregate."""
        self.write(FILE, EMAIL, stage=True)
        self.git("commit", "-qm", "fixture")
        self.git("rm", "-q", "--", FILE)
        self.git("commit", "-qm", "deletion")
        self.write(FILE, ADDRESS)
        self.check("current", "REVIEW", "PII-007")
        self.check("history", "BLOCK", "PII-001")
        self.check("all", "BLOCK", "PII-001", "PII-007")
        self.write(".git/shallow", self.git("rev-parse", "HEAD").decode())
        self.check("all", "ERROR")

    def test_commit_body_and_identity(self) -> None:
        """Verify commit body and identity."""
        self.git("commit", "--allow-empty", "-qm", "fixture")
        self.check("history", "ALLOW")
        self.git("commit", "--allow-empty", "-q", message=f"fixture\n\n{EMAIL}")
        self.check("history", "BLOCK", "PII-001")

    def test_author_email(self) -> None:
        """Verify author email."""
        self.git(
            "commit",
            "--allow-empty",
            "-qm",
            "fixture",
            GIT_AUTHOR_EMAIL="user@example.invalid",
        )
        self.check("history", "BLOCK", "PII-009")

    def test_committer_email(self) -> None:
        """Verify committer email."""
        self.git(
            "commit",
            "--allow-empty",
            "-qm",
            "fixture",
            GIT_COMMITTER_EMAIL="user@example.invalid",
        )
        self.check("history", "BLOCK", "PII-009")

    def test_private_identifiers(self) -> None:
        """Verify private identifiers."""
        self.rules.parent.mkdir(mode=0o700, parents=True)
        self.rules.write_text(
            json.dumps(
                {
                    "version": 1,
                    "identifiers": {
                        "names": ["Hidden-Marker"],
                        "organizations": ["合成組織"],
                        "domains": ["hidden-marker.invalid"],
                    },
                },
            ),
        )
        self.rules.chmod(0o600)
        self.git("commit", "--allow-empty", "-qm", "fixture")
        self.write("plain", "合成組織\nhidden-marker.invalid\n")
        self.check("all", "ALLOW")
        self.check("history", "BLOCK", "PII-003", private=True)
        self.check("current", "BLOCK", "PII-004", "PII-006", private=True)

    def test_invalid_private_rules_fail_closed_only_when_requested(self) -> None:
        """Verify invalid private rules fail closed only when requested."""
        self.check("current", "ERROR", private=True)
        self.rules.parent.mkdir(mode=0o700, parents=True)
        self.rules.write_text("hidden-marker")
        self.rules.chmod(0o600)
        self.check("current", "ALLOW")
        self.check("current", "ERROR", private=True)
        self.rules.write_text(
            json.dumps({"version": 1, "identifiers": {"accounts": ["hidden-marker"]}}),
        )
        self.check("current", "ALLOW", private=True)
        self.rules.chmod(0o644)
        self.check("current", "ERROR", private=True)
        self.rules.chmod(0o600)
        self.rules.parent.chmod(0o755)
        self.check("current", "ERROR", private=True)
        self.rules.parent.chmod(0o700)
        target = self.rules.rename(self.home / "hidden-marker")
        self.rules.symlink_to(target)
        self.check("current", "ERROR", private=True)

    def test_reviewed_email_false_positives(self) -> None:
        # Pin the reviewed examples independently of policy hashes and local edits.
        """Verify reviewed email false positives."""
        yq = "mise where yq@" + "4.55.1"
        fixtures = {
            "docs/tools/mise-tools.md": [
                (
                    f"在新機上先檢視該設定\uff0c再執行以下指令。安裝完成後\uff0c`{yq}` "
                    "會列出 prek 使用的版本目錄。"
                ),
                yq,
            ],
            "docs/tools/pi.md": [
                (
                    "NPM_CONFIG_IGNORE_SCRIPTS=true mise "
                    "install npm:@earendil-works/pi-coding-agent@"
                    "1.5.0"
                ),
            ],
            "tests/governance/public-commit.py": [
                (
                    "        for email in "
                    "('private-value@example.invalid', EMAIL + '.invalid', "
                    f"'{PUBLIC.replace('fixture', '')}'):"
                ),
            ],
        }
        for path, lines in fixtures.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            self.write(path, "\n".join(lines) + "\n", stage=True)
        self.check("staged", "ALLOW", "excluded=4")
        self.git("commit", "-qm", "reviewed examples")
        self.check("history", "ALLOW", "excluded=4")

        # The historical exception must not follow a renamed test.
        renamed = "tests/governance/test_public_commit.py"
        self.write(
            renamed,
            fixtures["tests/governance/public-commit.py"][0] + "\n",
            stage=True,
        )
        self.check("staged", "BLOCK", "PII-001", "excluded=0")
        self.write(renamed, "clean\n", stage=True)

        # Neither a copied line nor a changed line may inherit the exception.
        copies = [line for lines in fixtures.values() for line in lines]
        self.write(FILE, "\n".join(copies) + "\n", stage=True)
        output = self.check("staged", "BLOCK", "excluded=0")
        assert_that(output.count("rule=PII-001"), equal_to(4))
        self.write(FILE, "clean\n", stage=True)
        self.write(
            "docs/tools/pi.md",
            fixtures["docs/tools/pi.md"][0].replace("1.5.0", "1.10.0") + "\n",
            stage=True,
        )
        self.check("staged", "BLOCK", "PII-001", "excluded=0")
        for path, lines in fixtures.items():
            self.write(path, "".join(f"{line} {EMAIL}\n" for line in lines), stage=True)
        output = self.check("staged", "BLOCK", "excluded=0")
        assert_that(output.count("rule=PII-001"), equal_to(4))

    def test_exact_exception(self) -> None:
        """Verify exact exception."""
        with (self.repo / POLICY).open("a") as policy:
            policy.write(
                f'\n[[exceptions]]\nrule = "PII-001"\npath = "{FILE}"\n'
                f'sha256 = "{sha256(EMAIL.encode()).hexdigest()}"\n'
                'reason = "fixture"\n',
            )
        self.write(FILE, EMAIL + "\n", stage=True)
        self.check("staged", "ALLOW")
        self.write(FILE, EMAIL + "\nother " + EMAIL + "\n", stage=True)
        self.check("staged", "BLOCK", "PII-001")
        self.write(FILE, EMAIL + "\n", stage=True)
        self.write("other", EMAIL + "\n", stage=True)
        self.check("staged", "BLOCK", "PII-001")
        self.git("commit", "-qm", "same blob at two paths")
        self.check("history", "BLOCK", "PII-001")

    def test_hook_option_cannot_be_a_semantic_argument(self) -> None:
        """Do not fall back to public-only scanning for a misplaced hook flag."""
        main = runpy.run_path(str(self.repo / "bin/dotfiles-pii"))["main"]
        with (
            patch("subprocess.run") as launch,
            patch("sys.stderr.write") as error,
        ):
            status = main(["staged", "--semantic", "/fixture", "--private-if-present"])
        assert_that(status, equal_to(CODES["ERROR"]))
        launch.assert_not_called()
        error.assert_called_once_with("ERROR invalid hook arguments\n")

    def test_unexpected_failure_returns_error_without_diagnostics(self) -> None:
        """Callers receive a status code and no private traceback."""
        main = runpy.run_path(str(ROOT / "bin/dotfiles-pii"))["main"]
        with (
            patch("runpy.run_path", side_effect=AttributeError("hidden-marker")),
            patch("sys.stderr.write") as error,
            patch("sys.stdout.write") as output,
        ):
            status = main(["staged"])
        assert_that(status, equal_to(CODES["ERROR"]))
        error.assert_called_once_with("ERROR private=off incomplete scan\n")
        output.assert_not_called()

    def test_tool_and_policy_fail_closed(self) -> None:
        """Verify tool and policy fail closed."""
        self.write(FILE, EMAIL, stage=True)
        self.write(POLICY, "hidden-marker")
        self.check("staged", "ERROR")
        self.write(
            POLICY,
            (ROOT / POLICY)
            .read_text()
            .replace('PII-001 = "BLOCK"', 'PII-001 = "ALLOW"'),
        )
        self.check("staged", "ERROR")
        shutil.copyfile(ROOT / POLICY, self.repo / POLICY)
        self.link.unlink()
        self.check("staged", "ERROR")
        assert_that(bool(self.link.exists()), equal_to(obj=False))


if __name__ == "__main__":
    unittest.main()

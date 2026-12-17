"""Return only rule IDs and line numbers from the verified Gitleaks binary."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess


CONFIG = Path(__file__).resolve().parents[1] / 'config/privacy/gitleaks-pii.toml'
# A valid TOML file with missing rules or extra exclusions must fail closed too.
CONFIG_SHA256 = '017c3e234656a5787926473c050991ec68a8c91bc7f1055cf69817b81cbe16b5'
RULES = frozenset(('PII-001', 'PII-002', 'PII-005', 'PII-007'))


def detect(tool: Path, tmp: str, data: bytes) -> set[tuple[str, int]]:
    """Use scanner()'s verified tool and a caller-owned empty temporary directory."""
    try:
        if CONFIG.resolve() != CONFIG or sha256(CONFIG.read_bytes()).hexdigest() != CONFIG_SHA256:
            raise ValueError
        args = [tool, 'stdin', '--config', CONFIG, '--no-banner', '--no-color',
                '--log-level=error', '--ignore-gitleaks-allow', '--redact=100',
                '--exit-code=42', '--report-format=json', '--report-path=-']
        result = subprocess.run(args, cwd=tmp, env={'HOME': tmp, 'TMPDIR': tmp, 'PATH': '/usr/bin:/bin'},
                                input=data, capture_output=True, timeout=60)
        if result.returncode not in (0, 42) or result.stderr:
            raise ValueError
        findings = json.loads(result.stdout)
        if not isinstance(findings, list) or bool(findings) != (result.returncode == 42):
            raise ValueError
        lines = data.count(b'\n') + 1
        matches = set()
        for finding in findings:
            rule, line = finding['RuleID'], finding['StartLine']
            if rule not in RULES or type(line) is not int or not 1 <= line <= lines:
                raise ValueError
            matches.add((rule, line))
        return matches
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, RecursionError):
        raise ValueError from None

# Copyright (c) 2026 frank30941
"""Exercise the desktop-bundled Codex client and Pi with a loopback-only model."""

import json
import runpy
import shlex
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from hamcrest import assert_that, equal_to

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_fixture import GUIDES, PUBLIC, ROUTE, SAMPLE, add_sample, links, prepare

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

CODEX = Path(
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex",
)
SKILLS = {
    SAMPLE: GUIDES,
    PUBLIC: ("comments", "conventions", "style-patterns", "sources"),
}


def check_guides(calls: list[str], headings: dict, target: Path | None) -> None:
    """Require a single requested guide in the matching tool output only."""
    for heading in headings.values():
        assert_that(calls[0].count(heading), equal_to(0), "premature guide")
    if target is None:
        return
    outputs = [
        item.get("output")
        for item in json.loads(calls[1])["input"]
        if item.get("type") == "function_call_output"
        and item.get("call_id") == "call_1"
    ]
    assert_that(len(outputs), equal_to(1))
    result = json.dumps(outputs[0], ensure_ascii=False)
    for doc, heading in headings.items():
        expected = int(doc == target)
        assert_that(calls[1].count(heading), equal_to(expected), doc.name)
        assert_that(result.count(heading), equal_to(expected), doc.name)


class Responses(BaseHTTPRequestHandler):
    """HTTP handler for synthetic agent responses."""

    def log_message(self, *args: object) -> None:
        """Suppress HTTP request logging in the local test server."""

    def do_POST(self) -> None:
        """Record the synthetic request and serve the test response."""
        if self.path != "/v1/responses":
            self.send_error(404)
            return
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(json.dumps(data, ensure_ascii=False))
        item = {
            "type": "message",
            "role": "assistant",
            "id": "msg_1",
            "status": "completed",
            "content": [{"type": "output_text", "text": "OK", "annotations": []}],
        }
        # Only request a predetermined file in the disposable profile.
        turn = len(self.server.requests)
        if self.server.guide and turn == 1:
            path = str(self.server.guide)
            if self.server.client == "pi":
                name, args = "read", {"path": path}
            else:
                name, args = (
                    "exec_command",
                    {"cmd": "/bin/cat " + shlex.quote(path), "login": False},
                )
            item = {
                "type": "function_call",
                "id": "fc_1",
                "call_id": "call_1",
                "name": name,
                "arguments": json.dumps(args),
                "status": "completed",
            }
        response = {
            "id": f"resp_{turn}",
            "object": "response",
            "model": "gpt-5",
            "status": "completed",
            "output": [item],
            "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2},
        }
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event in [
            {"type": "response.output_item.done", "item": item, "output_index": 0},
            {"type": "response.completed", "response": response},
        ]:
            self.wfile.write(
                f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode(),
            )


class LoadingTests(unittest.TestCase):
    """Regression tests for loading."""

    shared = True

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.cwd = self.home / "fixture-project"
        self.cwd.mkdir()
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "PI_OFFLINE": "1"}
        add_sample(prepare(self.home))
        modes = ("plan", "link", "check")
        if not self.shared:
            modes += ("rollback", "check")
        for mode in modes:
            deployed = links(self.home, mode)
            assert_that(deployed.returncode, equal_to(0), str(deployed.stderr))
        server = HTTPServer(("127.0.0.1", 0), Responses)
        self.addCleanup(server.server_close)
        self.server = server
        server.requests = []
        self.url = f"http://127.0.0.1:{server.server_port}/v1"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

    def check_prompts(
        self,
        command: list[str | Path],
        explicit: str,
        client: str,
    ) -> None:
        """Verify the skill content exposed to the client."""
        profile = ".codex" if client == "codex" else ".pi/agent"
        skills = self.home / (".agents" if self.shared else profile) / "skills"
        # Use actual file headings as markers without logging prompts or model requests.
        titles = {}
        headings = {}
        for name in SKILLS:
            body = (skills / name / "SKILL.md").read_text()
            titles[name] = next(
                line for line in body.splitlines() if line.startswith("# ")
            )
            for doc in (skills / name / "references").glob("*.md"):
                headings[doc] = doc.read_text().splitlines()[0]
        self.server.client = client
        cases = [(None, None)] + [
            (name, key) for name, guides in SKILLS.items() for key in guides
        ]
        for name, key in cases:
            with self.subTest(skill=name, guide=key):
                calls = self.server.requests
                calls.clear()
                target = skills / name / "references" / f"{key}.md" if name else None
                self.server.guide = target
                prompt = explicit + name if name else "hello"
                result = run_process(
                    [*command, prompt],
                    check=False,
                    env=self.env,
                    cwd=self.cwd,
                    capture_output=True,
                    text=True,
                    timeout=25,
                )
                assert_that(
                    result.returncode,
                    equal_to(0),
                    "native client failed with isolated settings",
                )
                assert_that(
                    bool(result.stdout.strip().endswith("OK")),
                    equal_to(obj=True),
                )
                assert_that(len(calls), equal_to(2 if name else 1))
                initial = calls[0]
                assert_that(
                    bool(ROUTE in initial),
                    equal_to(obj=True),
                    "missing global routing instruction",
                )
                for skill, title in titles.items():
                    if not name:
                        entry = (
                            f"{skill}: (file:"
                            if client == "codex"
                            else f"<name>{skill}</name>"
                        )
                        assert_that(initial.count(entry), equal_to(1), str(skill))
                    assert_that(
                        initial.count(title),
                        equal_to(int(skill == name)),
                        str(skill),
                    )
                if name:
                    assert_that(bool(target in headings), equal_to(obj=True))
                    assert_that(
                        bool(f"references/{key}.md" in initial),
                        equal_to(obj=True),
                    )
                check_guides(calls, headings, target)

    def test_codex(self) -> None:
        """Verify codex."""
        config = self.home / ".codex/config.toml"
        config.write_text(f"""model_provider = "fixture"
model = "gpt-5"
[model_providers.fixture]
name = "fixture"
base_url = "{self.url}"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
""")
        self.check_prompts(
            [
                CODEX,
                "exec",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
            ],
            "$",
            "codex",
        )

    def test_pi(self) -> None:
        """Verify pi."""

        def executable(name: str) -> Path:
            return Path(
                check_output(
                    ["/opt/homebrew/bin/mise", "which", name],
                    text=True,
                ).strip(),
            )

        pi = executable("pi")
        self.env["PATH"] = str(executable("node").parent) + ":/usr/bin:/bin"
        provider = {
            "baseUrl": self.url,
            "api": "openai-responses",
            "apiKey": "synthetic",
            "models": [{"id": "gpt-5"}],
        }
        (self.home / ".pi/agent/models.json").write_text(
            json.dumps({"providers": {"fixture": provider}}),
        )
        self.check_prompts(
            [
                pi,
                "--offline",
                "--no-session",
                "--no-extensions",
                "--no-mcp",
                "--tools",
                "read",
                "--no-prompt-templates",
                "--no-themes",
                "--provider",
                "fixture",
                "--model",
                "gpt-5",
                "-p",
            ],
            "/skill:",
            "pi",
        )


class LegacyLoadingTests(LoadingTests):
    """Keep both native clients covered for rollback to per-agent entries."""

    shared = False


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 frank30941
"""Selective mise routing with fake shims; no external initialization."""

import runpy
import tempfile
import unittest
from pathlib import Path

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]
SHIM_EXIT_CODE = 17
NAMES = (
    "node",
    "npm",
    "npx",
    "markdownlint-cli2",
    "redocly",
    "openapi",
    "openwiki",
    "asyncapi",
    "pi",
    "defuddle",
    "mssql",
    "adr",
    "gitnexus",
    "gws",
    "yarn",
    "yarnpkg",
)


class RoutingTests(unittest.TestCase):
    """Regression tests for routing."""

    def test_forwarding_and_failure_without_legacy_fallback(self) -> None:
        """Verify forwarding and failure without legacy fallback."""
        wrappers = ROOT / "bin/mise-cli"
        if sorted(entry.name for entry in wrappers.iterdir()) != sorted(NAMES):
            self.fail("Unexpected mise wrapper inventory")
        for name in NAMES:
            if (wrappers / name).readlink() != Path("../mise-cli-exec"):
                self.fail(f"Unexpected wrapper target for {name}")
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for custom in (False, True):
                data = home / ("custom" if custom else ".local/share/mise")
                shims = data / "shims"
                shims.mkdir(parents=True)
                env = {"HOME": tmp, "PATH": "/usr/bin:/bin"}
                if custom:
                    env["MISE_DATA_DIR"] = str(data)
                for name in NAMES:
                    shim = shims / name
                    shim.write_text(
                        '#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n'
                        f"cat\nexit {SHIM_EXIT_CODE}\n",
                    )
                    shim.chmod(0o700)
                    result = run_process(
                        [str(ROOT / "bin/mise-cli" / name), "a b", "", "--version"],
                        check=False,
                        input="stdin preserved\n",
                        text=True,
                        capture_output=True,
                        cwd=tmp,
                        env=env,
                    )
                    if result.returncode != SHIM_EXIT_CODE:
                        self.fail(f"Unexpected exit status: {result.returncode}")
                    if result.stdout.splitlines() != [
                        str(home.resolve()),
                        "a b",
                        "",
                        "--version",
                        "stdin preserved",
                    ]:
                        self.fail(
                            "The shim changed arguments, working directory or stdin",
                        )
                    shim.unlink()
                    result = run_process(
                        [str(ROOT / "bin/mise-cli" / name)],
                        check=False,
                        capture_output=True,
                        env=env,
                    )
                    if result.returncode == 0:
                        self.fail(f"Unexpected exit status: {result.returncode}")

    def test_startup_late_and_mise_callback_lookup(self) -> None:
        """Verify startup late and mise callback lookup."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            selected = home / ".dotfiles/bin/mise-cli"
            local = home / ".local/bin"
            new = home / ".local/share/mise/installs/node/24.24.0/bin"
            old = home / ".local/share/mise/installs/node/24.13.1/bin"
            shims = home / ".local/share/mise/shims"
            caller = home / "caller"
            ag = home / ".antigravity/antigravity/bin"
            system = home / "system"
            for directory in (selected, local, new, old, shims, caller, ag, system):
                directory.mkdir(parents=True)
            for directory, names in (
                (selected, NAMES),
                (old, NAMES),
                (new, ("node", "npm", "npx", "corepack")),
                (shims, (*NAMES, "pnpm", "corepack", "yq", "python3")),
                (caller, ("redocly",)),
                (local, ("npm",)),
                (ag, ("node", "pnpm", "yq")),
                (system, ("python3",)),
            ):
                for name in names:
                    file = directory / name
                    file.write_text(f"#!/bin/sh\nprintf '%s\\n' '{file}'\n")
                    file.chmod(0o700)
            script = f"""
PATH='{caller}:/usr/bin:/bin:{system}'
check() {{
    for name in '{selected}'/*(:t); do
        [[ $name == npm || $name == redocly ]] && continue
        [[ $(builtin whence -p $name) == '{selected}/'$name ]] || return 1
    done
    (( ! ${{path[(Ie){old}]}} )) || return 1
    [[ $(redocly) == '{caller}/redocly' && $(npm) == '{local}/npm' ]] || return 1
    [[ $(builtin whence -p pnpm) == '{shims}/pnpm' ]] || return 1
    [[ $(builtin whence -p yq) == '{shims}/yq' ]] || return 1
    # A legacy CLI installation must not shadow mise shims.
    [[ $(builtin whence -p python3) == '{shims}/python3' ]] || return 1
}}
source '{ROOT}/shell/startup-path.zsh'
check || {{ print -u2 "startup node: $(builtin whence -p node)"; exit 1; }}
[[ $(builtin whence -p corepack) == '{shims}/corepack' ]] || exit 1
before=$PATH
source '{ROOT}/shell/startup-path.zsh'
[[ $PATH == $before ]] || exit 1
source '{ROOT}/shell/refresh-path.zsh'
check || exit 1
whence() {{ print /opt/homebrew/bin/mise; }}
functions[/opt/homebrew/bin/mise]='print -r -- "path=({new} \\$path)"'
add-zsh-hook() {{ :; }}
source '{ROOT}/shell/mise-interactive.zsh'
check || exit 1
[[ $(builtin whence -p corepack) == '{new}/corepack' ]] || exit 1
VIRTUAL_ENV=/project/.venv
path=("$VIRTUAL_ENV/bin" $path)
_dotfiles_mise_path
check || exit 1
[[ $path[1] == "$VIRTUAL_ENV/bin" ]] || exit 1
"""
            result = run_process(
                ["/bin/zsh", "-fic", script],
                check=False,
                capture_output=True,
                text=True,
                env={"HOME": tmp, "ZDOTDIR": tmp, "PATH": "/usr/bin:/bin"},
            )
            if result.returncode != 0:
                self.fail(result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()

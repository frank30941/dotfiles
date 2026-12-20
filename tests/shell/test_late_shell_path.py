# Copyright (c) 2026 frank30941
"""Controlled late PATH and completion checks; never load private shell files."""

import runpy
import tempfile
import unittest
from pathlib import Path

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]


class LateShellTests(unittest.TestCase):
    """Regression tests for late shell."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        self.temp = tempfile.TemporaryDirectory(prefix="dotfiles-late-shell-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def module(self, relative: str, replacements: tuple = ()) -> str:
        """Copy a shell module and substitute the fixture paths."""
        text = (ROOT / relative).read_text()
        for original, replacement in replacements:
            text = text.replace(original, str(replacement))
        target = self.base / Path(relative).name
        target.write_text(text)
        return str(target)

    def run_shell(self, script: str) -> None:
        """Execute a controlled shell script and check its status."""
        result = run_process(
            ["/bin/zsh", "-fic", script],
            check=False,
            capture_output=True,
            text=True,
            env={
                "HOME": str(self.base),
                "ZDOTDIR": str(self.base),
                "PATH": "/usr/bin:/bin",
            },
        )
        if result.returncode != 0:
            self.fail(result.stdout + result.stderr)

    def test_managed_paths_after_startup_and_refresh(self) -> None:
        """Verify managed paths after startup and refresh."""
        data = self.base / "custom mise"
        shim = data / "shims/bazel"
        app = self.base / ".omlx/bin"
        brew = self.base / "brew"
        for file in (shim, app / "omlx", brew / "omlx"):
            file.parent.mkdir(parents=True)
            file.touch(mode=0o700)
        for module in ("startup-path", "node-path", "managed-path"):
            self.module(f"shell/{module}.zsh", [("/opt/homebrew/bin", brew)])
        self.run_shell(f"""
set -eu
MISE_DATA_DIR='{data}'
old="$MISE_DATA_DIR/installs/bazel/9.3.2"
PATH="$HOME/.omlx/bin:$old:$HOME/.cargo/bin:$HOME/.nix-profile/bin:/caller:/usr/bin:/bin"
source '{self.base}/startup-path.zsh'
[[ $(whence -p omlx) == '{brew}/omlx' && $(whence -p bazel) == '{shim}' ]]
[[ $PATH == *":$HOME/.omlx/bin:"* && $PATH == *"/caller:"* ]]
[[ $PATH != *"$old"* && $PATH != *".cargo/bin"* && $PATH != *".nix-profile/bin"* ]]
before=$PATH
path=("$HOME/.omlx/bin" "$old" "$HOME/.cargo/bin" "$HOME/.nix-profile/bin" $path)
source '{self.base}/node-path.zsh'
[[ $PATH == "$before" ]]
""")

    def test_dotnet_path_at_startup(self) -> None:
        """Expand the literal tools entry and keep PATH unique."""
        self.run_shell(f"""
path=('~/.dotnet/tools' "$HOME/.dotnet/tools" /usr/bin /bin)
source '{ROOT}/shell/startup-path.zsh'
[[ :$PATH: == *":$HOME/.dotnet/tools:"* ]] || exit 1
[[ $PATH != *'~/.dotnet/tools'* ]] || exit 1
typeset -aU unique=("$path[@]")
(( $#unique == $#path ))
""")

    def test_empty_path_with_unset_checks(self) -> None:
        """Verify empty path with unset checks."""
        self.run_shell(f"""
set -eu
path=()
source '{ROOT}/shell/managed-path.zsh'
""")

    def test_pnpm_direct_paths_at_startup_and_after_refresh(self) -> None:
        """Verify pnpm direct paths at startup and after refresh."""
        data = self.base / "custom mise"
        protected = self.base / ".dotfiles/bin/mise-only"
        old = data / "installs/pnpm/10.34.9/node_modules/.bin"
        new = data / "installs/pnpm/12.30.1/bin"
        project = self.base / "project/node_modules/.bin"
        for directory in (old, new, project, protected, data / "shims"):
            directory.mkdir(parents=True)
            (directory / "pnpm").touch(mode=0o700)
            if directory not in (protected, project):
                (directory / "pnpx").touch(mode=0o700)
        self.run_shell(f"""
set -eu
MISE_DATA_DIR='{data}'
PATH='{project}:/usr/bin:/bin:{old}'
source '{ROOT}/shell/startup-path.zsh'
[[ $PATH != *'{old}'* && $PATH == *'{project}:'* ]]
before=$PATH
path=('{new}' '{old}' $path)
source '{ROOT}/shell/node-path.zsh'
[[ $PATH == "$before" ]]
[[ $(whence -p pnpm) == '{protected}/pnpm' && \
    $(whence -p pnpx) == '{data}/shims/pnpx' ]]
""")
        corepack = self.base / "corepack"
        corepack.mkdir()
        (corepack / "pnpx").touch(mode=0o700)
        self.run_shell(f"""
set -eu
MISE_DATA_DIR='{data}'
PATH='{old}:{corepack}:/usr/bin:/bin'
source '{ROOT}/shell/startup-path.zsh'
[[ $(whence -p pnpx) == '{old}/pnpx' ]]
""")
        for missing in (protected / "pnpm", data / "shims/pnpx"):
            missing.chmod(0o600)
            self.run_shell(f"""
set -eu
MISE_DATA_DIR='{data}'
PATH='/usr/bin:/bin:{old}'
source '{ROOT}/shell/startup-path.zsh'
[[ $PATH == *'{old}'* ]]
""")
            missing.chmod(0o700)

    def test_keep_lower_priority_app_helpers_after_other_callers(self) -> None:
        """Verify keep lower priority app helpers after other callers."""
        brew = self.base / "brew"
        brew.mkdir()
        (brew / "omlx").touch(mode=0o700)
        module = self.module("shell/managed-path.zsh", [("/opt/homebrew/bin", brew)])
        self.run_shell(f"""
set -eu
PATH="{brew}:/caller:$HOME/.omlx/bin:/usr/bin:/bin"
before=$PATH
source '{module}'
[[ $PATH == "$before" ]]
""")

    def test_keep_existing_optional_paths_and_bazel_without_shim(self) -> None:
        """Verify keep existing optional paths and bazel without shim."""
        for directory in (".cargo/bin", ".nix-profile/bin"):
            (self.base / directory).mkdir(parents=True)
        self.run_shell(f"""
set -eu
old="$HOME/.local/share/mise/installs/bazel/9.3.2"
PATH="$old:$HOME/.cargo/bin:$HOME/.nix-profile/bin:/usr/bin:/bin"
source '{ROOT}/shell/startup-path.zsh'
[[ $PATH == *"$old:"* && $PATH == *".cargo/bin:"* && $PATH == *".nix-profile/bin:"* ]]
""")

    def test_startup_cli_order_and_caller_prefix(self) -> None:
        """Verify startup cli order and caller prefix."""
        node = self.base / ".local/share/mise/installs/node/24.24.0/bin"
        local = self.base / ".local/bin"
        selected = self.base / ".dotfiles/bin/mise-cli"
        shims = self.base / ".local/share/mise/shims"
        ag = self.base / ".antigravity/antigravity/bin"
        for directory in (node, local, shims, ag, selected):
            directory.mkdir(parents=True)
        module = ROOT / "shell/startup-path.zsh"
        self.run_shell(f"""
PATH=/caller:/usr/bin:/bin
source '{module}'
[[ $path[1] == /caller && \
    $path[2] == '{local}' && \
    $path[3] == '{selected}' && \
    $path[4] == '{ag}' && \
    $path[5] == '{shims}' ]] || exit 1
(( ! ${{path[(Ie){node}]}} )) || exit 1
before=$PATH
source '{module}'
[[ $PATH == $before ]] || exit 1
VIRTUAL_ENV='{self.base}/project/.venv'
path=("$VIRTUAL_ENV/bin" $path)
source '{module}'
[[ $path[1] == "$VIRTUAL_ENV/bin" && $path[2] == /caller ]] || exit 1
""")

    def test_late_entry_missing_dirs_and_idempotence(self) -> None:
        """Verify late entry missing dirs and idempotence."""
        ag = self.base / ".antigravity/antigravity/bin"
        local = self.base / ".local/bin"
        selected = self.base / ".dotfiles/bin/mise-cli"
        for present in (False, True):
            with self.subTest(present=present):
                if present:
                    for directory in (ag, local, selected):
                        directory.mkdir(parents=True)
                prefix = f"{local}:{selected}:{ag}:" if present else ""
                self.run_shell(f"""
set -eu
PATH=/usr/bin:/bin
source '{ROOT}/shell/antigravity-path.zsh' || :
source '{ROOT}/shell/node-path.zsh'
[[ $PATH == '{prefix}/usr/bin:/bin' ]]
source '{ROOT}/shell/node-path.zsh'
[[ $PATH == '{prefix}/usr/bin:/bin' ]]
""")

    def test_prompt_and_directory_hooks_preserve_order_after_mise_refresh(self) -> None:
        """Verify prompt and directory hooks preserve order after mise refresh."""
        local = self.base / ".local/bin"
        selected = self.base / ".dotfiles/bin/mise-cli"
        ag = self.base / ".antigravity/antigravity/bin"
        for directory in (local, selected, ag):
            directory.mkdir(parents=True)
        self.run_shell(f"""
whence() {{ print /opt/homebrew/bin/mise; }}
functions[/opt/homebrew/bin/mise]=\
'print -r -- "add-zsh-hook precmd _mise_hook; add-zsh-hook chpwd _mise_hook"'
_mise_hook() {{ path=(/project/tool/bin $path); }}
add-zsh-hook() {{
    case $1 in
        precmd) precmd_functions+=($2);;
        chpwd) chpwd_functions+=($2);;
        *) return 1;;
    esac
}}
PATH=/caller:/usr/bin:/bin
builtin source '{ROOT}/shell/startup-path.zsh'
builtin source '{ROOT}/shell/mise-interactive.zsh'
path=(/pyenv $path)
builtin source '{ROOT}/shell/antigravity-path.zsh'
builtin source '{ROOT}/shell/node-path.zsh'
[[ $path[1] == /caller && \
    $path[2] == '{local}' && \
    $path[3] == '{selected}' && \
    $path[4] == '{ag}' && \
    $path[5] == /pyenv ]] || exit 1
for hook in $precmd_functions; do "$hook"; done
[[ $path[1] == /caller && \
    $path[2] == '{local}' && \
    $path[3] == '{selected}' && \
    $path[4] == /project/tool/bin ]] || exit 1
VIRTUAL_ENV=/project/.venv
path=("$VIRTUAL_ENV/bin" $path)
for hook in $chpwd_functions; do "$hook"; done
[[ $path[1] == "$VIRTUAL_ENV/bin" && \
    $path[2] == /caller && \
    $path[3] == '{local}' && \
    $path[4] == '{selected}' && \
    $path[5] == /project/tool/bin ]] || exit 1
""")

    def test_completion_order_and_existing_compdef(self) -> None:
        """Verify completion order and existing compdef."""
        sdk_path = self.base / "sdk-path"
        sdk_completion = self.base / "sdk-completion"
        mage = self.base / ".config/mage/completion.zsh"
        mage.parent.mkdir(parents=True)
        asyncapi = self.base / "asyncapi"
        for file in (sdk_path, sdk_completion, mage, asyncapi):
            file.write_text("exit 99\n")
        gcloud_module = self.module(
            "shell/gcloud-path-init.zsh",
            [("$HOME/google-cloud-sdk/path.zsh.inc", sdk_path)],
        )
        sdk_script = "/opt/homebrew/share/google-cloud-sdk/completion.zsh.inc"
        completion = self.module(
            "shell/completion.zsh",
            [(sdk_script, sdk_completion)],
        )
        mage_module = self.module("shell/mage-completion.zsh")
        async_module = self.module(
            "shell/asyncapi-completion.zsh",
            [("$HOME/Library/Caches/@asyncapi/cli/autocomplete/zsh_setup", asyncapi)],
        )
        for existing in (False, True):
            with self.subTest(existing_compdef=existing):
                setup = (
                    "compdef() { :; }" if existing else "unfunction compdef 2>/dev/null"
                )
                expected = (
                    "sdk-path "
                    + ("" if existing else "autoload compinit ")
                    + "sdk-completion mage asyncapi"
                )
                self.run_shell(f"""
typeset -a events=()
{setup}
autoload() {{ [[ "$*" == '-Uz compinit' ]] || return 1; events+=(autoload); }}
compinit() {{
    [[ ${{#fpath}} == 1 ]] || return 1
    events+=(compinit)
    compdef() {{ :; }}
}}
gcloud() {{ return 99; }}
source() {{
    case $1 in
        '{sdk_path}') events+=(sdk-path);;
        '{sdk_completion}') (( $+functions[compdef] )) || return 1;
            events+=(sdk-completion);;
        '{mage}') (( $+functions[compdef] )) || return 1; events+=(mage);;
        '{asyncapi}') (( $+functions[compdef] )) || return 1; events+=(asyncapi);;
        *) return 99;;
    esac
}}
fpath=(/synthetic/completion /synthetic/completion)
typeset -U fpath
builtin source '{gcloud_module}'
builtin source '{completion}' || exit 1
builtin source '{completion}' || exit 1
builtin source '{mage_module}' || exit 1
builtin source '{async_module}' || exit 1
[[ "${{(j: :)events}}" == '{expected}' ]] || exit 1
""")

    def test_asyncapi_completion_missing_and_present_without_execution(self) -> None:
        """Verify asyncapi completion missing and present without execution."""
        cache = self.base / "completion-cache"
        module = self.module(
            "shell/asyncapi-completion.zsh",
            [("$HOME/Library/Caches/@asyncapi/cli/autocomplete/zsh_setup", cache)],
        )
        for present in (False, True):
            if present:
                cache.write_text("exit 99\n")
            self.run_shell(f"""
events=()
source() {{ [[ $1 == '{cache}' ]] || return 1; events+=(cache); }}
builtin source '{module}'
[[ ${{#events}} == {int(present)} ]] || exit 1
[[ $ASYNCAPI_AC_ZSH_SETUP_PATH == '{cache}' ]] || exit 1
""")


if __name__ == "__main__":
    unittest.main()

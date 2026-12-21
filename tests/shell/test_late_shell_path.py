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
        self.module("shell/mise-path.zsh")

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
        for module in ("startup-path", "refresh-path", "managed-path"):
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
source '{self.base}/refresh-path.zsh'
[[ $PATH == "$before" ]]
""")

    def test_xdg_shims(self) -> None:
        """Use XDG for both shim discovery and inherited Bazel paths."""
        data = self.base / "xdg data/mise"
        (data / "shims").mkdir(parents=True)
        (data / "shims/bazel").touch(mode=0o700)
        self.run_shell(f"""
set -eu
XDG_DATA_HOME='{data.parent}///'
PATH='{data}/installs/bazel/9.3.2:/usr/bin:/bin'
source '{ROOT}/shell/startup-path.zsh'
[[ $(whence -p bazel) == '{data}/shims/bazel' && $PATH != *'/installs/bazel/'* ]]
""")

    def test_inherited_repeated_slashes(self) -> None:
        """Filter direct installs without rewriting unrelated caller paths."""
        data = self.base / "custom mise"
        for file in (
            data / "shims/bazel",
            data / "shims/pnpx",
            data / "installs/bazel/9.3.2/bazel",
            data / "installs/pnpm/10.34.9/node_modules/.bin/pnpx",
            data / "installs/pnpm/12.30.1/bin/pnpx",
            self.base / ".dotfiles/bin/mise-only/pnpm",
        ):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch(mode=0o700)
        self.run_shell(f"""
set -eu
export MISE_DATA_DIR='{data}///'
old="$MISE_DATA_DIR/installs/pnpm/10.34.9/node_modules/.bin"
new="$MISE_DATA_DIR/installs/pnpm/12.30.1/bin"
bazel="$MISE_DATA_DIR/installs/bazel/9.3.2"
first="$HOME/project//bin/"
second="$HOME/another///bin"
PATH="$first:$bazel:$old:$second:/usr/bin:/bin"
check_paths() {{
    [[ $(whence -p bazel) == '{data}/shims/bazel' ]]
    [[ $(whence -p pnpm) == "$HOME/.dotfiles/bin/mise-only/pnpm" ]]
    [[ $(whence -p pnpx) == '{data}/shims/pnpx' ]]
    [[ $PATH != *'/installs/'* && $PATH == *"$first:$second:"* ]]
}}
source '{ROOT}/shell/startup-path.zsh'
check_paths
path=("$new" "$bazel" "$old" $path)
source '{ROOT}/shell/refresh-path.zsh'
check_paths
""")

    def test_inherited_shims_stay_behind_node_wrapper(self) -> None:
        """Keep caller spelling and wrapper priority across login and refresh."""
        data = self.base / "custom mise"
        wrapper = self.base / ".dotfiles/bin/mise-cli/node"
        for file in (wrapper, data / "shims/node", data / "shims/go"):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch(mode=0o700)
        self.run_shell(f"""
set -eu
export MISE_DATA_DIR='{data}///'
caller="$HOME/project//bin/"
inherited="$MISE_DATA_DIR/shims"
PATH="$caller:$inherited:/usr/bin:/bin"
check_lookup() {{
    [[ $path[1] == "$caller" ]]
    [[ $(whence -p node) == '{wrapper}' ]]
    [[ $(whence -p go) -ef '{data}/shims/go' ]]
}}
source '{ROOT}/shell/startup-path.zsh'
check_lookup
path=(/usr/bin /bin "$inherited" $path)
source '{ROOT}/shell/startup-path.zsh'
check_lookup
path=("$inherited" $path)
source '{ROOT}/shell/refresh-path.zsh'
check_lookup
""")

    def test_relative_xdg_across_directories(self) -> None:
        """Changing directories must never switch to a project-local shim."""
        for prefix in (".local/share", "first/local", "second/local"):
            shims = self.base / prefix / "mise/shims"
            shims.mkdir(parents=True)
            (shims / "bazel").touch(mode=0o700)
        self.run_shell(f"""
set -eu
XDG_DATA_HOME=local
cd "$HOME/first"
source '{ROOT}/shell/startup-path.zsh'
cd "$HOME/second"
source '{ROOT}/shell/refresh-path.zsh'
[[ $(whence -p bazel) == "$HOME/.local/share/mise/shims/bazel" ]]
""")

    def test_exported_data_paths_during_activation_and_refresh(self) -> None:
        """Keep activation, directory changes and prompt refresh on the same shims."""
        brew = self.base / "brew"
        brew.mkdir()
        mise = brew / "mise"
        mise.write_text(
            """#!/bin/sh
data=${MISE_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/mise}
echo "$1|$data|$XDG_DATA_HOME" >> "$HOME/calls"
case "$1" in
    activate) echo 'add-zsh-hook chpwd _mise_hook; add-zsh-hook precmd _mise_hook' ;;
    hook-env) echo "$data/installs/bazel/9.3.2" ;;
    *) exit 99 ;;
esac
""",
        )
        mise.chmod(0o700)
        for prefix in (".local/share/mise", "xdg data/mise", "custom mise"):
            shims = self.base / prefix / "shims"
            shims.mkdir(parents=True)
            (shims / "bazel").touch(mode=0o700)
        modules = ("startup-path", "mise-interactive", "refresh-path", "managed-path")
        for name in modules:
            self.module(f"shell/{name}.zsh", [("/opt/homebrew/bin", brew)])
        self.run_shell(f"""
set -eu
add-zsh-hook() {{
    case $1 in
        precmd) precmd_functions+=($2);;
        chpwd) chpwd_functions+=($2);;
    esac
}}
_mise_hook() {{ path=("$("$HOME/brew/mise" hook-env)" $path); }}
check_selection() (
    export XDG_DATA_HOME="$1"
    if [[ -n $2 ]]; then export MISE_DATA_DIR="$2"; fi
    local expected_data=$3
    [[ $2 != /* ]] || expected_data=$2
    cd "$HOME"
    : > "$HOME/calls"
    source '{self.base}/startup-path.zsh'
    [[ $(whence -p bazel) == "$3/shims/bazel" ]]
    source '{self.base}/mise-interactive.zsh'
    cd "$HOME/brew"
    for hook in $precmd_functions; do "$hook"; done
    if [[ $1 == /* && -z $2 ]]; then (( ! $+MISE_DATA_DIR )); fi
    [[ $(< "$HOME/calls") == "activate|$expected_data|$1
hook-env|$expected_data|$1
hook-env|$expected_data|$1" ]]
    [[ $(whence -p bazel) == "$3/shims/bazel" && $PATH != *'/installs/bazel/'* ]]
)
check_selection local '' "$HOME/.local/share/mise"
check_selection "$HOME/xdg data" '' "$HOME/xdg data/mise"
check_selection local relative "$HOME/.local/share/mise"
check_selection "$HOME/xdg data" relative "$HOME/xdg data/mise"
check_selection local "$HOME/custom mise" "$HOME/custom mise"
check_selection "$HOME/xdg data" "$HOME/custom mise///" "$HOME/custom mise"
""")

    def test_shared_startup_environment(self) -> None:
        """Start with a clean HOME and no inherited tool settings."""
        root = self.base / ".dotfiles"
        (root / "bin/mise-only").mkdir(parents=True)
        (root / "shell").symlink_to(ROOT / "shell")
        self.run_shell(f"""
source '{ROOT}/shell/zshenv' || exit 1
source '{ROOT}/shell/zprofile' || exit 1
[[ $EDITOR == vim && $KUBE_EDITOR == vim ]] || exit 1
(( ! $+NVM_DIR && ! $+VAGRANT_DEFAULT_PROVIDER )) || exit 1
(( ! $+VAGRANT_WSL_ENABLE_WINDOWS_ACCESS )) || exit 1
[[ $path[1] == "$HOME/.dotfiles/bin/mise-only" ]] || exit 1
[[ :$PATH: != *":$HOME/.local/bin:"* ]]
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
MISE_DATA_DIR='{data}///'
PATH='{project}:/usr/bin:/bin:{old}'
source '{ROOT}/shell/startup-path.zsh'
[[ $PATH != *'{old}'* && $PATH == *'{project}:'* ]]
before=$PATH
path=('{new}' '{old}' $path)
source '{ROOT}/shell/refresh-path.zsh'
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
        legacy = self.base / ".antigravity/antigravity/bin"
        sdk = self.base / "google-cloud-sdk/bin"
        for directory in (node, local, shims, legacy, sdk, selected):
            directory.mkdir(parents=True)
        module = ROOT / "shell/startup-path.zsh"
        self.run_shell(f"""
PATH=/caller:/usr/bin:/bin
source '{module}'
[[ $path[1] == /caller && \
    $path[2] == '{local}' && \
    $path[3] == '{selected}' && \
    $path[4] == '{shims}' ]] || exit 1
for obsolete in '{node}' '{legacy}' '{sdk}'; do
    (( ! ${{path[(Ie)$obsolete]}} )) || exit 1
done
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
        local = self.base / ".local/bin"
        selected = self.base / ".dotfiles/bin/mise-cli"
        for present in (False, True):
            with self.subTest(present=present):
                if present:
                    for directory in (local, selected):
                        directory.mkdir(parents=True)
                prefix = f"{local}:{selected}:" if present else ""
                self.run_shell(f"""
set -eu
PATH=/usr/bin:/bin
source '{ROOT}/shell/refresh-path.zsh'
[[ $PATH == '{prefix}/usr/bin:/bin' ]]
source '{ROOT}/shell/refresh-path.zsh'
[[ $PATH == '{prefix}/usr/bin:/bin' ]]
""")

    def test_prompt_and_directory_hooks_preserve_order_after_mise_refresh(self) -> None:
        """Verify prompt and directory hooks preserve order after mise refresh."""
        local = self.base / ".local/bin"
        selected = self.base / ".dotfiles/bin/mise-cli"
        for directory in (local, selected):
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

    def test_sdk_completion_after_compinit(self) -> None:
        """Register Homebrew SDK completion once, only when available."""
        sdk = self.base / "sdk-completion"
        sdk_script = "/opt/homebrew/share/google-cloud-sdk/completion.zsh.inc"
        module = self.module("shell/completion.zsh", [(sdk_script, sdk)])
        for present in (False, True):
            if present:
                sdk.write_text("exit 99\n")
            for existing in (False, True):
                with self.subTest(present=present, existing_compdef=existing):
                    setup = (
                        "compdef() { :; }"
                        if existing
                        else "unfunction compdef 2>/dev/null"
                    )
                    self.run_shell(f"""
{setup}
integer loaded=0 initialized=0
autoload() {{ [[ "$*" == '-Uz compinit' ]]; }}
compinit() {{
    (( ++initialized ))
    compdef() {{ :; }}
}}
gcloud() {{ exit 98; }}
source() {{
    [[ $1 == '{sdk}' ]] && (( $+functions[compdef] )) || exit 1
    (( ++loaded ))
}}
builtin source '{module}' || exit 1
builtin source '{module}' || exit 1
(( initialized == {int(not existing)} && loaded == {int(present)} ))
""")


if __name__ == "__main__":
    unittest.main()

#!/bin/zsh -f
set -eu
module=${0:A:h:h:h}/shell/startup-path.zsh
[[ -r $module ]] || { print -u2 'FAIL: shared startup PATH is missing'; exit 1; }
# Exercise lookup only: never invoke tools, shims, downloads, or private hooks.
check_tools() {
  local base=${XDG_DATA_HOME:-} data
  [[ $base == /* ]] || base=$HOME/.local/share
  while [[ $base == */ ]]; do base=${base%/}; done
  data=${MISE_DATA_DIR:-}
  [[ $data == /* ]] || data=$base/mise
  while [[ $data == */ ]]; do data=${data%/}; done
  local shims=$data/shims
  [[ $(whence -p uv) == $HOME/.dotfiles/bin/mise-only/uv ]]
  [[ $(whence -p pnpm) == $HOME/.dotfiles/bin/mise-only/pnpm ]]
  [[ $(whence -p pnpx) == $shims/pnpx ]]
  [[ $(whence -p uvx) == $shims/uvx ]]
  [[ $(whence -p brew) == /opt/homebrew/bin/brew ]]
  [[ $(whence -p git) == /opt/homebrew/bin/git ]]
  [[ $(whence -p python3) == /opt/homebrew/bin/python3 ]]
  [[ $(whence -p corepack) == $shims/corepack ]]
  local cli
  for cli in "$HOME"/.dotfiles/bin/mise-cli/*(:t); do
    [[ $(whence -p "$cli") == $HOME/.dotfiles/bin/mise-cli/$cli ]]
  done
  [[ $(whence -p go) == $shims/go ]]
  [[ $(whence -p bazelisk) == $shims/bazelisk ]]
  [[ $(whence -p bazel) == $shims/bazel ]]
}
PATH=/usr/bin:/bin:/usr/sbin:/sbin
source $module
check_tools
first=$PATH
source $module
[[ $PATH == $first ]]
# macOS login shells reorder PATH between zshenv and zprofile.
eval "$(/usr/libexec/path_helper -s)"
source $module
check_tools
unique=("${(@u)path}")
[[ ${#path} == ${#unique} ]]
# Preserve an explicit caller override, including across path_helper.
unset _DOTFILES_STARTUP_PATH_PREFIX
PATH=/tmp/dotfiles-caller-override:/usr/bin:/bin
source $module
[[ $path[1] == $HOME/.dotfiles/bin/mise-only && $path[2] == /tmp/dotfiles-caller-override ]]
eval "$(/usr/libexec/path_helper -s)"
source $module
[[ $path[1] == $HOME/.dotfiles/bin/mise-only && $path[2] == /tmp/dotfiles-caller-override ]]
# An activated project environment must retain precedence, including login ordering.
unset _DOTFILES_STARTUP_PATH_PREFIX
PATH=/tmp/dotfiles-project/.venv/bin:/usr/bin:/bin
source $module
[[ $path[1] == $HOME/.dotfiles/bin/mise-only && $path[2] == /tmp/dotfiles-project/.venv/bin ]]
eval "$(/usr/libexec/path_helper -s)"
source $module
[[ $path[1] == $HOME/.dotfiles/bin/mise-only && $path[2] == /tmp/dotfiles-project/.venv/bin ]]
venv_path=$PATH
source $module
[[ $PATH == $venv_path ]]
# Activation can happen after startup has cached an empty caller prefix.
unset _DOTFILES_STARTUP_PATH_PREFIX
unset VIRTUAL_ENV
PATH=/usr/bin:/bin
source $module
VIRTUAL_ENV=/tmp/dotfiles-active/.venv
path=("$VIRTUAL_ENV/bin" "${path[@]}")
source $module
[[ $path[1] == $HOME/.dotfiles/bin/mise-only && $path[2] == $VIRTUAL_ENV/bin ]]
eval "$(/usr/libexec/path_helper -s)"
source $module
[[ $path[1] == $HOME/.dotfiles/bin/mise-only && $path[2] == $VIRTUAL_ENV/bin ]]
active_path=$PATH
source $module
[[ $PATH == $active_path ]]
# Deactivation removes its PATH entry; a stale variable alone must not restore it.
path=("${(@)path:#$VIRTUAL_ENV/bin}")
source $module
[[ ${path[(Ie)$VIRTUAL_ENV/bin]} == 0 ]]
unset VIRTUAL_ENV
source $module
check_tools
# An environment inherited before first startup must not become a permanent prefix.
unset _DOTFILES_STARTUP_PATH_PREFIX
VIRTUAL_ENV=/tmp/dotfiles-inherited/.venv
PATH=$VIRTUAL_ENV/bin:/usr/bin:/bin
source $module
[[ $path[1] == $HOME/.dotfiles/bin/mise-only && $path[2] == $VIRTUAL_ENV/bin ]]
path=("${(@)path:#$VIRTUAL_ENV/bin}")
unset VIRTUAL_ENV
source $module
[[ ${path[(Ie)/tmp/dotfiles-inherited/.venv/bin]} == 0 ]]
check_tools
print 'PASS: uv/uvx lookup, virtualenv prefix, minimal PATH, login ordering, pinned tool lookup, idempotence, caller prefix'

# Shared by zshenv and zprofile; no external commands or interactive hooks.
typeset -gU path PATH
() {
  local -i i
  for (( i = 1; i <= ${#path}; i++ )); do
    if [[ "${path[i]}" == '~/.dotnet/tools' ]]; then
      path[i]="$HOME/.dotnet/tools"
    fi
  done
  local entry active_venv protected="$HOME/.dotfiles/bin/mise-only"
  # Keep only a currently active environment; never activate one from its variable alone.
  if [[ -n ${VIRTUAL_ENV:-} ]] && (( ${path[(Ie)$VIRTUAL_ENV/bin]} )); then
    active_venv=$VIRTUAL_ENV/bin
  fi
  local -a managed available
  local base=${XDG_DATA_HOME:-} data
  [[ $base == /* ]] || base=$HOME/.local/share
  while [[ $base == */ ]]; do base=${base%/}; done
  data=${MISE_DATA_DIR:-}
  [[ $data == /* ]] || data=$base/mise
  while [[ $data == */ ]]; do data=${data%/}; done
  managed=(
    "$HOME/.local/bin"
    "$HOME/.dotfiles/bin/mise-cli"
    "$data/shims"
    /opt/homebrew/bin /opt/homebrew/sbin
    "$HOME/.nix-profile/bin" /nix/var/nix/profiles/default/bin
  )
  # Remember caller overrides before macOS path_helper reorders login PATH.
  if (( ! ${+_DOTFILES_STARTUP_PATH_PREFIX} )); then
    setopt localoptions extendedglob
    # Match inherited shims without rewriting caller paths or resolving symlinks.
    local shims=${data//\/##//}/shims dir
    typeset -ga _DOTFILES_STARTUP_PATH_PREFIX=()
    for entry in "${path[@]}"; do
      [[ $entry == "$protected" ]] && continue
      [[ -n $active_venv && $entry == $active_venv ]] && continue
      (( ${managed[(Ie)$entry]} )) && break
      dir=${entry//\/##//}
      [[ ${dir%/} == "$shims" ]] && break
      case "$entry" in
        /usr/bin|/bin|/usr/sbin|/sbin|/usr/local/bin|/System/*|/var/run/*) break ;;
      esac
      _DOTFILES_STARTUP_PATH_PREFIX+=("$entry")
    done
  fi
  for entry in "${managed[@]}"; do
    [[ -d "$entry" ]] && available+=("$entry")
  done
  path=("${_DOTFILES_STARTUP_PATH_PREFIX[@]}" "${available[@]}" "${path[@]}")
  [[ -n $active_venv ]] && path=("$active_venv" "${path[@]}")
  [[ -d $protected ]] && path=("$protected" "${path[@]}")
  return 0
}
source "${${(%):-%x}:A:h}/managed-path.zsh"

# Interactive shells use resolved tool paths; other shells retain startup shims.
[[ -o interactive ]] || return 0
if [[ $(whence -p mise) != /opt/homebrew/bin/mise ]]; then
  print -u2 'mise activation refused: expected /opt/homebrew/bin/mise; review PATH'
  return 1
fi

() {
  local activation
  # The generated hooks invoke mise again after cd, so keep the fallback exported.
  if [[ ${MISE_DATA_DIR:-${XDG_DATA_HOME:-/}} != /* ]]; then
    local base=${XDG_DATA_HOME:-}
    [[ $base == /* ]] || base=$HOME/.local/share
    while [[ $base == */ ]]; do base=${base%/}; done
    export MISE_DATA_DIR=$base/mise
  fi
  activation=$(/opt/homebrew/bin/mise activate zsh) || return $?
  eval "$activation"
} || return $?

# Keep local and selective mise entries ahead of the refreshed tool paths.
_dotfiles_mise_path() {
  source "${${(%):-%x}:A:h}/refresh-path.zsh"
}
add-zsh-hook precmd _dotfiles_mise_path
add-zsh-hook chpwd _dotfiles_mise_path
_dotfiles_mise_path

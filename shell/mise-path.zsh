# Set the caller's _dotfiles_data without running mise or resolving symlinks.
() {
  local base=${XDG_DATA_HOME:-}
  [[ $base == /* ]] || base=$HOME/.local/share
  while [[ $base == */ ]]; do base=${base%/}; done
  _dotfiles_data=${MISE_DATA_DIR:-}
  [[ $_dotfiles_data == /* ]] || _dotfiles_data=$base/mise
  while [[ $_dotfiles_data == */ && $_dotfiles_data != / ]]; do
    _dotfiles_data=${_dotfiles_data%/}
  done
  return 0
}

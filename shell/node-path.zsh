# Compatibility entry for the late shell load and mise PATH refreshes.
() {
  typeset -gU path PATH
  local entry
  local -a prefix=()
  [[ -d "$HOME/.dotfiles/bin/mise-only" ]] && prefix+=("$HOME/.dotfiles/bin/mise-only")
  if [[ -n ${VIRTUAL_ENV:-} ]] && (( ${path[(Ie)$VIRTUAL_ENV/bin]} )); then
    prefix+=("$VIRTUAL_ENV/bin")
  fi
  if (( ${+_DOTFILES_STARTUP_PATH_PREFIX} )); then
    for entry in "${_DOTFILES_STARTUP_PATH_PREFIX[@]}"; do
      (( ${path[(Ie)$entry]} )) && prefix+=("$entry")
    done
  fi
  for entry in "$HOME/.local/bin" "$HOME/.dotfiles/bin/mise-cli"; do
    [[ -d "$entry" ]] && prefix+=("$entry")
  done
  path=("${prefix[@]}" "${path[@]}")
}
source "${${(%):-%x}:A:h}/managed-path.zsh"

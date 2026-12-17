dotfiles-shell-context() {
  local interactive=$options[interactive]
  emulate -L zsh
  local tool event
  local -a callbacks
  builtin print -r -- "interactive=$interactive"
  for event in precmd chpwd; do
    if [[ $event == precmd ]]; then
      callbacks=("${precmd_functions[@]}")
    else
      callbacks=("${chpwd_functions[@]}")
    fi
    if (( callbacks[(Ie)_dotfiles_mise_path] && ${+functions[_dotfiles_mise_path]} )); then
      builtin print -r -- "mise.$event=registered"
    else
      builtin print -r -- "mise.$event=absent"
    fi
  done
  for tool in node python3 uv pnpm; do
    builtin whence -w -- "$tool" || :
  done
}

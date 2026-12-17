# Load syntax highlighting on first prompt, not shell startup.
if [[ -o interactive ]]; then
  _load_fast_syntax_highlighting() {
    precmd_functions=(${precmd_functions:#_load_fast_syntax_highlighting})
    unset -f _load_fast_syntax_highlighting
    [[ -r /opt/homebrew/opt/zsh-fast-syntax-highlighting/share/zsh-fast-syntax-highlighting/fast-syntax-highlighting.plugin.zsh ]] && \
      source /opt/homebrew/opt/zsh-fast-syntax-highlighting/share/zsh-fast-syntax-highlighting/fast-syntax-highlighting.plugin.zsh
    zle -R
  }

  precmd_functions+=(_load_fast_syntax_highlighting)
fi

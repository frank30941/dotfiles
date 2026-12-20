for zsh_config in \
  "$HOME/.dotfiles/shell/aliases.zsh" \
  "$HOME/.zsh/functions.zsh" \
  "$HOME/.zsh/starship.zsh" \
  "$HOME/.zsh/nvm.zsh"
do
  [[ -r "$zsh_config" ]] && source "$zsh_config"
done
unset zsh_config

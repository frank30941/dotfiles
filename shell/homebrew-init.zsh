if [[ -x /opt/homebrew/bin/brew ]]; then
  # Avoid Homebrew's working-directory checks in protected project folders.
  eval "$(cd / && /opt/homebrew/bin/brew shellenv zsh)"
fi

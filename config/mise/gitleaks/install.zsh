#!/bin/zsh -f
# Explicit setup only. Do not publish shims to the caller's mise installation.
set -eu
umask 077
config="${0:A:h}/mise.toml"
base="$HOME/.local/share/dotfiles/mise-gitleaks"
mkdir -p "$base"
cd "$base"
/usr/bin/env -i HOME="$base" PATH=/usr/bin:/bin:/usr/sbin:/sbin \
  XDG_CONFIG_HOME="$base/.config" MISE_CONFIG_DIR="$base/.config/mise" \
  MISE_CACHE_DIR="$base/cache" MISE_STATE_DIR="$base/state" MISE_DATA_DIR="$base" \
  MISE_IGNORED_CONFIG_PATHS="$HOME/.config/mise:$HOME/.dotfiles/config/mise/config.toml" \
  MISE_GLOBAL_CONFIG_FILE="$config" MISE_CONFIG_FILE="$config" \
  MISE_NO_HOOKS=1 MISE_NO_ENV=1 MISE_AUTO_INSTALL=0 \
  /opt/homebrew/bin/mise install github:gitleaks/gitleaks

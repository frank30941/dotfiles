# Alias
# ---
#
alias k="kubectl"
alias h="helm"
alias tf="terraform"
alias a="ansible"
alias ap="ansible-playbook"
alias dt="datree"

# mac OS shortcuts
alias code="open -a 'Visual Studio Code'"



# ALIAS COMMANDS
alias ls="eza --icons --group-directories-first"
alias ll="eza --icons --group-directories-first -l"
alias g="goto"
alias grep='grep --color'

# Load a single data value only when an alias needs its local default.
_dotfiles_local_value() {
  local file="$HOME/.config/dotfiles/$1" value
  local -A info
  [[ -d $file:h && ! -L $file:h && -O $file:h &&
      -f $file && ! -L $file && -O $file ]] || return 1
  zmodload -F zsh/stat b:zstat || return 1
  zstat -H info -- "$file:h" && (( (info[mode] & 8#777) == 8#700 )) || return 1
  zstat -H info -- "$file" && (( (info[mode] & 8#777) == 8#600 )) || return 1
  value=$(<"$file")
  [[ -n $value && $value != *$'\n'* ]] || return 1
  print -r -- "$value"
}

_dotfiles_vault_open() {
  local vault=${OBSIDIAN_VAULT:-$(_dotfiles_local_value obsidian-vault.path)}
  [[ $vault == /* ]] || { print -u2 'Set OBSIDIAN_VAULT to an absolute path'; return 1; }
  local folder=$1
  shift
  code "$vault/$folder" "$@"
}
alias cbp='_dotfiles_vault_open boilerplates'
alias cpr='_dotfiles_vault_open projects'

_dotfiles_emulator() {
  local avd=${ANDROID_AVD:-$(_dotfiles_local_value android-avd)}
  [[ -n $avd ]] || { print -u2 'Set ANDROID_AVD to an emulator name'; return 1; }
  "${ANDROID_HOME:-$HOME/Library/Android/sdk}/emulator/emulator" -avd "$avd" "$@"
}
alias laphone='_dotfiles_emulator'

alias mnr='cd "${MONOREPO:?Set MONOREPO to your project directory}"'

# Require an explicit project or environment version instead of downloading latest.
alias bazel="USE_BAZEL_FALLBACK_VERSION=error: bazelisk"

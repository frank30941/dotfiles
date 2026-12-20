# Apply after startup ordering and after mise refreshes. Preserve unrelated entries.
() {
  local data=${MISE_DATA_DIR:-$HOME/.local/share/mise}
  local app=$HOME/.omlx/bin brew=/opt/homebrew/bin entry
  local -a keep=()
  local -i via_shim=0 defer_app=0
  if (( ${path[(Ie)$data/shims]} )) && [[ -f "$data/shims/bazel" && -x "$data/shims/bazel" ]]; then
    via_shim=1
  fi
  if (( ${path[(Ie)$app]} && ${path[(Ie)$app]} < ${path[(Ie)$brew]} )) &&
      [[ -f "$brew/omlx" && -x "$brew/omlx" ]]; then
    defer_app=1
  fi
  for entry in "${path[@]}"; do
    case "$entry" in
      "$HOME/.cargo/bin"|"$HOME/.nix-profile/bin")
        [[ -d $entry ]] || continue ;;
      "$data/installs/bazel/"<->.<->.<->)
        # The shim selects the project version, even in an inherited shell.
        (( via_shim )) && continue ;;
      "$app")
        (( defer_app )) && continue ;;
    esac
    keep+=("$entry")
    if (( defer_app )) && [[ $entry == "$brew" ]]; then
      keep+=("$app")
    fi
  done
  path=("${keep[@]}")

  # Keep project selection dynamic without exposing Corepack in place of pnpx.
  local protected="$HOME/.dotfiles/bin/mise-only"
  if [[ ${path[1]:-} == "$protected" && -f "$protected/pnpm" && -x "$protected/pnpm" ]] &&
      (( ${path[(Ie)$data/shims]} )); then
    local -a filtered=()
    for entry in "${path[@]}"; do
      case "$entry" in
        "$data/installs/pnpm/"<->.<->.<->/(bin|node_modules/.bin)) continue ;;
      esac
      filtered+=("$entry")
    done
    if (( ${#filtered} < ${#path} )); then
      path=("${filtered[@]}")
      [[ $(builtin whence -p pnpx) == "$data/shims/pnpx" ]] || path=("${keep[@]}")
    fi
  fi
  return 0
}

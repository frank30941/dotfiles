# Apply after startup ordering and after mise refreshes. Preserve unrelated entries.
() {
  setopt localoptions extendedglob
  local base=${XDG_DATA_HOME:-} data
  [[ $base == /* ]] || base=$HOME/.local/share
  data=${MISE_DATA_DIR:-}
  [[ $data == /* ]] || data=$base/mise
  # Collapse separators only for mise comparisons. Keep PATH spelling and symlinks.
  data=${data//\/##//}
  data=${data%/}
  local app=$HOME/.omlx/bin brew=/opt/homebrew/bin entry dir
  local -a keep=() dirs=("${(@)path//\/##//}")
  dirs=("${(@)dirs%/}")
  local -i via_shim=0 defer_app=0 has_shims=${dirs[(Ie)$data/shims]}
  if (( has_shims )) && [[ -f "$data/shims/bazel" && -x "$data/shims/bazel" ]]; then
    via_shim=1
  fi
  if (( ${path[(Ie)$app]} && ${path[(Ie)$app]} < ${path[(Ie)$brew]} )) &&
      [[ -f "$brew/omlx" && -x "$brew/omlx" ]]; then
    defer_app=1
  fi
  for entry in "${path[@]}"; do
    if (( via_shim )); then
      dir=${entry//\/##//}
      [[ ${dir%/} == "$data/installs/bazel/"<->.<->.<-> ]] && continue
    fi
    case "$entry" in
      "$HOME/.cargo/bin"|"$HOME/.nix-profile/bin")
        [[ -d $entry ]] || continue ;;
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
      (( has_shims )); then
    local -a filtered=()
    for entry in "${path[@]}"; do
      dir=${entry//\/##//}
      case "${dir%/}" in
        "$data/installs/pnpm/"<->.<->.<->/(bin|node_modules/.bin)) continue ;;
      esac
      filtered+=("$entry")
    done
    if (( ${#filtered} < ${#path} )); then
      path=("${filtered[@]}")
      local pnpx
      pnpx=$(builtin whence -p pnpx) || pnpx=''
      [[ ${pnpx//\/##//} == "$data/shims/pnpx" ]] || path=("${keep[@]}")
    fi
  fi
  return 0
}

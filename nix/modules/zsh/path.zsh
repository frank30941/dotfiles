typeset -gU path PATH
() {
  local -i i
  for (( i = 1; i <= ${#path}; i++ )); do
    if [[ "${path[i]}" == '~/.dotnet/tools' ]]; then
      path[i]="$HOME/.dotnet/tools"
    fi
  done
}
typeset -gU path PATH

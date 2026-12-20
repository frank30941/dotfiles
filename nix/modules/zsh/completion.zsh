[[ -o interactive ]] || return 0

# 呼叫者須先完成 fpath 設定；保留正常 compinit 的安全檢查。
typeset -gU fpath
if (( ! $+functions[compdef] )); then
  autoload -Uz compinit
  compinit || return $?
fi

# 不執行 gcloud/task 產生補全；SDK 僅載入一次，task 使用 fpath 內既有補全。
if [[ ${_DOTFILES_GCLOUD_COMPLETION_LOADED:-0} != 1 ]] && \
    [[ -r "$HOME/google-cloud-sdk/completion.zsh.inc" ]] && \
    command -v gcloud >/dev/null 2>&1; then
  source "$HOME/google-cloud-sdk/completion.zsh.inc" || return $?
  typeset -g _DOTFILES_GCLOUD_COMPLETION_LOADED=1
fi

return 0

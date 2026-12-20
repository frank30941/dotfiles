[[ -o interactive ]] || return 0

# 呼叫者須先完成 fpath 設定；保留正常 compinit 的安全檢查。
typeset -gU fpath
if (( ! $+functions[compdef] )); then
  autoload -Uz compinit
  compinit || return $?
fi

# Homebrew 的 SDK 腳本一次註冊 gcloud、gsutil 和 bq。
if [[ ${_DOTFILES_GCLOUD_COMPLETION_LOADED:-0} != 1 &&
      -r /opt/homebrew/share/google-cloud-sdk/completion.zsh.inc ]] &&
    command -v gcloud >/dev/null 2>&1; then
  source /opt/homebrew/share/google-cloud-sdk/completion.zsh.inc || return $?
  typeset -g _DOTFILES_GCLOUD_COMPLETION_LOADED=1
fi

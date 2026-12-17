# Reviewed Homebrew responsibility boundary. Not a version lock.
# Development runtimes/CLIs migrate separately to mise; no implicit cleanup.
{
  system = [
    "btop" "direnv" "eza" "ffmpeg" "gawk" "gh" "git" "git-lfs"
    "gnupg" "jq" "mole" "nmap" "openssl@3" "pstree" "ripgrep" "sops" "sponge" "starship"
    "telnet" "tesseract" "tmux" "tree" "vfkit" "wget" "xq" "yq" "zsh"
    "zsh-autosuggestions" "zsh-completions" "zsh-fast-syntax-highlighting"
  ];
  # mise bootstraps development tools; it is the manager, not a runtime.
  bootstrap = [ "mise" ];
  # Vendor formula only; do not trust the whole tap.
  external = [{
    tap = "jundot/omlx";
    url = "https://github.com/jundot/omlx";
    formula = "omlx";
  }];
  # Existing macOS apps/font integrations, not all installed GUI apps.
  casks = [ "bruno" "ghostty" "font-hack-nerd-font" "font-iosevka" "gcloud-cli" "zed" ];
}

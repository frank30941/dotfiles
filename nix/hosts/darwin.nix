{ account, lib, ... }:
let
  app = "${account.homeDirectory}/Applications/oMLX.app";
  base = "${account.homeDirectory}/.omlx";
  model = "${base}/models/Qwen3.8-27B-4bit/config.json";
in {
  imports = [
    ../modules/darwin/homebrew.nix
    ../modules/darwin/disk-watch.nix
  ];

  nixpkgs.hostPlatform = "aarch64-darwin";
  nix.enable = false;
  system.primaryUser = account.username;
  system.stateVersion = 6;

  launchd.user.agents.dotfiles-omlx.serviceConfig = {
    Label = "org.nixos.dotfiles-omlx";
    RunAtLoad = true;
    LimitLoadToSessionType = "Aqua";
    ProcessType = "Background";
    ProgramArguments = [
      "/bin/sh"
      "-c"
      "test \"$(/usr/bin/id -un)\" = ${lib.escapeShellArg account.username} && test -r ${lib.escapeShellArg model} && test -d ${lib.escapeShellArg app} && exec \"$@\""
      "dotfiles-omlx"
      "/usr/bin/open"
      "-g"
      "--env"
      "OMLX_BASE_PATH=${base}"
      "--env"
      "OMLX_MODEL_DIR=${base}/models"
      "--env"
      "OMLX_HOST=127.0.0.1"
      "--env"
      "OMLX_PORT=8000"
      "--env"
      "OMLX_MAX_CONCURRENT_REQUESTS=1"
      "--env"
      "OMLX_CACHE_ENABLED=0"
      "--env"
      "OMLX_HF_CACHE_ENABLED=0"
      "--env"
      "OMLX_LOG_LEVEL=warning"
      "--env"
      "HF_HUB_OFFLINE=1"
      "--env"
      "TRANSFORMERS_OFFLINE=1"
      app
    ];
  };

  launchd.user.agents.dotfiles-node-system-ca.serviceConfig = {
    Label = "org.nixos.dotfiles-node-system-ca";
    RunAtLoad = true;
    LimitLoadToSessionType = "Aqua";
    ProcessType = "Background";
    ProgramArguments = [ "/bin/launchctl" "setenv" "NODE_USE_SYSTEM_CA" "1" ];
  };

  # Keep the existing shell startup ownership and package providers.
  programs.bash.enable = false;
  programs.zsh.enable = false;
  environment.defaultPackages = [ ];
  documentation.enable = false;

  # 不接管既有認證、信任憑證或 SSH 設定。
  security.pam.services.sudo_local.enable = false;
  security.pki.installCACerts = false;
  services.openssh.hostKeys = [ ];
  environment.etc = {
    "ssh/ssh_config.d/100-nix-darwin.conf".enable = false;
    "ssh/sshd_config.d/100-nix-darwin.conf".enable = false;
    "ssh/sshd_config.d/101-authorized-keys.conf".enable = false;
    "sudoers.d/10-nix-darwin-extra-config".enable = false;
  };
}

{ config, lib, ... }:
{
  imports = [ ./modules/zsh ];
  home.stateVersion = "24.05";

  programs.home-manager.enable = false;
  programs.zsh.enable = false;
  programs.man.enable = false;
  manual.html.enable = false;
  manual.json.enable = false;
  manual.manpages.enable = false;

  home.file."${config.xdg.cacheHome}/.keep".enable = false;
  home.file."${config.xdg.stateHome}/.keep".enable = false;

  targets.darwin.linkApps.enable = false;
  targets.darwin.copyApps.enable = false;
  home.file."Library/Fonts/.home-manager-fonts-version".enable = false;
  launchd.enable = false;
  home.activation.setupLaunchAgents = lib.mkForce (lib.hm.dag.entryAfter [ ] "");
}

{ account, lib, ... }:

{
  imports = [ ../home.nix ];
  home.username = account.username;
  home.homeDirectory = account.homeDirectory;

  targets.darwin.linkApps.enable = false;
  targets.darwin.copyApps.enable = false;
  home.file."Library/Fonts/.home-manager-fonts-version".enable = false;
  launchd.enable = false;
  home.activation.setupLaunchAgents = lib.mkForce (lib.hm.dag.entryAfter [ ] "");
}

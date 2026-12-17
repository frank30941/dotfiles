{ ... }:
let
  manifest = import ../../homebrew-manifest.nix;
in
{
  homebrew = {
    enable = true;
    brews = map (name: { inherit name; trusted = false; })
      (manifest.system ++ manifest.bootstrap
        ++ map (entry: "${entry.tap}/${entry.formula}") manifest.external);
    casks = map (name: { inherit name; trusted = false; }) manifest.casks;
    taps = map (entry: { name = entry.tap; clone_target = entry.url; trusted = false; })
      manifest.external;
    enableBashIntegration = false;
    enableZshIntegration = false;
    enableFishIntegration = false;
    onActivation = {
      autoUpdate = false;
      upgrade = false;
      cleanup = "none";
      extraEnv = {
        HOMEBREW_NO_ANALYTICS = "1";
        HOMEBREW_NO_INSTALL_CLEANUP = "1";
        HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK = "1";
      };
    };
  };
}

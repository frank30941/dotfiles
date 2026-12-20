{ ... }:
{
  launchd.user.agents.dotfiles-disk-watch = {
    serviceConfig = {
      Label = "org.nixos.dotfiles-disk-watch";
      ProgramArguments = [ "/usr/bin/perl" "-e" (builtins.readFile ./disk-watch.pl) ];
      StartCalendarInterval = {
        Weekday = 1;
        Hour = 10;
        Minute = 0;
      };
      ProcessType = "Background";
    };
  };
}

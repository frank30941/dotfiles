{
  description = "Standalone Home Manager and staged nix-darwin configuration";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-26.05-darwin";
    nix-darwin = {
      url = "github:nix-darwin/nix-darwin/nix-darwin-26.05";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    home-manager = {
      url = "github:nix-community/home-manager/release-26.05";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { nixpkgs, home-manager, nix-darwin, ... }:
  let
    account =
      if builtins.pathExists ./account.json
      then builtins.fromJSON (builtins.readFile ./account.json)
      else throw "Use bin/dotfiles home-preview or darwin-preview to supply the local account";
  in {
    darwinConfigurations.local = nix-darwin.lib.darwinSystem {
      specialArgs = { inherit account; };
      modules = [ ./hosts/darwin.nix ];
    };

    packages.aarch64-darwin.skills-manager-cli =
      nixpkgs.legacyPackages.aarch64-darwin.callPackage ./skills-manager-cli.nix { };

    homeConfigurations.local = home-manager.lib.homeManagerConfiguration {
      pkgs = nixpkgs.legacyPackages.aarch64-darwin;
      extraSpecialArgs = { inherit account; };
      modules = [ ./hosts/home.nix ];
    };
  };
}

{ lib, stdenvNoCC, fetchurl }:
assert stdenvNoCC.hostPlatform.system == "aarch64-darwin";
stdenvNoCC.mkDerivation {
  pname = "skills-manager-cli";
  version = "1.46.0";
  src = fetchurl {
    url = "https://github.com/xingkongliang/skills-manager/releases/download/v1.46.0/skills-manager-cli-macOS-arm64";
    hash = "sha256-/YkvoNBpYrPytIYZba8fM+NxQJwKXCJG0rKRbBMVtBQ=";
  };
  dontUnpack = true;
  dontConfigure = true;
  dontBuild = true;
  dontFixup = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/bin"
    cp "$src" "$out/bin/skills-manager-cli"
    chmod 755 "$out/bin/skills-manager-cli"
    runHook postInstall
  '';
  meta = {
    description = "Official pinned Skills Manager CLI with its original code signature";
    homepage = "https://github.com/xingkongliang/skills-manager";
    license = lib.licenses.mit;
    platforms = [ "aarch64-darwin" ];
    mainProgram = "skills-manager-cli";
  };
}

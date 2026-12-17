{ lib, stdenvNoCC, fetchurl }:
assert stdenvNoCC.hostPlatform.system == "aarch64-darwin";
stdenvNoCC.mkDerivation {
  pname = "uv-official-bin";
  version = "0.13.7";
  src = fetchurl {
    url = "https://releases.astral.sh/github/uv/releases/download/0.13.7/uv-aarch64-apple-darwin.tar.gz";
    hash = "sha256-gbgRtX5GJN9+06rBSOA1kQDZli89nc4ArsUz3C4IZzE=";
  };
  dontBuild = true;
  dontConfigure = true;
  dontFixup = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/bin"
    cp uv uvx "$out/bin/"
    chmod 755 "$out/bin/uv" "$out/bin/uvx"
    runHook postInstall
  '';
  meta = {
    description = "Official pinned uv binaries; candidate only";
    homepage = "https://github.com/astral-sh/uv";
    license = with lib.licenses; [ mit asl20 ];
    platforms = [ "aarch64-darwin" ];
    mainProgram = "uv";
  };
}

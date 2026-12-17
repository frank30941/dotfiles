{ lib, stdenvNoCC, fetchurl }:
stdenvNoCC.mkDerivation {
  pname = "pnpm-external-node";
  version = "10.34.9";
  src = fetchurl {
    url = "https://registry.npmjs.org/pnpm/-/pnpm-10.34.9.tgz";
    hash = "sha512-9JtajqD97bRLs8DB1ldQkqU8KVDZW3rRXfEfF5dId6LeOgHAfpNOmyjOcW5RwJqUlixzBtCb4uHksYqMh2L9Mg==";
  };
  dontBuild = true;
  dontConfigure = true;
  dontFixup = true;
  installPhase = ''
    mkdir -p "$out/libexec/pnpm" "$out/bin"
    cp -R . "$out/libexec/pnpm/"
    for command in pnpm pnpx; do
      printf '#!/bin/sh\nexec node "%s/libexec/pnpm/bin/%s.cjs" "$@"\n' "$out" "$command" > "$out/bin/$command"
      chmod 755 "$out/bin/$command"
    done
  '';
  meta = {
    description = "Pinned pnpm using caller-selected Node; no bundled Node runtime";
    homepage = "https://pnpm.io";
    license = lib.licenses.mit;
    platforms = [ "aarch64-darwin" ];
    mainProgram = "pnpm";
  };
}

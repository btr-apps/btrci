{ pkgs }:
let
  src = pkgs.lib.fileset.toSource {
    root = ./.;
    fileset = pkgs.lib.fileset.unions [
      ./src
    ];
  };
in
pkgs.writeShellApplication {
  name = "btrci";
  runtimeInputs = [ pkgs.git pkgs.gh pkgs.python3 pkgs.openssh ];
  text = ''exec python3 -P ${src}/src/btrci/__main__.py "$@"'';
}

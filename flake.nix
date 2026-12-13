{
  description = "btrci: device-graph local, remote, container, and VM CI orchestrator written in BTRC";

  inputs = {
    btrc.url = "github:btr-apps/btrc";
    nixpkgs.follows = "btrc/nixpkgs";
  };

  outputs = { self, btrc, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "aarch64-darwin" ];
      each = body: nixpkgs.lib.genAttrs systems (system: body nixpkgs.legacyPackages.${system});
      workspaceSrc = pkgs: pkgs.lib.fileset.toSource {
        root = ./.;
        fileset = pkgs.lib.fileset.unions [
          ./.github/workflows/local-passes.yml
          ./btrc.toml
          ./src
          ./tests/btrc
        ];
      };
    in {
      packages = each (pkgs: rec {
        btrci = import ./package.nix { inherit pkgs btrc; };
        default = btrci;
      });

      devShells = each (pkgs:
        let
          btrcPkgs = btrc.packages.${pkgs.stdenv.hostPlatform.system};
        in {
          default = pkgs.mkShell {
            hardeningDisable = [ "fortify" ];
            packages = [
              btrcPkgs.btrc-build
              btrcPkgs.btrc-format
              btrcPkgs.btrcc
              btrcPkgs.btrcpy
              btrcPkgs.btrc-native-plan
              pkgs.git
              pkgs.gh
              pkgs.jq
              pkgs.openssh
            ];
          };
        });

      # The tool against a repository of its own, plus pure-BTRC/format checks
      # and full BTRC unit + E2E test suites.
      # A repository that uses the tool builds the same check against its table and workflow:
      #   import "${inputs.btrci}/tests/btrci.nix" { inherit pkgs; tool = inputs.btrci.packages.${system}.btrci; table = ./.github/ci/local.json; workflow = ./.github/workflows/checks.yml; jobs = [ "lint" "checks" ]; }
      checks = each (pkgs:
        let
          system = pkgs.stdenv.hostPlatform.system;
          btrcPkgs = btrc.packages.${system};
        in {
          btrci = import ./tests/btrci.nix {
            inherit pkgs;
            tool = self.packages.${system}.btrci;
          };

          btrc-check = pkgs.runCommand "btrci-btrc-check" {
            nativeBuildInputs = [ btrcPkgs.btrc-build ];
          } ''
            export HOME="$TMPDIR/home"
            export BTRC_CACHE_DIR="$TMPDIR/btrc-cache"
            export BTRC_STATE_DIR="$TMPDIR/btrc-state"
            mkdir -p "$HOME" "$BTRC_CACHE_DIR" "$BTRC_STATE_DIR"
            cp -r ${workspaceSrc pkgs} "$TMPDIR/work"
            chmod -R u+w "$TMPDIR/work"
            cd "$TMPDIR/work"
            btrc-build check --strict-warnings
            touch "$out"
          '';

          btrc-tests = pkgs.runCommand "btrci-btrc-tests" {
            hardeningDisable = [ "fortify" ];
            nativeBuildInputs = [
              btrcPkgs.btrc-build
              pkgs.stdenv.cc
              pkgs.pkg-config
              pkgs.git
              pkgs.jq
              pkgs.bash
            ];
          } ''
            export HOME="$TMPDIR/home"
            export BTRC_CACHE_DIR="$TMPDIR/btrc-cache"
            export BTRC_STATE_DIR="$TMPDIR/btrc-state"
            export BTRCI_DEVICES=none
            mkdir -p "$HOME" "$BTRC_CACHE_DIR" "$BTRC_STATE_DIR"
            cp -r ${workspaceSrc pkgs} "$TMPDIR/work"
            chmod -R u+w "$TMPDIR/work"
            cd "$TMPDIR/work"
            btrc-build test --verbose
            touch "$out"
          '';
        });
    };
}

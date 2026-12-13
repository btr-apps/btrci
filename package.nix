{ pkgs, btrc }:
btrc.lib.buildPackage pkgs {
  name = "btrci";
  src = pkgs.lib.fileset.toSource {
    root = ./.;
    fileset = pkgs.lib.fileset.unions [
      ./src
    ];
  };
  programs = {
    btrci = "src/Main.btrc";
  };
  linkPlan = true;
  # Append runtime tools rather than prefixing so callers and tests can override
  # `gh`, `ssh`, or `git` via PATH when desired.
  wrapperArgs = [
    "--suffix"
    "PATH"
    ":"
    (pkgs.lib.makeBinPath [ pkgs.git pkgs.gh pkgs.openssh ])
  ];
}

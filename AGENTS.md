# btrci

A CI orchestrator and job runner written in BTRC (with the legacy Python package kept alongside until the Nix flake switches over). It runs manifest and ad-hoc jobs on local hosts, SSH peers, Podman containers, and `btrvm` VMs with named locks, N-slot semaphores, and logs, and posts `local/<platform>/<job>` commit statuses that `.github/workflows/local-passes.yml` lets GitHub Actions skip.

- BTRC source: `src/*.btrc` (`src/Main.btrc` builds `./build/bin/btrci`), native WoL socket header `src/native/WolSocket.h`, BTRC tests `tests/btrc/Test*.btrc` and `tests/btrc/E2E*.btrc`.
- Legacy Python source: `src/btrci/`, pytest suite `tests/`, scratch-repo check `tests/btrci.nix`. Run pytest against the native binary with `BTRCI_DEVICES=none BTRCI_BIN=./build/bin/btrci pytest`.
- Verify: `btrc-build check --strict-warnings`, `btrc-build test`, `btrc-build task test`, `btrc-build task lint`, `btrc-build task checks`. Always run tests with `BTRCI_DEVICES=none` so they never reach real machines.
- Never wake, SSH into, or run jobs on real devices from a test. Use fake `gh`, `ssh`, `podman`, and `btrvm` stubs.

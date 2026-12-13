# btrci

A native BTRC CI orchestrator and job runner (`btr-apps/btrci`). It runs manifest and ad-hoc jobs on local hosts, SSH peers, Podman containers, and `btrvm` VMs with named locks, N-slot semaphores, and logs, and posts `local/<platform>/<job>` commit statuses that `.github/workflows/local-passes.yml` lets GitHub Actions skip.

- Source: pure BTRC under `src/*.btrc` (`src/Main.btrc` builds `./build/bin/btrci`; zero C files or shims).
- Tests: `tests/btrc/Test*.btrc` (unit + `local-passes.yml` workflow test), `tests/btrc/E2E*.btrc` (CLI end-to-end against compiled `./build/bin/btrci`), and `tests/btrci.nix` (scratch-repo lifecycle check against the Nix-built binary).
- Verify: `btrc-build check --strict-warnings`, `btrc-build test`, `btrc-build task checks`. Always run tests with `BTRCI_DEVICES=none` so they never reach real machines.
- Never wake, SSH into, or run jobs on real devices from a test. Use fake `gh`, `ssh`, `podman`, and `btrvm` stubs.

# btrci

A Python 3.11+ CI orchestrator (standard library only, plus `git`, `gh`, `ssh`). It runs jobs on local hosts, SSH peers, Podman, and `btrvm` VMs and posts `local/<platform>/<job>` commit statuses that `.github/workflows/local-passes.yml` lets GitHub Actions skip. It is being rewritten in btrc (btr-apps/btrci#2); new code goes in btrc.

- Code: `src/btrci/` (`python -m btrci`, entry `src/btrci/__main__.py`). Tests: `tests/` (pytest) and `tests/btrci.nix` (the tool against a scratch repository).
- Test: `btrc-build task test`, `btrc-build task lint`, `btrc-build task checks`. Run pytest with `BTRCI_DEVICES=none` so it never reaches real machines.
- Never wake, SSH into, or run jobs on real devices from a test. Use the fake `gh`, `ssh`, `podman`, and `btrvm` stubs the tests already build.

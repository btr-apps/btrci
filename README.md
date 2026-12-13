# btrci

Source: https://github.com/btr-apps/btrci

Runs CI jobs across your local host, SSH peers, Podman containers, and ephemeral `btrvm` VMs, then posts GitHub commit statuses so GitHub Actions skips jobs you already passed.

`btrci` schedules jobs from `.github/ci/fleet.toml` (schema 2) or legacy `ci/local.json` and `.github/ci/local.json`, and builds as a native BTRC binary (`btrc-build build`) alongside the legacy Python package during transition. It depends only on `git`, `gh`, and `ssh` at runtime.

## Commands

```sh
btrci plan [--target ...] [--cache ...] [--json] [JOB...]
btrci wake <node> [--devices PATH] [--timeout SEC] [--unlock-session]
btrci run [--parallel] [--wake] [--cache ...] [--no-cache] [--target ...] [--remote NAME] [--log-dir DIR] [JOB...]
btrci exec [--node NAME] [--wake] [--lock NAME]... [--slot NAME=N]... [--log PATH] [--record JOB] [--publish] -- <cmd...>
btrci status [--json]
btrci publish [--remote NAME]
btrci push [--remote NAME] [GIT_PUSH_ARGS...]
btrci lock <name> [--slots N] [--dir DIR] [--no-wait] [--timeout-ms MS] -- <cmd...>
btrci job [NAME=value ...] [--cache-dir DIR] [--no-keep-on-fail] [--log PATH] -- <step> [<step>...]
```

## How it works

- Executes jobs on clean trees across local hosts, remote SSH peers (streaming a clean `git bundle` into a throwaway worktree), Podman containers, and `btrvm` ephemeral VMs.
- Wakes sleeping hosts on demand (`wake` or `run --wake`) using an SSH probe, UDP Wake-on-LAN (`wake.wol_mac`), or `wake.power_hook`. If a host pauses at stage-1 initrd LUKS unlock (`wake.initrd_ssh_port`), `btrci` exits with code 2 and prints the unlock `ssh -p <port>` command.
- Attaches declared `[caches.<name>]` explicitly via `--cache default`, `--cache name1,name2`, or `--no-cache` (`--cache none`), mapping them to environment variables, Podman `-v` mounts, or `btrvm run-ephemeral --share` flags.
- Deduplicates work across rebases, amends, and concurrent runs using content-addressed input digests, shared receipts (`<git-common-dir>/btrci/trees/`, `~/.cache/btrci/receipts/`, `refs/notes/btrci`, optional `--check-github`), and atomic `fcntl.flock` in-flight log attachment.
- Absorbs standalone lock, slot-semaphore, and clean-clone job scripts: `btrci lock` holds named exclusive locks or N-slot semaphores (such as two-slot `btrcc-build`), `btrci job` runs CI steps in a fresh `--no-hardlinks` clone of `HEAD`, and `btrci exec` runs ad-hoc commands on Mac, Linux PC (SSH), Podman, or `btrvm` with locks, slots, logs, and optional status publishing. Manifest jobs can also declare `lock_slots = { btrcc-build = 2 }`.
- Stays compatible with existing `local.json` tables, `"light": true` groups, failure retraction, and `refs/btrci/<sha>` holding-ref pushes. Remote resolution checks `--remote`, `github`, the branch's tracking remote, and any `github.com` remote before falling back to `origin`.

## Device graph

Configure reachable nodes in `--devices <path>`, `$BTRCI_DEVICES`, `~/.config/btrci/devices.toml`, or `/etc/btrci/devices.toml`. Without a file, `btrci` synthesizes the local host automatically.

```toml
schema = 1
local_node = "mbp21"

[nodes.mbp21]
kind = "host"
transport = "local"
cpus = 10
ram_gib = 64
capabilities = { os = ["macos"], arch = ["arm64"], gpu = ["apple-metal"], isolation = ["bare-metal", "sandbox"] }

[nodes.FRACTAL-NORTH]
kind = "host"
transport = "ssh://agent@192.168.50.67"
cpus = 16
ram_gib = 62
capabilities = { os = ["linux"], arch = ["x86_64"], gpu = ["nvidia-cuda"], isolation = ["bare-metal", "sandbox"] }
wake = { wol_mac = "aa:bb:cc:dd:ee:ff", broadcast = "192.168.50.255", initrd_ssh_port = 2222 }

[nodes.podman-linux-x64]
kind = "podman"
parent = "FRACTAL-NORTH"
image = "btrc-devcontainer:latest"
capabilities = { os = ["linux"], arch = ["x86_64"], isolation = ["sandbox"] }

[nodes.win11-dev-x64]
kind = "btrvm"
parent = "FRACTAL-NORTH"
vm_dir = "/var/lib/btrvm/win11-dev-x64"
checkpoint = "win11-dev-ready"
guest_shell = "pwsh"
capabilities = { os = ["windows"], arch = ["x86_64"], isolation = ["vm-ephemeral"] }
```

## GitHub Actions integration

`.github/workflows/local-passes.yml` reads commit statuses posted by the repository owner or `inputs.trusted_creator` (defaulting to `schiffy91` so organization-owned repos trust the owner's account) and outputs passing `local/*` contexts as JSON:

```yaml
jobs:
  local:
    uses: btr-apps/btrci/.github/workflows/local-passes.yml@<commit>
    permissions:
      statuses: read

  checks:
    needs: local
    if: ${{ !contains(fromJSON(needs.local.outputs.passed), 'local/linux-x86_64/checks') }}
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - run: .github/ci/checks.sh
```

## Install, platforms, and testing

The Nix flake builds on `x86_64-linux`, `aarch64-linux`, and `aarch64-darwin`, and can dispatch to Windows guests through `btrvm`.

```sh
nix run github:btr-apps/btrci -- plan
btrc-build build         # compile native BTRC binary (./build/bin/btrci)
btrc-build test          # BTRC unit and E2E suites
btrc-build check         # pure-BTRC and format checks
btrc-build task test     # pytest suite (BTRCI_DEVICES=none; pass BTRCI_BIN=./build/bin/btrci for native parity)
btrc-build task lint     # ruff check and ruff format --check
btrc-build task checks   # every flake check
```

"""Tests for `.github/workflows/local-passes.yml` status filtering and creator trust."""

from __future__ import annotations

import json
import os
import re
import subprocess
import textwrap
from pathlib import Path
from typing import Any

import pytest

from conftest import REPO_ROOT, make_executable

WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "local-passes.yml"


def _extract_run_script(workflow_text: str) -> str:
    match = re.search(
        r"(?m)^(?P<indent>[ \t]+)run:\s*\|\s*\n(?P<body>(?:\1[ \t]+.*\n?|\n)+)", workflow_text
    )
    assert match is not None, "could not locate `run: |` step in local-passes.yml"
    return textwrap.dedent(match.group("body"))


def _extract_default_trusted_creator(workflow_text: str) -> str:
    match = re.search(r"(?ms)trusted_creator:.*?default:\s*([^\n#]+)", workflow_text)
    assert match is not None, "trusted_creator input default missing from local-passes.yml"
    return match.group(1).strip().strip("'\"")


def _run_local_passes_step(
    tmp_path: Path,
    *,
    repo: str,
    statuses: list[dict[str, Any]],
    trusted_creator: str | None = None,
    commit: str = "0123456789abcdef0123456789abcdef01234567",
) -> list[str]:
    workflow_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    script = _extract_run_script(workflow_text)
    effective_trusted = (
        _extract_default_trusted_creator(workflow_text)
        if trusted_creator is None
        else trusted_creator
    )

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    payload_file = tmp_path / "statuses.json"
    payload_file.write_text(json.dumps(statuses), encoding="utf-8")
    github_output = tmp_path / "github_output.txt"
    github_output.write_text("", encoding="utf-8")
    api_log = tmp_path / "gh_api.log"

    make_executable(
        bin_dir / "gh",
        f"""#!/bin/sh
echo "$*" >> "{api_log}"
cat "{payload_file}"
""",
    )

    owner = repo.split("/", 1)[0]
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["GITHUB_REPOSITORY"] = repo
    env["GITHUB_REPOSITORY_OWNER"] = owner
    env["COMMIT"] = commit
    env["TRUSTED_CREATOR"] = effective_trusted
    env["GITHUB_OUTPUT"] = str(github_output)

    proc = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"api repos/{repo}/commits/{commit}/statuses?per_page=100" in api_log.read_text(
        encoding="utf-8"
    )
    output_lines = github_output.read_text(encoding="utf-8").strip().splitlines()
    assert output_lines and output_lines[-1].startswith("passed="), (
        f"unexpected GITHUB_OUTPUT: {output_lines!r}\nstdout:\n{proc.stdout}"
    )
    passed = json.loads(output_lines[-1].split("=", 1)[1])
    assert isinstance(passed, list)
    return passed


def test_workflow_passes_trusted_creator_via_env_only() -> None:
    text = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert _extract_default_trusted_creator(text) == "schiffy91"
    assert "TRUSTED_CREATOR: ${{ inputs.trusted_creator }}" in text
    assert "${{ inputs." not in _extract_run_script(text)


@pytest.mark.parametrize(
    "repo",
    [
        "btr-apps/btrc",
        "btr-apps/btrci",
        "schiffy-os/nixos",
        "schiffy-gaming/steam-cli",
        "schiffy-web/site",
    ],
)
def test_org_repos_trust_owner_account_and_reject_untrusted_creators(
    tmp_path: Path, repo: str
) -> None:
    statuses = [
        {
            "id": 1,
            "context": "local/linux-x86_64/checks",
            "state": "success",
            "created_at": "2026-12-13T00:00:00Z",
            "creator": {"login": "schiffy91"},
        },
        {
            "id": 2,
            "context": "local/macos-arm64/unit",
            "state": "success",
            "created_at": "2026-12-13T00:00:01Z",
            "creator": {"login": "schiffy91"},
        },
        {
            "id": 3,
            "context": "ci/unrelated",
            "state": "success",
            "created_at": "2026-12-13T00:00:02Z",
            "creator": {"login": "schiffy91"},
        },
        {
            "id": 4,
            "context": "local/linux-x86_64/spoofed",
            "state": "success",
            "created_at": "2026-12-13T00:00:03Z",
            "creator": {"login": "untrusted-third-party"},
        },
        {
            "id": 5,
            "context": "local/linux-x86_64/bot-spoof",
            "state": "success",
            "created_at": "2026-12-13T00:00:04Z",
            "creator": {"login": "dependabot[bot]"},
        },
        {
            "id": 6,
            "context": "local/linux-x86_64/null-creator",
            "state": "success",
            "created_at": "2026-12-13T00:00:05Z",
            "creator": None,
        },
        {
            "id": 7,
            "context": "local/linux-x86_64/missing-login",
            "state": "success",
            "created_at": "2026-12-13T00:00:06Z",
            "creator": {},
        },
    ]

    passed = _run_local_passes_step(tmp_path, repo=repo, statuses=statuses)
    assert passed == ["local/linux-x86_64/checks", "local/macos-arm64/unit"]


def test_personal_repo_and_custom_trusted_creator_override(tmp_path: Path) -> None:
    statuses = [
        {
            "id": 1,
            "context": "local/linux-x86_64/from-owner",
            "state": "success",
            "created_at": "2026-12-13T00:00:00Z",
            "creator": {"login": "alice"},
        },
        {
            "id": 2,
            "context": "local/linux-x86_64/from-bob",
            "state": "success",
            "created_at": "2026-12-13T00:00:00Z",
            "creator": {"login": "bob"},
        },
        {
            "id": 3,
            "context": "local/linux-x86_64/from-default",
            "state": "success",
            "created_at": "2026-12-13T00:00:00Z",
            "creator": {"login": "schiffy91"},
        },
        {
            "id": 4,
            "context": "local/linux-x86_64/from-eve",
            "state": "success",
            "created_at": "2026-12-13T00:00:00Z",
            "creator": {"login": "eve"},
        },
    ]

    # Empty trusted_creator restricts strictly to $GITHUB_REPOSITORY_OWNER
    owner_only = _run_local_passes_step(
        tmp_path, repo="alice/personal", statuses=statuses, trusted_creator=""
    )
    assert owner_only == ["local/linux-x86_64/from-owner"]

    # Explicit comma-separated trusted_creator overrides default cleanly
    org_custom = _run_local_passes_step(
        tmp_path, repo="acme-org/app", statuses=statuses, trusted_creator="alice, bob"
    )
    assert org_custom == ["local/linux-x86_64/from-bob", "local/linux-x86_64/from-owner"]


def test_retraction_tiebreak_and_untrusted_poison_resistance(tmp_path: Path) -> None:
    statuses = [
        # GitHub returns newest first: same-second retraction (id=20 failure beats id=19 success)
        {
            "id": 20,
            "context": "local/linux-x86_64/retracted-same-sec",
            "state": "failure",
            "created_at": "2026-12-13T01:00:00Z",
            "creator": {"login": "schiffy91"},
        },
        {
            "id": 19,
            "context": "local/linux-x86_64/retracted-same-sec",
            "state": "success",
            "created_at": "2026-12-13T01:00:00Z",
            "creator": {"login": "schiffy91"},
        },
        # Later failure revokes earlier success
        {
            "id": 22,
            "context": "local/linux-x86_64/retracted-later",
            "state": "failure",
            "created_at": "2026-12-13T01:05:00Z",
            "creator": {"login": "schiffy91"},
        },
        {
            "id": 21,
            "context": "local/linux-x86_64/retracted-later",
            "state": "success",
            "created_at": "2026-12-13T01:00:00Z",
            "creator": {"login": "schiffy91"},
        },
        # Untrusted failure after trusted success cannot revoke trusted pass
        {
            "id": 30,
            "context": "local/linux-x86_64/kept",
            "state": "failure",
            "created_at": "2026-12-13T02:00:00Z",
            "creator": {"login": "untrusted-actor"},
        },
        {
            "id": 25,
            "context": "local/linux-x86_64/kept",
            "state": "success",
            "created_at": "2026-12-13T01:00:00Z",
            "creator": {"login": "schiffy91"},
        },
    ]

    passed = _run_local_passes_step(tmp_path, repo="btr-apps/btrc", statuses=statuses)
    assert passed == ["local/linux-x86_64/kept"]

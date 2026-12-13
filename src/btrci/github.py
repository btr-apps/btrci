"""GitHub commit status publishing, retraction, querying, and holding-ref push."""

from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Iterable
from typing import Any

from btrci.dedupe import ReceiptStore
from btrci.git_ops import GitRepo

ORG_TRUSTED_CREATORS: dict[str, tuple[str, ...]] = {
    "btr-apps": ("schiffy91",),
    "schiffy-os": ("schiffy91",),
    "schiffy-gaming": ("schiffy91",),
    "schiffy-web": ("schiffy91",),
}


class GitHubError(RuntimeError):
    """Raised when `gh api` fails during publish or retract."""


def _split_logins(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def trusted_status_creators(
    repo: str,
    *,
    owner: str | None = None,
    trusted_creators: Iterable[str] = (),
) -> frozenset[str]:
    """Return GitHub logins trusted to author `local/*` commit statuses for `repo`.

    Organization-owned repositories cannot appear as `.creator.login` on a commit status
    (GitHub records the user account that posted the status), so known owner organizations
    automatically trust their owner account unless overridden by an explicit `owner`.
    """
    repo_owner = repo.split("/", 1)[0].strip() if "/" in repo else ""
    allowed: set[str] = set()
    if repo_owner:
        allowed.add(repo_owner)
    explicit_owners = _split_logins(owner)
    allowed.update(explicit_owners)
    for item in trusted_creators:
        allowed.update(_split_logins(item))
    if repo_owner in ORG_TRUSTED_CREATORS and (
        not explicit_owners or explicit_owners == (repo_owner,)
    ):
        allowed.update(ORG_TRUSTED_CREATORS[repo_owner])
    return frozenset(allowed)


def post_status(
    repo: str,
    commit: str,
    context: str,
    state: str,
    description: str,
) -> None:
    """Post a single commit status via `gh api` using the exact legacy contract."""
    command = [
        "gh",
        "api",
        "--method",
        "POST",
        f"repos/{repo}/statuses/{commit}",
        "-f",
        f"state={state}",
        "-f",
        f"context={context}",
        "-f",
        f"description={description[:140]}",
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise GitHubError(f"btrci: could not post {context}: {result.stderr.strip()}")


def query_passed_statuses(
    repo: str,
    commit: str,
    *,
    owner: str | None = None,
    trusted_creators: Iterable[str] = (),
) -> set[str]:
    """Query GitHub for trusted passing `local/*` statuses on `commit`.

    Fails soft (returns empty set) when offline or `gh` is unavailable so local
    planning and execution never block on GitHub API reachability.
    """
    command = [
        "gh",
        "api",
        f"repos/{repo}/commits/{commit}/statuses?per_page=100",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    if result.returncode != 0 or not result.stdout.strip():
        return set()
    try:
        statuses = json.loads(result.stdout)
    except json.JSONDecodeError:
        return set()
    if not isinstance(statuses, list):
        return set()

    allowed_creators = trusted_status_creators(
        repo,
        owner=owner,
        trusted_creators=trusted_creators,
    )
    latest_by_context: dict[str, tuple[str, int, str]] = {}
    for item in statuses:
        if not isinstance(item, dict):
            continue
        context = item.get("context")
        if not isinstance(context, str) or not context.startswith("local/"):
            continue
        creator = item.get("creator")
        raw_login = creator.get("login") if isinstance(creator, dict) else None
        login = raw_login if isinstance(raw_login, str) else ""
        if allowed_creators and login not in allowed_creators:
            continue
        created_at = str(item.get("created_at", ""))
        raw_id = item.get("id", 0)
        status_id = raw_id if isinstance(raw_id, int) and not isinstance(raw_id, bool) else 0
        state = str(item.get("state", ""))
        prev = latest_by_context.get(context)
        if prev is None or (created_at, status_id) >= (prev[0], prev[1]):
            latest_by_context[context] = (created_at, status_id, state)

    return {ctx for ctx, (_, _, state) in latest_by_context.items() if state == "success"}


def publish_commit(
    *,
    store: ReceiptStore,
    repo_slug: str,
    commit: str,
    tree_hash: str,
) -> list[dict[str, Any]]:
    """Publish all recorded `local/<platform>/<job>` receipts for `commit`."""
    entries = store.list_for_commit(commit, tree_hash, include_notes=True)
    published_entries: list[dict[str, Any]] = []
    for entry in entries:
        minutes = max(1, round(int(entry.get("seconds", 0)) / 60))
        cold_tag = " (cold)" if entry.get("cache_mode") == "none" else ""
        description = f"passed on {entry['host']} in {minutes} min{cold_tag}"
        post_status(repo_slug, commit, entry["context"], "success", description)
        published = dict(entry.get("published", {}))
        published[commit] = int(time.time())
        updated = dict(entry)
        updated["published"] = published
        store.update_tree_receipt(tree_hash, str(entry["job"]), updated)
        published_entries.append(updated)
        print(f"btrci: posted {entry['context']}", flush=True)
    return published_entries


def retract_published(
    *,
    repo_slug: str,
    earlier: dict[str, Any],
    host_name: str,
) -> None:
    """Post `failure` on every commit where a now-failing job had been published."""
    for published_commit in earlier.get("published", {}):
        post_status(
            repo_slug,
            published_commit,
            str(earlier["context"]),
            "failure",
            f"failed on {host_name} after an earlier local pass",
        )


def _infer_remote_from_push_args(git_repo: GitRepo, push_args: list[str]) -> str | None:
    remotes = set(git_repo.remotes())
    for arg in push_args:
        if arg.startswith("-"):
            continue
        if arg in remotes:
            return arg
        break
    return None


def push_commit(
    *,
    git_repo: GitRepo,
    store: ReceiptStore,
    preferred_remote: str | None,
    push_args: list[str],
) -> int:
    """Push holding ref `refs/btrci/<sha>`, publish all statuses, clean up, then `git push`."""
    commit = git_repo.head()
    tree_hash = git_repo.tree(commit)
    entries = store.list_for_commit(commit, tree_hash, include_notes=True)

    arg_remote = _infer_remote_from_push_args(git_repo, push_args)
    remote_hint = preferred_remote or arg_remote

    if not entries:
        print(
            f"btrci: nothing is recorded for {commit[:12]}; pushing as it is",
            flush=True,
        )
        final_args = list(push_args)
        if preferred_remote and arg_remote is None:
            final_args.insert(0, preferred_remote)
        return subprocess.run(["git", "push", *final_args], cwd=str(git_repo.root)).returncode

    remote_name, repo_slug = git_repo.detect_github_remote(preferred=remote_hint)
    held = f"refs/btrci/{commit}"
    git_repo.run("push", "--quiet", remote_name, f"{commit}:{held}")
    try:
        publish_commit(
            store=store,
            repo_slug=repo_slug,
            commit=commit,
            tree_hash=tree_hash,
        )
    finally:
        git_repo.run("push", "--quiet", remote_name, f":{held}", check=False)

    final_args = list(push_args)
    if arg_remote is None and (preferred_remote or remote_name != "origin"):
        # Insert resolved remote before positional refspecs while preserving flags.
        flags = [a for a in final_args if a.startswith("-")]
        positionals = [a for a in final_args if not a.startswith("-")]
        final_args = [*flags, remote_name, *positionals]
    return subprocess.run(["git", "push", *final_args], cwd=str(git_repo.root)).returncode

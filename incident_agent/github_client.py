"""Fetches recent commits with real diffs/metadata for correlation.

Uses the real GitHub REST API when GITHUB_TOKEN + GITHUB_REPO are set.
Otherwise falls back to a local fixture (data/mock_repo/commits.json) that
has the exact same shape (sha, author, message, files_changed, diff,
committed_at) so downstream correlation logic is identical either way.
"""
import json
from datetime import datetime, timezone

import requests

from incident_agent import config
from incident_agent.models import Commit


def _parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def fetch_recent_commits(since: datetime | None = None, limit: int = 20) -> list[Commit]:
    if config.GITHUB_AVAILABLE:
        return _fetch_from_github(since, limit)
    return _fetch_from_mock(since, limit)


def _fetch_from_mock(since, limit) -> list[Commit]:
    path = config.MOCK_REPO_DIR / "commits.json"
    raw = json.loads(path.read_text())
    commits = []
    for c in raw:
        committed_at = _parse_dt(c["committed_at"])
        if since and committed_at < since:
            continue
        commits.append(Commit(
            sha=c["sha"],
            author=c["author"],
            message=c["message"],
            committed_at=committed_at,
            files_changed=c["files_changed"],
            diff=c["diff"],
            deploy_at=_parse_dt(c["deploy_at"]) if c.get("deploy_at") else None,
        ))
    commits.sort(key=lambda c: c.committed_at, reverse=True)
    return commits[:limit]


def _fetch_from_github(since, limit) -> list[Commit]:
    headers = {
        "Authorization": f"Bearer {config.GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    params = {"per_page": limit}
    if since:
        params["since"] = since.astimezone(timezone.utc).isoformat()

    resp = requests.get(
        f"https://api.github.com/repos/{config.GITHUB_REPO}/commits",
        headers=headers, params=params, timeout=15,
    )
    resp.raise_for_status()
    entries = resp.json()

    commits = []
    for entry in entries:
        sha = entry["sha"]
        detail = requests.get(
            f"https://api.github.com/repos/{config.GITHUB_REPO}/commits/{sha}",
            headers=headers, timeout=15,
        )
        detail.raise_for_status()
        d = detail.json()
        files_changed = [f["filename"] for f in d.get("files", [])]
        diff = "\n".join(f.get("patch", "") for f in d.get("files", []) if f.get("patch"))
        commits.append(Commit(
            sha=sha,
            author=entry["commit"]["author"]["name"],
            message=entry["commit"]["message"],
            committed_at=_parse_dt(entry["commit"]["author"]["date"]),
            files_changed=files_changed,
            diff=diff,
        ))
    return commits

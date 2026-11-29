"""Daily read-only discovery scanner for public AI ecosystem projects.

The scanner uses only public read endpoints. Sources are controlled with the
comma-separated ``PLATFORMS`` environment variable (default: all sources).
Supported values are ``github``, ``gitlab``, and ``huggingface``.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

QUERIES = {
    "artificial-intelligence": "topic:artificial-intelligence archived:false",
    "agents": "(topic:agents OR topic:llm-agents OR topic:autonomous-agents) archived:false",
    "research": "(topic:research OR topic:developer-tools) archived:false",
}

HUGGINGFACE_QUERIES = {
    "artificial-intelligence": "artificial intelligence",
    "agents": "agents",
    "research": "developer tools",
}
GITLAB_QUERIES = {
    "artificial-intelligence": "artificial intelligence",
    "agents": "agents",
    "research": "developer tools",
}
SUPPORTED_PLATFORMS = ("github", "gitlab", "huggingface")
USER_AGENT = "handasa-ecosystem-hub/2.0"


def get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    """Fetch JSON from a fixed HTTPS API endpoint with a bounded timeout."""
    request_headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=20) as response:  # nosec B310: URLs are fixed API hosts
        return json.loads(response.read().decode())


def _token_header(variable: str, scheme: str = "Bearer") -> dict[str, str]:
    token = os.environ.get(variable, "").strip()
    return {"Authorization": f"{scheme} {token}"} if token else {}


def github_get(path: str) -> dict[str, Any]:
    """Read a GitHub API path, optionally authenticated with a read token."""
    return get_json(
        "https://api.github.com" + path,
        {"Accept": "application/vnd.github+json", **_token_header("GITHUB_READ_TOKEN")},
    )


def scan_github(per_query: int) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    for category, query in QUERIES.items():
        params = urllib.parse.urlencode(
            {"q": query, "sort": "stars", "order": "desc", "per_page": per_query}
        )
        data = github_get(f"/search/repositories?{params}")
        for item in data.get("items", []):
            projects.append(
                {
                    "source": "github",
                    "category": category,
                    "full_name": item["full_name"],
                    "url": item["html_url"],
                    "description": item.get("description") or "",
                    "stars": item.get("stargazers_count", 0),
                    "forks": item.get("forks_count", 0),
                    "downloads": None,
                    "language": item.get("language"),
                    "pushed_at": item.get("pushed_at"),
                    "license": (item.get("license") or {}).get("spdx_id"),
                }
            )
    return projects


def scan_gitlab(per_query: int) -> list[dict[str, Any]]:
    """Search public GitLab projects using the official Projects API."""
    projects: list[dict[str, Any]] = []
    for category, query in GITLAB_QUERIES.items():
        params = urllib.parse.urlencode(
            {
                "search": query,
                "archived": "false",
                "visibility": "public",
                "order_by": "star_count",
                "sort": "desc",
                "per_page": per_query,
            }
        )
        data = get_json(
            f"https://gitlab.com/api/v4/projects?{params}",
            _token_header("GITLAB_READ_TOKEN", "Bearer"),
        )
        for item in data:
            projects.append(
                {
                    "source": "gitlab",
                    "category": category,
                    "full_name": item.get("path_with_namespace") or item.get("name", ""),
                    "url": item.get("web_url", ""),
                    "description": item.get("description") or "",
                    "stars": item.get("star_count", 0),
                    "forks": item.get("forks_count", 0),
                    "downloads": None,
                    "language": item.get("language"),
                    "pushed_at": item.get("last_activity_at"),
                    "license": (item.get("license") or {}).get("key"),
                }
            )
    return projects


def scan_huggingface(per_query: int) -> list[dict[str, Any]]:
    """Search public Hugging Face models through the Hub API."""
    projects: list[dict[str, Any]] = []
    for category, query in HUGGINGFACE_QUERIES.items():
        params = urllib.parse.urlencode(
            {"search": query, "sort": "downloads", "direction": -1, "limit": per_query}
        )
        data = get_json(
            f"https://huggingface.co/api/models?{params}",
            _token_header("HF_READ_TOKEN"),
        )
        for item in data:
            model_id = item.get("id") or item.get("modelId")
            if not model_id:
                continue
            projects.append(
                {
                    "source": "huggingface",
                    "category": category,
                    "full_name": model_id,
                    "url": f"https://huggingface.co/{model_id}",
                    "description": "",
                    "stars": item.get("likes", 0),
                    "likes": item.get("likes", 0),
                    "forks": None,
                    "downloads": item.get("downloads", 0),
                    "language": None,
                    "pushed_at": item.get("lastModified"),
                    "license": None,
                    "pipeline_tag": item.get("pipeline_tag"),
                    "tags": item.get("tags", []),
                }
            )
    return projects


def configured_platforms() -> tuple[str, ...]:
    """Return validated platforms from PLATFORMS, defaulting to all three."""
    raw = os.environ.get("PLATFORMS", ",".join(SUPPORTED_PLATFORMS))
    requested = tuple(dict.fromkeys(part.strip().lower() for part in raw.split(",") if part.strip()))
    unknown = sorted(set(requested) - set(SUPPORTED_PLATFORMS))
    if unknown:
        raise ValueError(f"Unsupported PLATFORMS: {', '.join(unknown)}")
    if not requested:
        raise ValueError("PLATFORMS must contain at least one supported platform")
    return requested


def _deduplicate(projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique = {(project["source"], project["full_name"]): project for project in projects}
    return sorted(
        unique.values(),
        key=lambda row: (row.get("stars") or 0, row.get("downloads") or 0),
        reverse=True,
    )


def scan(per_query: int = 10, platforms: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Scan enabled platforms and preserve errors from individual sources."""
    selected = platforms or configured_platforms()
    scanners: dict[str, Callable[[int], list[dict[str, Any]]]] = {
        "github": scan_github,
        "gitlab": scan_gitlab,
        "huggingface": scan_huggingface,
    }
    projects: list[dict[str, Any]] = []
    source_errors: dict[str, str] = {}
    for platform in selected:
        try:
            projects.extend(scanners[platform](per_query))
        except (OSError, ValueError, KeyError, json.JSONDecodeError, urllib.error.URLError) as exc:
            source_errors[platform] = f"{type(exc).__name__}: {exc}"

    if not projects and source_errors:
        raise RuntimeError(f"All enabled discovery sources failed: {source_errors}")
    return {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "sources": list(selected),
        "source_errors": source_errors,
        "projects": _deduplicate(projects),
    }


def main() -> int:
    try:
        result = scan(int(os.environ.get("RESULTS_PER_QUERY", "10")))
        output = Path(os.environ.get("TRENDING_OUTPUT", "reports/trending.json"))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"Trending scan failed closed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

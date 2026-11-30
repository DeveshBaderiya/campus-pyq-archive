"""Upload OCR-processed PDFs to sharded GitHub Releases using gh CLI with 1000-asset overflow."""

from __future__ import annotations

import json
import subprocess
import time
from functools import lru_cache
from pathlib import Path

_FULL_RELEASES: set[tuple[str, str]] = set()


def clear_release_caches() -> None:
    """Clear in-memory release existence and capacity caches (used in tests)."""
    ensure_release_exists.cache_clear()
    _FULL_RELEASES.clear()


def _is_rate_limit_error(result: subprocess.CompletedProcess[str]) -> bool:
    message = f"{result.stdout}\n{result.stderr}".lower()
    return "rate limit exceeded" in message or "secondary rate limit" in message


def _is_asset_limit_error(result: subprocess.CompletedProcess[str]) -> bool:
    message = f"{result.stdout}\n{result.stderr}".lower()
    return (
        "1000 assets per release" in message
        or "file_count limited" in message
        or "too many assets" in message
    )


def _rate_limit_wait_seconds() -> float:
    result = subprocess.run(
        ["gh", "api", "rate_limit"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        try:
            reset = float(json.loads(result.stdout)["resources"]["core"]["reset"])
            return max(5.0, min(reset - time.time() + 5.0, 3600.0))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            pass
    return 60.0


def _run_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    for _ in range(3):
        if result.returncode == 0 or not _is_rate_limit_error(result):
            return result
        time.sleep(_rate_limit_wait_seconds())
        result = subprocess.run(args, capture_output=True, text=True, check=False)
    return result


@lru_cache(maxsize=512)
def ensure_release_exists(repo: str, tag: str) -> None:
    """Create the GitHub Release tag if it does not already exist."""
    view = _run_gh(["gh", "release", "view", tag, "--repo", repo])
    if view.returncode == 0:
        return

    create = _run_gh(
        [
            "gh",
            "release",
            "create",
            tag,
            "--repo",
            repo,
            "--title",
            f"PYQ Archive ({tag})",
            "--notes",
            "Automated OCR-processed university PYQ PDFs.",
        ],
    )
    if create.returncode != 0:
        # Handle race condition when matrix workers create the same release concurrently
        recheck = _run_gh(
            ["gh", "release", "view", tag, "--repo", repo],
        )
        if recheck.returncode != 0:
            raise RuntimeError(f"Failed creating release {tag}: {create.stderr.strip()}")


def _candidate_release_tags(base_tag: str, max_parts: int = 12) -> list[str]:
    return [base_tag] + [f"{base_tag}-p{idx}" for idx in range(2, max_parts + 1)]


def upload_pdf_to_release(repo: str, tag: str, asset_name: str, pdf_path: Path) -> str:
    """Upload one OCR'd PDF to a GitHub Release, rolling over to -p2/-p3 at the 1000-asset cap."""
    staged_path = pdf_path.parent / asset_name
    if staged_path.resolve() != pdf_path.resolve():
        staged_path.write_bytes(pdf_path.read_bytes())

    last_error = ""
    for candidate_tag in _candidate_release_tags(tag):
        if (repo, candidate_tag) in _FULL_RELEASES:
            continue
        ensure_release_exists(repo, candidate_tag)
        upload = _run_gh(
            ["gh", "release", "upload", candidate_tag, str(staged_path), "--repo", repo, "--clobber"],
        )
        if upload.returncode == 0:
            return f"https://github.com/{repo}/releases/download/{candidate_tag}/{asset_name}"
        if _is_asset_limit_error(upload):
            _FULL_RELEASES.add((repo, candidate_tag))
            last_error = upload.stderr.strip() or upload.stdout.strip()
            continue
        raise RuntimeError(f"Failed uploading {asset_name} to {candidate_tag}: {upload.stderr.strip()}")

    raise RuntimeError(f"All overflow release buckets full for {tag}: {last_error}")

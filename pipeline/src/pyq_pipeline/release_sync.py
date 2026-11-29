"""Upload OCR-processed PDFs to sharded GitHub Releases using gh CLI."""

from __future__ import annotations

import subprocess
from pathlib import Path


def ensure_release_exists(repo: str, tag: str) -> None:
    """Create the GitHub Release tag if it does not already exist."""
    view = subprocess.run(
        ["gh", "release", "view", tag, "--repo", repo],
        capture_output=True,
        text=True,
        check=False,
    )
    if view.returncode == 0:
        return

    create = subprocess.run(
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
        capture_output=True,
        text=True,
        check=False,
    )
    if create.returncode != 0:
        # Handle race condition when matrix workers create the same release concurrently
        recheck = subprocess.run(
            ["gh", "release", "view", tag, "--repo", repo],
            capture_output=True,
            text=True,
            check=False,
        )
        if recheck.returncode != 0:
            raise RuntimeError(f"Failed creating release {tag}: {create.stderr.strip()}")


def upload_pdf_to_release(repo: str, tag: str, asset_name: str, pdf_path: Path) -> str:
    """Upload one OCR'd PDF to a GitHub Release and return its public download URL."""
    ensure_release_exists(repo, tag)
    staged_path = pdf_path.parent / asset_name
    if staged_path.resolve() != pdf_path.resolve():
        staged_path.write_bytes(pdf_path.read_bytes())

    upload = subprocess.run(
        ["gh", "release", "upload", tag, str(staged_path), "--repo", repo, "--clobber"],
        capture_output=True,
        text=True,
        check=False,
    )
    if upload.returncode != 0:
        raise RuntimeError(f"Failed uploading {asset_name} to {tag}: {upload.stderr.strip()}")

    return f"https://github.com/{repo}/releases/download/{tag}/{asset_name}"

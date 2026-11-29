"""Zero-password GitHub Issue alerts, optional SMTP email, and GitHub Gist status publisher."""

from __future__ import annotations

import json
import os
import smtplib
import urllib.request
from email.message import EmailMessage


def read_github_gist_json(gist_id: str, filename: str) -> dict:
    """Read one JSON file from a public GitHub Gist without failing if absent."""
    req = urllib.request.Request(
        f"https://api.github.com/gists/{gist_id}",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "campus-pyq-watcher",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        content = payload.get("files", {}).get(filename, {}).get("content", "")
        return json.loads(content) if content else {}
    except Exception:
        return {}


def update_github_gist(gist_id: str, token: str, files_map: dict[str, dict]) -> None:
    """Update one or more JSON files in a GitHub Gist."""
    body = json.dumps(
        {"files": {fname: {"content": json.dumps(data, indent=2)} for fname, data in files_map.items()}}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.github.com/gists/{gist_id}",
        data=body,
        method="PATCH",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "campus-pyq-watcher",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status >= 300:
            raise RuntimeError(f"Gist update failed with HTTP {resp.status}")


def format_change_summary(
    status: dict,
    added: list[dict],
    modified: list[dict],
    removed: list[str],
    site_url: str,
    repo_url: str,
) -> tuple[str, str]:
    """Build consistent subject and body text for both email and GitHub Issue alerts."""
    subject = f"[PYQ Watcher] {len(added)} new / {len(modified)} updated files on FTP"
    added_lines = "\n".join(f"- `+` `{item['ftp_path']}` ({item['size']} bytes)" for item in added[:50])
    mod_lines = "\n".join(f"- `~` `{item['ftp_path']}` ({item['size']} bytes)" for item in modified[:30])
    rem_lines = "\n".join(f"- `-` `{path}`" for path in removed[:30])

    body = f"""New PYQ FTP changes detected on `{status.get('host')}`.

- **Checked at:** {status.get('checked_at')}
- **Diff hash:** `{status.get('diff_hash')}`
- **Added:** {len(added)} | **Modified:** {len(modified)} | **Removed:** {len(removed)}

### Added files (showing up to 50)
{added_lines or '- (none)'}

### Modified files (showing up to 30)
{mod_lines or '- (none)'}

### Removed files (showing up to 30)
{rem_lines or '- (none)'}

- Live site: {site_url}
- Actions: {repo_url}/actions
"""
    return subject, body


def send_github_issue_alert(
    repo: str,
    token: str,
    status: dict,
    added: list[dict],
    modified: list[dict],
    removed: list[str],
    site_url: str,
) -> str:
    """Open a GitHub Issue assigned to the repo owner (triggers GitHub's zero-password email alert)."""
    repo_url = f"https://github.com/{repo}"
    title, body = format_change_summary(status, added, modified, removed, site_url, repo_url)
    owner = repo.split("/", 1)[0]
    payload = json.dumps({"title": title, "body": body, "assignees": [owner]}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "campus-pyq-watcher",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        res_data = json.loads(resp.read().decode("utf-8"))
        return str(res_data.get("html_url", ""))


def send_change_email(
    status: dict,
    added: list[dict],
    modified: list[dict],
    removed: list[str],
    site_url: str,
    repo_url: str,
) -> None:
    """Send an automated Gmail SMTP alert listing detected FTP changes."""
    smtp_user = os.environ["SMTP_USER"]
    smtp_pass = os.environ["SMTP_PASS"]
    notify_email = os.getenv("NOTIFY_EMAIL", smtp_user)

    subject, body = format_change_summary(status, added, modified, removed, site_url, repo_url)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = notify_email
    msg.set_content(body)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)

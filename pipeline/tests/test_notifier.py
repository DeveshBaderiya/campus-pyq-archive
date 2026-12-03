import json
from pathlib import Path
from unittest.mock import patch

from pyq_pipeline.cli import main
from pyq_pipeline.notifier import format_change_summary


def test_format_change_summary():
    subject, body = format_change_summary(
        status={"host": "103.220.82.76", "checked_at": "2026-11-30T00:00:00Z", "diff_hash": "abc123"},
        added=[{"ftp_path": "/B. E/CSE/OS.pdf", "size": 12345}],
        modified=[],
        removed=[],
        site_url="https://deveshbaderiya.github.io/projects/1249/",
        repo_url="https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive",
    )
    assert "1 new / 0 updated" in subject
    assert "/B. E/CSE/OS.pdf" in body
    assert "abc123" in body


def test_cmd_notify_uses_github_issue_without_smtp_password(tmp_path: Path, monkeypatch):
    diff_path = tmp_path / "ftp-diff.json"
    diff_path.write_text(
        json.dumps(
            {
                "status": {
                    "host": "103.220.82.76",
                    "checked_at": "2026-11-30T00:00:00Z",
                    "changed": True,
                    "diff_hash": "deadbeef01",
                },
                "added": [{"ftp_path": "/B. E/CSE/AI.pdf", "size": 999}],
                "modified": [],
                "removed": [],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.delenv("SMTP_PASS", raising=False)
    monkeypatch.setenv("GH_TOKEN", "dummy-token")
    monkeypatch.setenv("GITHUB_REPOSITORY", "DeveshBaderiya/rbu-rcoem-pyq-archive")

    captured = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"html_url": "https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive/issues/1"}).encode()

    def fake_urlopen(req, timeout=20):
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return FakeResp()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        rc = main(["notify", "--diff-file", str(diff_path)])

    assert rc == 0
    assert captured["url"] == "https://api.github.com/repos/DeveshBaderiya/rbu-rcoem-pyq-archive/issues"
    assert captured["body"]["assignees"] == ["DeveshBaderiya"]
    assert "1 new / 0 updated" in captured["body"]["title"]

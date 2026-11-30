import json
import subprocess
import time

from pyq_pipeline import release_sync


def test_release_existence_check_is_cached(monkeypatch, tmp_path):
    calls = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release_sync.subprocess, "run", fake_run)
    release_sync.ensure_release_exists.cache_clear()
    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(b"pdf")

    release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2015", "one.pdf", pdf_path)
    release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2015", "two.pdf", pdf_path)

    assert sum(args[1:3] == ["release", "view"] for args in calls) == 1
    assert sum(args[1:3] == ["release", "upload"] for args in calls) == 2
    release_sync.ensure_release_exists.cache_clear()


def test_missing_release_is_created(monkeypatch):
    calls = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        if args[1:3] == ["release", "view"]:
            return subprocess.CompletedProcess(args, 1, "", "release not found")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release_sync.subprocess, "run", fake_run)
    release_sync.ensure_release_exists.cache_clear()

    release_sync.ensure_release_exists("owner/repo", "pyqs-be-2015")

    assert any(args[1:3] == ["release", "create"] for args in calls)
    release_sync.ensure_release_exists.cache_clear()


def test_upload_retries_after_rate_limit(monkeypatch, tmp_path):
    calls = []
    sleeps = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        if args[1:3] == ["release", "upload"] and sum(
            call[1:3] == ["release", "upload"] for call in calls
        ) == 1:
            return subprocess.CompletedProcess(args, 1, "", "API rate limit exceeded")
        if args[:3] == ["gh", "api", "rate_limit"]:
            reset = time.time() - 10
            return subprocess.CompletedProcess(
                args,
                0,
                json.dumps({"resources": {"core": {"reset": reset}}}),
                "",
            )
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release_sync.subprocess, "run", fake_run)
    monkeypatch.setattr(release_sync.time, "sleep", sleeps.append)
    release_sync.ensure_release_exists.cache_clear()
    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(b"pdf")

    url = release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2015", "paper.pdf", pdf_path)

    assert url == "https://github.com/owner/repo/releases/download/pyqs-be-2015/paper.pdf"
    assert sum(args[1:3] == ["release", "upload"] for args in calls) == 2
    assert sleeps == [5.0]
    release_sync.ensure_release_exists.cache_clear()

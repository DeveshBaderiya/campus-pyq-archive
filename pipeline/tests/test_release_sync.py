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
    release_sync.clear_release_caches()
    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(b"pdf")

    release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2015", "one.pdf", pdf_path)
    release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2015", "two.pdf", pdf_path)

    assert sum(args[1:3] == ["release", "view"] for args in calls) == 1
    assert sum(args[1:3] == ["release", "upload"] for args in calls) == 2
    release_sync.clear_release_caches()


def test_missing_release_is_created(monkeypatch):
    calls = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        if args[1:3] == ["release", "view"]:
            return subprocess.CompletedProcess(args, 1, "", "release not found")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release_sync.subprocess, "run", fake_run)
    release_sync.clear_release_caches()

    release_sync.ensure_release_exists("owner/repo", "pyqs-be-2015")

    assert any(args[1:3] == ["release", "create"] for args in calls)
    release_sync.clear_release_caches()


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
    release_sync.clear_release_caches()
    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(b"pdf")

    url = release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2015", "paper.pdf", pdf_path)

    assert url == "https://github.com/owner/repo/releases/download/pyqs-be-2015/paper.pdf"
    assert sum(args[1:3] == ["release", "upload"] for args in calls) == 2
    assert sleeps == [5.0]
    release_sync.clear_release_caches()


def test_upload_rolls_over_to_overflow_tag_at_1000_asset_limit(monkeypatch, tmp_path):
    calls = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        if args[1:3] == ["release", "upload"] and args[3] == "pyqs-be-2025":
            return subprocess.CompletedProcess(
                args,
                1,
                "",
                "HTTP 422: Validation Failed ... file_count limited to 1000 assets per release",
            )
        if args[1:3] == ["release", "view"] and args[3] == "pyqs-be-2025-p2":
            return subprocess.CompletedProcess(args, 1, "", "not found")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release_sync.subprocess, "run", fake_run)
    release_sync.clear_release_caches()
    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(b"pdf")

    url1 = release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2025", "first.pdf", pdf_path)
    url2 = release_sync.upload_pdf_to_release("owner/repo", "pyqs-be-2025", "second.pdf", pdf_path)

    assert url1 == "https://github.com/owner/repo/releases/download/pyqs-be-2025-p2/first.pdf"
    assert url2 == "https://github.com/owner/repo/releases/download/pyqs-be-2025-p2/second.pdf"
    # Second upload skips full pyqs-be-2025 immediately
    assert sum(args[1:3] == ["release", "upload"] and args[3] == "pyqs-be-2025" for args in calls) == 1
    release_sync.clear_release_caches()


def test_upload_with_unique_counter_bumps_on_already_exists(monkeypatch, tmp_path):
    calls = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        if args[1:3] == ["release", "upload"] and any(a.endswith("_1.pdf") for a in args):
            return subprocess.CompletedProcess(
                args,
                1,
                "",
                "HTTP 422: already_exists on asset",
            )
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(release_sync.subprocess, "run", fake_run)
    release_sync.clear_release_caches()
    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(b"pdf")

    url, tag, final_name = release_sync.upload_pdf_with_unique_counter(
        repo="owner/repo",
        tag="pyqs-be-2025",
        base_key="be_cse_dbms_cst301_sem5_regular_2025-summer",
        start_counter=1,
        pdf_path=pdf_path,
        allow_clobber=False,
    )

    assert tag == "pyqs-be-2025"
    assert final_name == "be_cse_dbms_cst301_sem5_regular_2025-summer_2.pdf"
    assert url.endswith(f"/pyqs-be-2025/{final_name}")
    upload_cmds = [c for c in calls if c[1:3] == ["release", "upload"]]
    assert len(upload_cmds) == 2
    assert all("--clobber" not in c for c in upload_cmds)
    release_sync.clear_release_caches()

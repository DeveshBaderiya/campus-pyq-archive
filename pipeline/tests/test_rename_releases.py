import json
import time
import urllib.error
from pathlib import Path

from pyq_pipeline.config import PipelineConfig
from pyq_pipeline.ftp_crawler import load_manifest, save_manifest
from pyq_pipeline.rename_releases import (
    GitHubReleaseClient,
    execute_release_renames,
    plan_release_renames,
)


class _FakeHTTPResponse:
    def __init__(self, payload: dict | list, headers: dict[str, str] | None = None):
        self._raw = json.dumps(payload).encode("utf-8")
        self.headers = headers or {"X-RateLimit-Remaining": "4900", "X-RateLimit-Reset": "0"}

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_github_client_sleeps_when_rate_limit_low():
    sleeps: list[float] = []
    calls = 0

    def fake_urlopen(_req, timeout=30):
        nonlocal calls
        calls += 1
        if calls == 1:
            return _FakeHTTPResponse(
                {"id": 100},
                headers={"X-RateLimit-Remaining": "5", "X-RateLimit-Reset": str(time.time() + 15)},
            )
        return _FakeHTTPResponse([], headers={"X-RateLimit-Remaining": "4999", "X-RateLimit-Reset": "0"})

    client = GitHubReleaseClient(
        "owner/repo",
        "tok",
        min_remaining_buffer=10,
        sleep_fn=sleeps.append,
        urlopen_fn=fake_urlopen,
    )
    assets = client.list_release_assets_by_tag("pyqs-be-2025")
    assert assets == {}
    assert len(sleeps) == 1 and sleeps[0] >= 5.0


def test_github_client_retries_transient_504():
    sleeps: list[float] = []
    calls = 0

    def fake_urlopen(req, timeout=30):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise urllib.error.HTTPError(req.full_url, 504, "Gateway Timeout", {}, None)
        return _FakeHTTPResponse({"id": 88}, headers={"X-RateLimit-Remaining": "4900"})

    client = GitHubReleaseClient(
        "owner/repo",
        "tok",
        sleep_fn=sleeps.append,
        urlopen_fn=fake_urlopen,
    )
    data, _ = client._request("GET", "https://api.github.com/repos/owner/repo/releases/tags/x")
    assert data == {"id": 88}
    assert calls == 2 and sleeps == [2.0]


def test_github_client_retries_transient_oserror_with_backoff():
    sleeps: list[float] = []
    calls = 0

    def fake_urlopen(_req, timeout=30):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("temporary DNS failure")
        return _FakeHTTPResponse({"id": 99}, headers={"X-RateLimit-Remaining": "4900"})

    client = GitHubReleaseClient(
        "owner/repo",
        "tok",
        sleep_fn=sleeps.append,
        urlopen_fn=fake_urlopen,
    )
    data, _ = client._request("GET", "https://api.github.com/repos/owner/repo/releases/tags/y")
    assert data == {"id": 99}
    assert calls == 2 and sleeps == [2.0]


def test_execute_release_renames_updates_split_manifest_and_urls(tmp_path: Path):
    config = PipelineConfig(repo_root=tmp_path)
    save_manifest(
        config.manifest_dir,
        {
            "version": 1,
            "records": {
                "/B. E/FIRST YEAR/REGULAR/SUMMER-2025/6001.pdf": {
                    "ftp_path": "/B. E/FIRST YEAR/REGULAR/SUMMER-2025/6001.pdf",
                    "release_url": "https://github.com/deveshbaderiya/rbu-rcoem-pyq-archive/releases/download/pyqs-be-2025-p2/abcd1234_6001.pdf",
                    "metadata": {
                        "paper_id": "abcd1234ef56",
                        "ftp_path": "/B. E/FIRST YEAR/REGULAR/SUMMER-2025/6001.pdf",
                        "program": "B. E",
                        "program_slug": "be",
                        "branch": "FIRST YEAR",
                        "course_id": "be__6001",
                        "course_code": "PHT101",
                        "course_name": "6001",
                        "semester": 1,
                        "exam_type": "Regular",
                        "session": "Summer",
                        "year": 2025,
                        "release_tag": "pyqs-be-2025",
                        "release_asset_name": "abcd1234_6001.pdf",
                    },
                    "page_texts": [
                        "Second Semester B. E. Examination\nENGINEERING PHYSICS\nTime : 3 Hours"
                    ],
                }
            },
        },
    )

    patched: list[tuple[str, str, dict]] = []

    def fake_urlopen(req, timeout=30):
        url = req.full_url
        method = req.get_method()
        if method == "GET" and "/releases?" in url:
            return _FakeHTTPResponse([{"id": 77, "tag_name": "pyqs-be-2025-p2"}])
        if method == "GET" and url.endswith("/releases/tags/pyqs-be-2025-p2"):
            return _FakeHTTPResponse({"id": 77})
        if method == "GET" and "/releases/77/assets" in url:
            return _FakeHTTPResponse([{"id": 999, "name": "abcd1234_6001.pdf"}])
        if method == "PATCH" and url.endswith("/releases/assets/999"):
            body = json.loads(req.data.decode("utf-8"))
            patched.append((method, url, body))
            new_name = body["name"]
            return _FakeHTTPResponse(
                {
                    "id": 999,
                    "name": new_name,
                    "browser_download_url": f"https://github.com/deveshbaderiya/rbu-rcoem-pyq-archive/releases/download/pyqs-be-2025-p2/{new_name}",
                }
            )
        raise AssertionError(f"Unexpected HTTP call: {method} {url}")

    client = GitHubReleaseClient("deveshbaderiya/rbu-rcoem-pyq-archive", "tok", urlopen_fn=fake_urlopen)
    res = execute_release_renames(config, apply=True, client=client)

    expected_name = "be_fy_engineering-physics_pht101_sem2_regular_2025-summer_1.pdf"
    assert res["renamed_applied"] == 1
    assert res["numeric_titles_resolved"] == 1
    assert res["first_year_semesters_fixed"] == 1
    assert len(patched) == 1 and patched[0][2]["name"] == expected_name

    reloaded = load_manifest(config.manifest_dir, config.manifest_path)
    rec = reloaded["records"]["/B. E/FIRST YEAR/REGULAR/SUMMER-2025/6001.pdf"]
    assert rec["metadata"]["branch"] == "First Year"
    assert rec["metadata"]["raw_branch"] == "FIRST YEAR"
    assert rec["metadata"]["semester"] == 2
    assert rec["metadata"]["course_name"] == "Engineering Physics"
    assert rec["metadata"]["release_tag"] == "pyqs-be-2025-p2"
    assert rec["metadata"]["release_asset_name"] == expected_name
    assert rec["release_url"].endswith(f"/pyqs-be-2025-p2/{expected_name}")


def test_plan_release_renames_detects_missing_live_asset():
    manifest = {
        "records": {
            "/B. E/CSE/REGULAR/SUMMER-2025/ALGORITHMS.pdf": {
                "release_url": "https://github.com/owner/repo/releases/download/pyqs-be-2025/deadbeef_algorithms.pdf",
                "metadata": {
                    "paper_id": "deadbeef1234",
                    "ftp_path": "/B. E/CSE/REGULAR/SUMMER-2025/ALGORITHMS.pdf",
                    "program": "B. E",
                    "program_slug": "be",
                    "branch": "CSE",
                    "course_id": "be__algorithms",
                    "course_code": "CST301",
                    "course_name": "Algorithms",
                    "semester": 5,
                    "exam_type": "Regular",
                    "session": "Summer",
                    "year": 2025,
                    "release_tag": "pyqs-be-2025",
                    "release_asset_name": "deadbeef_algorithms.pdf",
                },
            }
        }
    }
    _, ops, errors, _ = plan_release_renames(
        manifest,
        {},
        repo="owner/repo",
        live_assets_by_tag={"pyqs-be-2025": {}},
    )
    assert not ops
    assert len(errors) == 1 and "Live asset missing" in errors[0]

import argparse
import json

from unittest.mock import patch

from pyq_pipeline.cli import _parse_roots, cmd_merge_shards, cmd_sync_shard
from pyq_pipeline.config import PipelineConfig
from pyq_pipeline.ftp_crawler import RemoteEntry, load_manifest, normalize_ftp_path, save_manifest
from pyq_pipeline.ocr_worker import OcrResult


def test_parse_roots_accepts_unquoted_path_with_spaces():
    args = argparse.Namespace(roots_raw="/B. E/AI AND APPLICATION", roots=None)

    assert _parse_roots(args) == ("/B. E/AI AND APPLICATION",)


def test_parse_roots_accepts_quoted_multiple_roots():
    args = argparse.Namespace(
        roots_raw='"/B. E/AI AND APPLICATION" "/B. E/OTHER"',
        roots=None,
    )

    assert _parse_roots(args) == ("/B. E/AI AND APPLICATION", "/B. E/OTHER")


def test_merge_shards_skips_failed_records(tmp_path, capsys):
    config = PipelineConfig(repo_root=tmp_path)
    shard_dir = tmp_path / "shards"
    shard_dir.mkdir()
    (shard_dir / "shard.json").write_text(
        json.dumps(
            {
                "records": {
                    "/good.pdf": {"ftp_path": "/good.pdf", "size": 10},
                    "/failed.pdf": {"ftp_path": "/failed.pdf", "error": "temporary FTP failure"},
                },
                "texts_by_program": {"be": {"good-id": ["recognized text"]}},
            }
        ),
        encoding="utf-8",
    )
    args = argparse.Namespace(shards_dir=str(shard_dir))

    assert cmd_merge_shards(args, config) == 0

    manifest = load_manifest(config.manifest_dir, config.manifest_path)
    assert set(manifest["records"]) == {"/good.pdf"}
    assert "skipped failed records: 1" in capsys.readouterr().out
    assert (config.state_dir / "texts" / "be.jsonl.gz").exists()


def test_sync_shard_incremental_crawl_after_rename_preserves_and_increments_counters(tmp_path):
    config = PipelineConfig(repo_root=tmp_path)
    old_ftp = "/B. E/CSE/REGULAR/SUMMER-2025/FIFTH SEMESTER/DBMS.pdf"
    mod_ftp = "/B. E/CSE/REGULAR/SUMMER-2025/FIFTH SEMESTER/OS.pdf"
    new_ftp = "/B. E/AIML/REGULAR/SUMMER-2025/FIFTH SEMESTER/DBMS.pdf"

    save_manifest(
        config.manifest_dir,
        {
            "version": 1,
            "records": {
                old_ftp: {
                    "ftp_path": old_ftp,
                    "size": 100,
                    "mtime_str": "01-01-25 10:00AM",
                    "release_url": "https://github.com/deveshbaderiya/rbu-rcoem-pyq-archive/releases/download/pyqs-be-2025/be_cse_dbms_cst301_sem5_regular_2025-summer_1.pdf",
                    "metadata": {
                        "paper_id": "aaa111111111",
                        "ftp_path": old_ftp,
                        "program": "B. E",
                        "program_slug": "be",
                        "branch": "CSE",
                        "raw_branch": "CSE",
                        "course_id": "be__dbms",
                        "course_code": "CST301",
                        "course_name": "DBMS",
                        "semester": 5,
                        "exam_type": "Regular",
                        "session": "Summer",
                        "year": 2025,
                        "release_tag": "pyqs-be-2025",
                        "release_asset_name": "be_cse_dbms_cst301_sem5_regular_2025-summer_1.pdf",
                    },
                },
                mod_ftp: {
                    "ftp_path": mod_ftp,
                    "size": 100,
                    "mtime_str": "01-01-25 10:00AM",
                    "release_url": "https://github.com/deveshbaderiya/rbu-rcoem-pyq-archive/releases/download/pyqs-be-2025-p2/be_cse_os_cst302_sem5_regular_2025-summer_1.pdf",
                    "metadata": {
                        "paper_id": "bbb222222222",
                        "ftp_path": mod_ftp,
                        "program": "B. E",
                        "program_slug": "be",
                        "branch": "CSE",
                        "raw_branch": "CSE",
                        "course_id": "be__os",
                        "course_code": "CST302",
                        "course_name": "OS",
                        "semester": 5,
                        "exam_type": "Regular",
                        "session": "Summer",
                        "year": 2025,
                        "release_tag": "pyqs-be-2025-p2",
                        "release_asset_name": "be_cse_os_cst302_sem5_regular_2025-summer_1.pdf",
                    },
                },
            },
        },
    )

    remote = [
        RemoteEntry(old_ftp, 100, "01-01-25 10:00AM", "DBMS.pdf"),
        RemoteEntry(mod_ftp, 222, "02-01-25 10:00AM", "OS.pdf"),
        RemoteEntry(new_ftp, 333, "03-01-25 10:00AM", "DBMS.pdf"),
    ]
    upload_calls = []

    class FakeFTP:
        def __init__(self, **_kwargs):
            pass

        def download_file(self, _ftp_path, local_path):
            local_path.parent.mkdir(parents=True, exist_ok=True)
            local_path.write_bytes(b"pdf")

        def close(self):
            pass

    mod_paper_id = normalize_ftp_path(mod_ftp).paper_id

    def fake_process_pdf(raw_pdf, ocr_pdf, **_kwargs):
        ocr_pdf.parent.mkdir(parents=True, exist_ok=True)
        ocr_pdf.write_bytes(b"ocr-pdf")
        code = "CST302" if mod_paper_id in raw_pdf.name else "CST301"
        return OcrResult(
            input_path=raw_pdf,
            output_pdf_path=ocr_pdf,
            pages=2,
            page_texts=[f"Fifth Semester B.E. Examination\nCourse Code: {code}\n1. (a) Explain question. [5 Marks]"],
            full_text="",
            chars_per_page=80.0,
            ocr_engine="existing-text",
            sha256="deadbeef",
            low_confidence=False,
        )

    def fake_upload_single(**kwargs):
        upload_calls.append(("clobber", kwargs["tag"], kwargs["asset_name"], kwargs["allow_clobber"]))
        return f"https://github.com/{kwargs['repo']}/releases/download/{kwargs['tag']}/{kwargs['asset_name']}"

    def fake_upload_unique(**kwargs):
        name = f"{kwargs['base_key']}_{kwargs['start_counter']}.pdf"
        upload_calls.append(("unique", kwargs["tag"], name, kwargs["allow_clobber"]))
        return (
            f"https://github.com/{kwargs['repo']}/releases/download/{kwargs['tag']}/{name}",
            kwargs["tag"],
            name,
        )

    shard_out = tmp_path / "shard.json"
    args = argparse.Namespace(
        shard_index=0,
        shard_count=1,
        limit=0,
        ocr_jobs=1,
        upload_releases=True,
        local_pdf_out="",
        shard_out=str(shard_out),
        roots=None,
        roots_raw=None,
    )

    with (
        patch("pyq_pipeline.cli.crawl_with_fallback", return_value=("103.220.82.76", remote)),
        patch("pyq_pipeline.cli.ResilientFTPClient", FakeFTP),
        patch("pyq_pipeline.cli.process_pdf", side_effect=fake_process_pdf),
        patch("pyq_pipeline.cli.upload_pdf_to_release", side_effect=fake_upload_single),
        patch("pyq_pipeline.cli.upload_pdf_with_unique_counter", side_effect=fake_upload_unique),
    ):
        assert cmd_sync_shard(args, config) == 0

    payload = json.loads(shard_out.read_text(encoding="utf-8"))
    assert old_ftp not in payload["records"]
    assert payload["records"][mod_ftp]["metadata"]["release_tag"] == "pyqs-be-2025-p2"
    assert payload["records"][mod_ftp]["metadata"]["release_asset_name"] == "be_cse_os_cst302_sem5_regular_2025-summer_1.pdf"
    assert payload["records"][new_ftp]["metadata"]["release_asset_name"] == "be_cse_dbms_cst301_sem5_regular_2025-summer_2.pdf"
    assert upload_calls == [
        ("clobber", "pyqs-be-2025-p2", "be_cse_os_cst302_sem5_regular_2025-summer_1.pdf", True),
        ("unique", "pyqs-be-2025", "be_cse_dbms_cst301_sem5_regular_2025-summer_2.pdf", False),
    ]

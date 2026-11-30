import json

import pytest

from pyq_pipeline import ftp_crawler
from pyq_pipeline.config import PipelineConfig
from pyq_pipeline.ftp_crawler import load_manifest, save_manifest


def _record(path, program="be", year=2024, marker=""):
    return {
        "ftp_path": path,
        "metadata": {"program_slug": program, "year": year},
        "marker": marker,
    }


def test_load_manifest_falls_back_to_legacy_file(tmp_path):
    config = PipelineConfig(repo_root=tmp_path)
    config.state_dir.mkdir()
    legacy = {"version": 1, "generated_at": "old", "records": {"/old.pdf": {"size": 1}}}
    config.manifest_path.write_text(json.dumps(legacy), encoding="utf-8")

    loaded = load_manifest(config.manifest_dir, config.manifest_path)

    assert loaded == legacy


def test_save_manifest_partitions_by_program_and_year_and_preserves_legacy(tmp_path):
    config = PipelineConfig(repo_root=tmp_path)
    config.state_dir.mkdir()
    legacy_bytes = b'{"version":1,"records":{"/preserved.pdf":{"size":1}}}'
    config.manifest_path.write_bytes(legacy_bytes)
    manifest = {
        "version": 1,
        "generated_at": "old",
        "records": {
            "/be-2024.pdf": _record("/be-2024.pdf"),
            "/mba-2024.pdf": _record("/mba-2024.pdf", program="mba"),
            "/be-unknown.pdf": _record("/be-unknown.pdf", year=None),
        },
    }

    save_manifest(config.manifest_dir, manifest)
    loaded = load_manifest(config.manifest_dir, config.manifest_path)

    assert {path.name for path in config.manifest_dir.glob("*.json")} == {
        "be-2024.json",
        "be-unknown.json",
        "mba-2024.json",
    }
    assert loaded["records"] == manifest["records"]
    assert config.manifest_path.read_bytes() == legacy_bytes
    assert all(b": " not in path.read_bytes() for path in config.manifest_dir.glob("*.json"))


def test_save_manifest_caps_large_program_year_buckets(tmp_path, monkeypatch):
    config = PipelineConfig(repo_root=tmp_path)
    monkeypatch.setattr(ftp_crawler, "_MANIFEST_CHUNK_MAX_BYTES", 500)
    records = {
        f"/paper-{index}.pdf": _record(f"/paper-{index}.pdf", marker="x" * 100)
        for index in range(8)
    }

    save_manifest(config.manifest_dir, {"version": 1, "records": records})

    chunks = sorted(config.manifest_dir.glob("*.json"))
    assert len(chunks) > 1
    assert all("-part-" in path.name for path in chunks)
    assert all(path.stat().st_size <= 500 for path in chunks)
    assert load_manifest(config.manifest_dir)["records"] == records


def test_load_manifest_rejects_duplicate_paths_across_chunks(tmp_path):
    manifest_dir = tmp_path / "manifest"
    manifest_dir.mkdir()
    record = {"/same.pdf": {"size": 1}}
    for name in ("be-2024.json", "be-2025.json"):
        (manifest_dir / name).write_text(
            json.dumps({"version": 1, "records": record}),
            encoding="utf-8",
        )

    with pytest.raises(ValueError, match="Duplicate FTP path"):
        load_manifest(manifest_dir)

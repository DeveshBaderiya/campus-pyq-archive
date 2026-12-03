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


def test_save_manifest_retries_temporary_replace_and_old_chunk_unlink(tmp_path, monkeypatch):
    config = PipelineConfig(repo_root=tmp_path)
    config.manifest_dir.mkdir(parents=True)
    stale_chunk = config.manifest_dir / "stale.json"
    stale_chunk.write_text("stale", encoding="utf-8")
    target_chunk = config.manifest_dir / "be-2024.json"
    original_replace = type(target_chunk).replace
    original_unlink = type(target_chunk).unlink
    attempts = {"replace": 0, "unlink": 0}
    delays = []

    def flaky_replace(source, target):
        if target == target_chunk and attempts["replace"] < 2:
            attempts["replace"] += 1
            raise PermissionError("temporarily locked")
        return original_replace(source, target)

    def flaky_unlink(path, *args, **kwargs):
        if path == stale_chunk and attempts["unlink"] < 2:
            attempts["unlink"] += 1
            raise PermissionError("temporarily locked")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(type(target_chunk), "replace", flaky_replace)
    monkeypatch.setattr(type(target_chunk), "unlink", flaky_unlink)
    monkeypatch.setattr(ftp_crawler.time, "sleep", delays.append)

    manifest = {"records": {"/be-2024.pdf": _record("/be-2024.pdf")}}
    save_manifest(config.manifest_dir, manifest)

    assert load_manifest(config.manifest_dir)["records"] == manifest["records"]
    assert not stale_chunk.exists()
    assert attempts == {"replace": 2, "unlink": 2}
    assert delays == [0.05, 0.1, 0.05, 0.1]


def test_save_manifest_stops_after_eight_replace_attempts(tmp_path, monkeypatch):
    config = PipelineConfig(repo_root=tmp_path)
    target_chunk = config.manifest_dir / "be-2024.json"
    attempts = 0
    delays = []

    def always_locked(source, target):
        nonlocal attempts
        attempts += 1
        raise PermissionError("still locked")

    monkeypatch.setattr(type(target_chunk), "replace", always_locked)
    monkeypatch.setattr(ftp_crawler.time, "sleep", delays.append)

    with pytest.raises(PermissionError, match="still locked"):
        save_manifest(
            config.manifest_dir,
            {"records": {"/be-2024.pdf": _record("/be-2024.pdf")}},
        )

    assert attempts == 8
    assert delays == [0.05 * attempt for attempt in range(1, 8)]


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

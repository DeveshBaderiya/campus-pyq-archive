import argparse
import json

from pyq_pipeline.cli import _parse_roots, cmd_merge_shards
from pyq_pipeline.config import PipelineConfig
from pyq_pipeline.ftp_crawler import load_manifest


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

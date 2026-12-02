"""CLI entrypoint for FTP probing, change detection, sharded OCR, syllabus parsing, and site catalog build."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shlex
import tempfile
from pathlib import Path

from .build_catalog import build_web_bundle
from .config import PipelineConfig
from .ftp_crawler import (
    ResilientFTPClient,
    compute_diff,
    crawl_with_fallback,
    diff_to_status_json,
    load_manifest,
    normalize_ftp_path,
    save_manifest,
)
from .metadata import extract_paper_metadata, load_page_texts_map
from .naming import build_asset_base_key
from .notifier import (
    read_github_gist_json,
    send_change_email,
    send_github_issue_alert,
    update_github_gist,
)
from .ocr_worker import process_pdf
from .question_ai import split_questions
from .release_sync import (
    parse_release_url,
    upload_pdf_to_release,
    upload_pdf_with_unique_counter,
)
from .rename_releases import _load_syllabus_titles, execute_release_renames
from .syllabus_parser import ingest_syllabi_directory


def _text_archive_path(config: PipelineConfig, program_slug: str) -> Path:
    return config.state_dir / "texts" / f"{program_slug}.jsonl.gz"


def load_text_cache(config: PipelineConfig) -> dict[str, list[str]]:
    """Load all cached per-paper page texts keyed by paper_id."""
    return load_page_texts_map(config.state_dir / "texts")


def save_text_cache_by_program(config: PipelineConfig, texts_by_program: dict[str, dict[str, list[str]]]) -> None:
    texts_dir = config.state_dir / "texts"
    texts_dir.mkdir(parents=True, exist_ok=True)
    for program_slug, paper_map in texts_by_program.items():
        target = _text_archive_path(config, program_slug)
        existing: dict[str, list[str]] = {}
        if target.exists():
            with gzip.open(target, "rt", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        obj = json.loads(line)
                        existing[obj["paper_id"]] = obj.get("page_texts", [])
        existing.update(paper_map)
        with gzip.open(target, "wt", encoding="utf-8") as fh:
            for paper_id in sorted(existing.keys()):
                fh.write(json.dumps({"paper_id": paper_id, "page_texts": existing[paper_id]}) + "\n")


def cmd_probe(args: argparse.Namespace, config: PipelineConfig) -> int:
    host = args.host or config.ftp_host
    client = ResilientFTPClient(host=host, port=config.ftp_port, user=config.ftp_user, password=config.ftp_password, timeout=config.ftp_timeout)
    try:
        welcome = client.connect()
        entries = client.list_dir("/")
        print(f"Connected to {host}: {welcome}")
        print(f"Root entries ({len(entries)}):")
        for entry in entries:
            print(f"  {'DIR ' if entry.is_dir else 'FILE'} {entry.mtime_str}  {entry.name}")
        return 0
    finally:
        client.close()


def cmd_check_ftp(args: argparse.Namespace, config: PipelineConfig) -> int:
    manifest = load_manifest(config.manifest_dir, config.manifest_path)
    records = manifest.get("records", {})
    roots = tuple(args.roots) if args.roots else ("/",)

    try:
        used_host, remote_entries = crawl_with_fallback(config, roots=roots)
        report = compute_diff(remote_entries, records, host=used_host)
        status = diff_to_status_json(report)
        full_diff = {
            "status": status,
            "added": report.added,
            "modified": report.modified,
            "removed": report.removed,
        }
    except Exception as exc:
        status = {
            "checked_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
            "accessible": False,
            "host": config.ftp_host,
            "error": str(exc),
            "remote_count": 0,
            "changed": False,
            "added_count": 0,
            "modified_count": 0,
            "removed_count": 0,
            "diff_hash": "",
            "new_files_sample": [],
        }
        full_diff = {"status": status, "added": [], "modified": [], "removed": []}

    out_path = Path(args.status_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(full_diff, indent=2), encoding="utf-8")

    if args.gist_id and os.getenv("GIST_TOKEN"):
        update_github_gist(args.gist_id, os.environ["GIST_TOKEN"], {"ftp-status.json": status})

    print(json.dumps(status, indent=2))
    return 0


def cmd_notify(args: argparse.Namespace, config: PipelineConfig) -> int:
    diff_data = json.loads(Path(args.diff_file).read_text(encoding="utf-8"))
    status = diff_data["status"]
    if not status.get("changed"):
        print("No FTP changes detected; skipping email.")
        return 0
    gist_id = args.gist_id or os.getenv("FTP_STATUS_GIST_ID", "")
    last_hash = os.getenv("LAST_NOTIFIED_HASH", "")
    if not last_hash and gist_id:
        last_hash = read_github_gist_json(gist_id, "notified-state.json").get("last_notified_hash", "")
    if status.get("diff_hash") and status["diff_hash"] == last_hash:
        print(f"Diff hash {last_hash} already notified; skipping duplicate email.")
        return 0
    if os.getenv("SMTP_USER") and os.getenv("SMTP_PASS"):
        send_change_email(
            status=status,
            added=diff_data.get("added", []),
            modified=diff_data.get("modified", []),
            removed=diff_data.get("removed", []),
            site_url=args.site_url,
            repo_url=f"https://github.com/{config.github_repo}",
        )
        print(f"Sent SMTP alert email for diff_hash={status.get('diff_hash')}")
    else:
        gh_token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or ""
        if not gh_token:
            print("Neither SMTP_PASS nor GH_TOKEN set; skipping notification.")
            return 0
        issue_url = send_github_issue_alert(
            repo=config.github_repo,
            token=gh_token,
            status=status,
            added=diff_data.get("added", []),
            modified=diff_data.get("modified", []),
            removed=diff_data.get("removed", []),
            site_url=args.site_url,
        )
        print(f"Created zero-password GitHub Issue alert: {issue_url}")

    if gist_id and os.getenv("GIST_TOKEN") and status.get("diff_hash"):
        update_github_gist(
            gist_id,
            os.environ["GIST_TOKEN"],
            {"notified-state.json": {"last_notified_hash": status["diff_hash"]}},
        )
    return 0


def _parse_roots(args: argparse.Namespace) -> tuple[str, ...]:
    roots_raw = getattr(args, "roots_raw", None)
    if roots_raw:
        roots_raw = roots_raw.strip()
        if roots_raw.startswith("/"):
            return (roots_raw,)
        parsed = shlex.split(roots_raw)
        return tuple(parsed) if parsed else ("/",)
    return tuple(args.roots) if args.roots else ("/",)


def cmd_sync_shard(args: argparse.Namespace, config: PipelineConfig) -> int:
    manifest = load_manifest(config.manifest_dir, config.manifest_path)
    records = manifest.get("records", {})
    roots = _parse_roots(args)
    partition = (args.shard_index, args.shard_count) if args.limit == 0 and args.shard_count > 1 else None

    used_host, remote_entries = crawl_with_fallback(config, roots=roots, partition=partition)
    pending = []
    for entry in remote_entries:
        prev = records.get(entry.ftp_path)
        if (
            prev is None
            or prev.get("error")
            or int(prev.get("size", -1)) != entry.size
            or prev.get("mtime_str") != entry.mtime_str
        ):
            pending.append(entry)

    if args.limit > 0:
        pending = pending[: args.limit]

    if partition is None:
        shard_items = [e for idx, e in enumerate(pending) if idx % args.shard_count == args.shard_index]
    else:
        shard_items = pending
    print(f"Host={used_host} Total pending={len(pending)} Shard {args.shard_index}/{args.shard_count} items={len(shard_items)}")

    client = ResilientFTPClient(host=used_host, port=config.ftp_port, user=config.ftp_user, password=config.ftp_password, timeout=config.ftp_timeout)
    shard_records: dict[str, dict] = {}
    texts_by_program: dict[str, dict[str, list[str]]] = {}
    known_records: dict[str, dict] = dict(records)
    syllabus_titles = _load_syllabus_titles(config)

    try:
        with tempfile.TemporaryDirectory() as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            for item in shard_items:
                path_info = normalize_ftp_path(item.ftp_path)
                raw_pdf = tmp_dir / "raw" / f"{path_info.paper_id}.pdf"
                ocr_pdf = tmp_dir / "ocr" / path_info.release_asset_name
                prev = records.get(item.ftp_path)

                try:
                    client.download_file(item.ftp_path, raw_pdf)
                    ocr_res = process_pdf(
                        raw_pdf,
                        ocr_pdf,
                        min_chars_for_digital_pdf=config.min_chars_for_digital_pdf,
                        jobs=args.ocr_jobs,
                    )
                    meta = extract_paper_metadata(
                        path_info,
                        ocr_res.page_texts,
                        existing_records=known_records,
                        syllabus_titles=syllabus_titles,
                    )
                    meta_dict = meta.to_dict()
                    base_key = build_asset_base_key(meta_dict)

                    # Reuse existing asset slot only when replacing the exact same FTP file's unchanged slot
                    reused_slot = False
                    if prev and not prev.get("error"):
                        prev_tag, prev_asset = parse_release_url(prev.get("release_url"))
                        prev_meta = prev.get("metadata") or {}
                        prev_tag = prev_tag or prev_meta.get("release_tag")
                        prev_asset = prev_asset or prev_meta.get("release_asset_name") or ""
                        if prev_asset.startswith(f"{base_key}_") and prev_asset.lower().endswith(".pdf"):
                            meta.release_asset_name = prev_asset
                            if prev_tag:
                                meta.release_tag = prev_tag
                            reused_slot = True

                    questions = split_questions(
                        page_texts=ocr_res.page_texts,
                        paper_id=meta.paper_id,
                        course_id=meta.course_id,
                        year=meta.year,
                        session=meta.session,
                        exam_type=meta.exam_type,
                    )
                    release_url = ""
                    if args.upload_releases:
                        if reused_slot:
                            release_url = upload_pdf_to_release(
                                repo=config.github_repo,
                                tag=meta.release_tag,
                                asset_name=meta.release_asset_name,
                                pdf_path=ocr_res.output_pdf_path,
                                allow_clobber=True,
                            )
                            actual_tag, _ = parse_release_url(release_url)
                            if actual_tag:
                                meta.release_tag = actual_tag
                        else:
                            tail = meta.release_asset_name[len(f"{base_key}_") : -4]
                            start_counter = int(tail) if tail.isdigit() else 1
                            release_url, actual_tag, final_asset = upload_pdf_with_unique_counter(
                                repo=config.github_repo,
                                tag=meta.release_tag,
                                base_key=base_key,
                                start_counter=start_counter,
                                pdf_path=ocr_res.output_pdf_path,
                                allow_clobber=False,
                            )
                            meta.release_tag = actual_tag
                            meta.release_asset_name = final_asset
                    elif args.local_pdf_out:
                        local_target = Path(args.local_pdf_out) / meta.release_tag / meta.release_asset_name
                        local_target.parent.mkdir(parents=True, exist_ok=True)
                        local_target.write_bytes(ocr_res.output_pdf_path.read_bytes())
                        release_url = str(local_target)

                    final_meta_dict = meta.to_dict()
                    known_records[item.ftp_path] = {"metadata": final_meta_dict, "release_url": release_url}
                    shard_records[item.ftp_path] = {
                        "ftp_path": item.ftp_path,
                        "size": item.size,
                        "mtime_str": item.mtime_str,
                        "sha256": ocr_res.sha256,
                        "pages": ocr_res.pages,
                        "chars_per_page": ocr_res.chars_per_page,
                        "ocr_engine": ocr_res.ocr_engine,
                        "low_confidence": ocr_res.low_confidence,
                        "release_url": release_url,
                        "metadata": final_meta_dict,
                        "questions": [q.to_dict() for q in questions],
                    }
                    texts_by_program.setdefault(meta.program_slug, {})[meta.paper_id] = ocr_res.page_texts
                    print(f"  OK [{meta.program_slug}] {meta.course_name} ({meta.year}) -> {len(questions)} qs, {ocr_res.ocr_engine}")
                except Exception as exc:
                    print(f"  ERR {item.ftp_path}: {exc}")
                    shard_records[item.ftp_path] = {
                        "ftp_path": item.ftp_path,
                        "size": item.size,
                        "mtime_str": item.mtime_str,
                        "error": str(exc),
                    }
    finally:
        client.close()

    shard_out = Path(args.shard_out)
    shard_out.parent.mkdir(parents=True, exist_ok=True)
    shard_out.write_text(
        json.dumps({"records": shard_records, "texts_by_program": texts_by_program}, indent=2),
        encoding="utf-8",
    )
    return 0


def cmd_merge_shards(args: argparse.Namespace, config: PipelineConfig) -> int:
    manifest = load_manifest(config.manifest_dir, config.manifest_path)
    records = manifest.setdefault("records", {})
    texts_by_program: dict[str, dict[str, list[str]]] = {}

    skipped_errors = 0
    for shard_file in sorted(Path(args.shards_dir).rglob("*.json")):
        payload = json.loads(shard_file.read_text(encoding="utf-8"))
        for ftp_path, rec in payload.get("records", {}).items():
            if rec.get("error"):
                skipped_errors += 1
                continue
            records[ftp_path] = rec
        for prog_slug, pmap in payload.get("texts_by_program", {}).items():
            texts_by_program.setdefault(prog_slug, {}).update(pmap)

    save_manifest(config.manifest_dir, manifest)
    if texts_by_program:
        save_text_cache_by_program(config, texts_by_program)
    print(f"Merged manifest total records: {len(records)}; skipped failed records: {skipped_errors}")
    return 0


def cmd_ingest_syllabi(args: argparse.Namespace, config: PipelineConfig) -> int:
    parsed = ingest_syllabi_directory(
        config.syllabi_raw_dir,
        config.syllabi_parsed_dir,
        ocr_scanned=bool(getattr(args, "ocr_scanned", False)),
    )
    print(f"Parsed {len(parsed)} syllabus course entries into {config.syllabi_parsed_dir}")
    return 0


def cmd_build_web(args: argparse.Namespace, config: PipelineConfig) -> int:
    manifest = load_manifest(config.manifest_dir, config.manifest_path)
    text_cache = load_text_cache(config)
    # Inject cached page_texts into transient copy without mutating manifest chunks.
    transient_records: dict[str, dict] = {}
    for ftp_path, rec in manifest.get("records", {}).items():
        if "metadata" not in rec:
            continue
        copy_rec = dict(rec)
        paper_id = rec["metadata"]["paper_id"]
        if paper_id in text_cache:
            copy_rec["page_texts"] = text_cache[paper_id]
        transient_records[ftp_path] = copy_rec

    catalog = build_web_bundle({"records": transient_records}, config=config)
    print(
        f"Built web catalog: {catalog['total_courses']} courses, "
        f"{catalog['total_papers']} papers, {catalog['total_questions']} questions"
    )
    return 0


def cmd_rename_releases(args: argparse.Namespace, config: PipelineConfig) -> int:
    summary = execute_release_renames(
        config=config,
        apply=bool(args.apply),
        offline=bool(args.offline),
        checkpoint_every=args.checkpoint_every,
    )
    print(json.dumps(summary, indent=2))
    return 1 if summary["errors"] and not args.apply else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pyq", description="Campus PYQ Archive CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_probe = sub.add_parser("probe", help="Test FTP connectivity and list root directories")
    p_probe.add_argument("--host", default=None)

    p_check = sub.add_parser("check-ftp", help="Diff live FTP tree against manifest")
    p_check.add_argument("--status-out", default="state/ftp-diff.json")
    p_check.add_argument("--gist-id", default=os.getenv("FTP_STATUS_GIST_ID", ""))
    p_check.add_argument("--roots", nargs="*", default=None)

    p_notify = sub.add_parser("notify", help="Send Gmail SMTP alert if FTP diff changed")
    p_notify.add_argument("--diff-file", default="state/ftp-diff.json")
    p_notify.add_argument("--gist-id", default=os.getenv("FTP_STATUS_GIST_ID", ""))
    p_notify.add_argument("--site-url", default="https://deveshbaderiya.github.io/projects/1249/")

    p_sync = sub.add_parser("sync-shard", help="Download, OCR, and parse one shard of pending FTP PDFs")
    p_sync.add_argument("--shard-index", type=int, default=0)
    p_sync.add_argument("--shard-count", type=int, default=1)
    p_sync.add_argument("--limit", type=int, default=0, help="Max pending PDFs to consider (0 = all)")
    p_sync.add_argument("--ocr-jobs", type=int, default=2)
    p_sync.add_argument("--upload-releases", action="store_true")
    p_sync.add_argument("--local-pdf-out", default="")
    p_sync.add_argument("--shard-out", default="state/shards/shard-0.json")
    p_sync.add_argument("--roots", nargs="*", default=None)
    p_sync.add_argument("--roots-raw", default=None, help="FTP root path or quoted shell-style list of roots")

    p_merge = sub.add_parser("merge-shards", help="Merge shard outputs into state/manifest/")
    p_merge.add_argument("--shards-dir", default="state/shards")

    p_syl = sub.add_parser("ingest-syllabi", help="Parse all raw syllabus files into syllabi/parsed/")
    p_syl.add_argument("--ocr-scanned", action="store_true", help="Run OCR on image-only syllabus PDFs")

    sub.add_parser("build-web", help="Build sharded frontend JSON + Pagefind stubs")

    p_ren = sub.add_parser("rename-releases", help="Normalize departments/titles and rename release assets in place")
    p_ren.add_argument("--apply", action="store_true", help="Apply live GitHub Release PATCH renames and update state/manifest/")
    p_ren.add_argument("--offline", action="store_true", help="Dry-run collision check without querying live GitHub Release API")
    p_ren.add_argument("--checkpoint-every", type=int, default=200)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = PipelineConfig.from_env()

    dispatch = {
        "probe": cmd_probe,
        "check-ftp": cmd_check_ftp,
        "notify": cmd_notify,
        "sync-shard": cmd_sync_shard,
        "merge-shards": cmd_merge_shards,
        "ingest-syllabi": cmd_ingest_syllabi,
        "build-web": cmd_build_web,
        "rename-releases": cmd_rename_releases,
    }
    return dispatch[args.command](args, config)


if __name__ == "__main__":
    raise SystemExit(main())

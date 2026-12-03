"""Resumable in-place GitHub Release asset renamer and metadata normalizer."""

from __future__ import annotations

import concurrent.futures
import copy
import http.client
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import PipelineConfig
from .ftp_crawler import load_manifest, save_manifest
from .metadata import (
    _is_short_abbreviation_subject,
    _is_valid_course_code,
    _select_header_page,
    _extract_course_code,
    _extract_semester,
    clean_subject_fragment,
    format_course_title,
    is_placeholder_subject,
    load_page_texts_map,
    normalize_subject_slug,
    resolve_subject_identity,
)
from .naming import assign_structured_asset_names, resolve_department
from .release_sync import parse_release_url


@dataclass(frozen=True)
class RenameOperation:
    ftp_path: str
    tag: str
    old_name: str
    new_name: str
    asset_id: int | None
    old_url: str
    new_url: str


@dataclass(frozen=True)
class PrepareStats:
    total_records: int
    departments_updated: int
    numeric_titles_resolved: int
    first_year_semesters_fixed: int
    target_names_total: int


def _resolve_github_token(explicit_token: str | None = None) -> str:
    if explicit_token:
        return explicit_token.strip()
    for env_key in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(env_key)
        if val and val.strip():
            return val.strip()
    proc = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=False)
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    raise RuntimeError("No GitHub token found in GH_TOKEN, GITHUB_TOKEN, or `gh auth token`.")


def _load_syllabus_titles(config: PipelineConfig) -> dict[str, str]:
    """Load `COURSE_CODE -> course_name` from `syllabi/parsed/*.json` without importing PyMuPDF."""
    titles: dict[str, str] = {}
    parsed_dir = config.syllabi_parsed_dir
    if not parsed_dir.is_dir():
        return titles
    for path in sorted(parsed_dir.rglob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        entries = payload if isinstance(payload, list) else payload.get("courses") or [payload]
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            code = (entry.get("course_code") or "").strip().upper()
            name = clean_subject_fragment(str(entry.get("course_name") or ""))
            if code and name and not is_placeholder_subject(name, code):
                titles.setdefault(code, format_course_title(name))
    return titles


def prepare_enriched_manifest(
    manifest: dict,
    text_cache: dict[str, list[str]],
    syllabus_titles: dict[str, str] | None = None,
) -> tuple[dict, dict[str, str], PrepareStats]:
    """Return a deep-copied enriched manifest + `{ftp_path: target_asset_name}` + stats."""
    updated = copy.deepcopy(manifest)
    records: dict[str, dict] = updated.get("records", {})
    dept_updates = 0
    numeric_resolved = 0
    fy_sem_fixed = 0
    code_title_counts: dict[tuple[str, str], dict[str, int]] = {}
    unresolved_paths: list[str] = []

    for ftp_path in sorted(records.keys()):
        rec = records[ftp_path]
        meta = rec.get("metadata")
        if not meta:
            continue

        page_texts = rec.get("page_texts") or text_cache.get(meta.get("paper_id", ""), [])
        header_page = _select_header_page(page_texts)
        first_page = page_texts[0] if page_texts else ""

        curr_code = meta.get("course_code")
        if curr_code:
            curr_code = re.sub(r"\s+", "", str(curr_code)).upper().strip("-")
        if curr_code and not _is_valid_course_code(curr_code):
            curr_code = None
        if not curr_code and header_page:
            combined_head = "\n".join(page_texts[:4])[:6000]
            curr_code = _extract_course_code(header_page[:2500]) or _extract_course_code(combined_head)
        meta["course_code"] = curr_code

        raw_branch = meta.get("raw_branch") or meta.get("branch") or "General"
        meta["raw_branch"] = raw_branch
        dept_info = resolve_department(meta.get("program_slug", ""), raw_branch, curr_code)
        if meta.get("branch") != dept_info.ui_label:
            meta["branch"] = dept_info.ui_label
            dept_updates += 1

        if "FIRST YEAR" in raw_branch.upper() and (header_page or first_page):
            ocr_sem = _extract_semester((header_page or first_page)[:2500])
            if ocr_sem in (1, 2) and meta.get("semester") != ocr_sem:
                meta["semester"] = ocr_sem
                fy_sem_fixed += 1

        curr_name = str(meta.get("course_name") or "").strip()
        was_placeholder = is_placeholder_subject(curr_name, curr_code) or _is_short_abbreviation_subject(curr_name)
        clean_title, subject_slug = resolve_subject_identity(
            curr_name,
            page_texts,
            ftp_path=ftp_path,
            course_code=curr_code,
            syllabus_titles=syllabus_titles,
        )
        new_course_id = f"{meta['program_slug']}__{subject_slug}"
        if clean_title != curr_name or meta.get("course_id") != new_course_id:
            meta["course_name"] = clean_title
            meta["course_id"] = new_course_id
            if was_placeholder or clean_title != curr_name:
                numeric_resolved += 1

        if not is_placeholder_subject(clean_title, curr_code) and curr_code:
            key = (meta.get("program_slug", ""), curr_code)
            bucket = code_title_counts.setdefault(key, {})
            bucket[clean_title] = bucket.get(clean_title, 0) + 1
        elif is_placeholder_subject(clean_title, curr_code) and curr_code:
            unresolved_paths.append(ftp_path)

        url_tag, url_asset = parse_release_url(rec.get("release_url"))
        if url_tag:
            meta["release_tag"] = url_tag
        if url_asset:
            meta["release_asset_name"] = url_asset

    # Second pass: resolve remaining placeholder records from unambiguous same-(program, code) sibling papers
    for ftp_path in unresolved_paths:
        meta = records[ftp_path]["metadata"]
        key = (meta.get("program_slug", ""), str(meta.get("course_code") or ""))
        counts = code_title_counts.get(key)
        if not counts:
            continue
        total = sum(counts.values())
        best_title, best_n = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
        if best_n / total >= 0.75:
            meta["course_name"] = best_title
            meta["course_id"] = f"{meta['program_slug']}__{normalize_subject_slug(best_title)}"
            numeric_resolved += 1

    target_names = assign_structured_asset_names(records)
    stats = PrepareStats(
        total_records=len(records),
        departments_updated=dept_updates,
        numeric_titles_resolved=numeric_resolved,
        first_year_semesters_fixed=fy_sem_fixed,
        target_names_total=len(target_names),
    )
    return updated, target_names, stats


class GitHubReleaseClient:
    """Rate-limit-aware GitHub REST client for release asset listing and in-place PATCH."""

    def __init__(
        self,
        repo: str,
        token: str,
        *,
        min_remaining_buffer: int = 50,
        sleep_fn: Callable[[float], None] = time.sleep,
        urlopen_fn=None,
    ) -> None:
        self.repo = repo
        self.token = token
        self.min_remaining_buffer = min_remaining_buffer
        self.sleep_fn = sleep_fn
        self.urlopen_fn = urlopen_fn
        self.api_calls = 0
        self._lock = threading.Lock()
        self._tls = threading.local()

    def _get_conn(self) -> http.client.HTTPSConnection:
        conn = getattr(self._tls, "conn", None)
        if conn is None:
            conn = http.client.HTTPSConnection("api.github.com", timeout=30)
            self._tls.conn = conn
        return conn

    def _close_conn(self) -> None:
        conn = getattr(self._tls, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._tls.conn = None

    def _send_once(
        self, method: str, url: str, headers: dict[str, str], payload: bytes | None
    ) -> tuple[int, dict[str, str], str]:
        if self.urlopen_fn is not None:
            req = urllib.request.Request(url, data=payload, headers=headers, method=method)
            try:
                with self.urlopen_fn(req, timeout=30) as resp:
                    resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                    return getattr(resp, "status", 200), resp_headers, resp.read().decode("utf-8")
            except urllib.error.HTTPError as err:
                err_headers = {k.lower(): v for k, v in err.headers.items()} if err.headers else {}
                err_body = err.read().decode("utf-8", errors="replace") if err.fp else str(err)
                return err.code, err_headers, err_body

        parsed = urllib.parse.urlsplit(url)
        path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        conn = self._get_conn()
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        if resp_headers.get("connection", "").lower() == "close":
            self._close_conn()
        return resp.status, resp_headers, raw

    def _request(self, method: str, url: str, body: dict | None = None) -> tuple[dict | list, dict[str, str]]:
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "rbu-rcoem-pyq-archive-renamer",
            "Connection": "keep-alive",
        }
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        if payload is not None:
            headers["Content-Type"] = "application/json"

        max_attempts = 6
        for attempt in range(max_attempts):
            try:
                status, resp_headers, raw = self._send_once(method, url, headers, payload)
                with self._lock:
                    self.api_calls += 1
            except (http.client.HTTPException, OSError) as exc:
                self._close_conn()
                if attempt < max_attempts - 1:
                    wait_s = float(min(30, 2 ** (attempt + 1)))
                    print(f"Network error ({exc}) on {method} {url}; retrying in {wait_s:.0f}s...", flush=True)
                    self.sleep_fn(wait_s)
                    continue
                raise

            is_rate_limit = status in (403, 429) and (
                "rate limit" in raw.lower()
                or resp_headers.get("x-ratelimit-remaining") == "0"
                or "retry-after" in resp_headers
            )
            if is_rate_limit and attempt < max_attempts - 1:
                retry_after = resp_headers.get("retry-after")
                if retry_after and retry_after.isdigit():
                    wait_s = max(5.0, float(retry_after) + 2.0)
                else:
                    reset_ts = float(resp_headers.get("x-ratelimit-reset", time.time() + 60))
                    wait_s = max(5.0, min(reset_ts - time.time() + 5.0, 3660.0))
                print(f"Rate limit pause ({wait_s:.0f}s) on {method} {url}...", flush=True)
                self.sleep_fn(wait_s)
                continue

            if status in (500, 502, 503, 504) and attempt < max_attempts - 1:
                wait_s = float(min(30, 2 ** (attempt + 1)))
                self._close_conn()
                print(f"Transient GitHub {status} on {method} {url}; retrying in {wait_s:.0f}s...", flush=True)
                self.sleep_fn(wait_s)
                continue

            if status >= 400:
                raise RuntimeError(f"GitHub API {status} on {method} {url}: {raw}")

            data = json.loads(raw) if raw else {}
            self._maybe_sleep_for_rate_limit(resp_headers)
            return data, resp_headers
        raise RuntimeError(f"Exhausted retries on {method} {url}")

    def _maybe_sleep_for_rate_limit(self, headers: dict[str, str]) -> None:
        rem_raw = headers.get("x-ratelimit-remaining")
        reset_raw = headers.get("x-ratelimit-reset")
        if rem_raw is None or not rem_raw.isdigit():
            return
        remaining = int(rem_raw)
        if remaining <= self.min_remaining_buffer and reset_raw:
            try:
                reset_ts = float(reset_raw)
            except ValueError:
                return
            wait_s = max(2.0, min(reset_ts - time.time() + 5.0, 3660.0))
            print(f"Rate limit low ({remaining} remaining). Sleeping {wait_s:.0f}s until reset...", flush=True)
            self.sleep_fn(wait_s)

    def list_release_ids_by_tag(self) -> dict[str, int]:
        """Fetch `{tag_name: release_id}` across all repo releases in minimal API calls."""
        tag_to_id: dict[str, int] = {}
        page = 1
        while True:
            url = f"https://api.github.com/repos/{self.repo}/releases?per_page=100&page={page}"
            items, _ = self._request("GET", url)
            if not items:
                break
            for item in items:
                tag_name = item.get("tag_name")
                if tag_name:
                    tag_to_id[tag_name] = int(item["id"])
            if len(items) < 100:
                break
            page += 1
        return tag_to_id

    def list_release_assets_by_tag(self, tag: str, release_id: int | None = None) -> dict[str, int]:
        """Return `{asset_name: asset_id}` for every asset attached to release `tag`."""
        if release_id is None:
            rel_url = f"https://api.github.com/repos/{self.repo}/releases/tags/{tag}"
            rel_data, _ = self._request("GET", rel_url)
            release_id = int(rel_data["id"])
        assets_map: dict[str, int] = {}
        page = 1
        while True:
            page_url = f"https://api.github.com/repos/{self.repo}/releases/{release_id}/assets?per_page=100&page={page}"
            items, _ = self._request("GET", page_url)
            if not items:
                break
            for item in items:
                assets_map[item["name"]] = int(item["id"])
            if len(items) < 100:
                break
            page += 1
        return assets_map

    def rename_asset(self, asset_id: int, new_name: str) -> dict:
        """Rename an existing GitHub Release asset in place via PATCH."""
        url = f"https://api.github.com/repos/{self.repo}/releases/assets/{asset_id}"
        data, _ = self._request("PATCH", url, body={"name": new_name})
        return data


def plan_release_renames(
    manifest: dict,
    text_cache: dict[str, list[str]],
    syllabus_titles: dict[str, str] | None = None,
    *,
    repo: str,
    live_assets_by_tag: dict[str, dict[str, int]] | None = None,
) -> tuple[dict, list[RenameOperation], list[str], PrepareStats]:
    """Compute full rename plan + verify zero duplicate targets or missing release assets."""
    enriched, target_names, stats = prepare_enriched_manifest(manifest, text_cache, syllabus_titles)
    records = enriched.get("records", {})

    operations: list[RenameOperation] = []
    errors: list[str] = []
    seen_targets: dict[tuple[str, str], str] = {}

    for ftp_path in sorted(target_names.keys()):
        rec = records[ftp_path]
        meta = rec["metadata"]
        old_url = rec.get("release_url") or ""
        url_tag, url_asset = parse_release_url(old_url)
        tag = url_tag or meta.get("release_tag") or ""
        old_name = url_asset or meta.get("release_asset_name") or ""
        new_name = target_names[ftp_path]

        if not tag or not old_url:
            errors.append(f"Missing release_url/tag for {ftp_path}")
            continue

        dup_key = (tag, new_name)
        if dup_key in seen_targets:
            errors.append(
                f"Target collision in tag {tag}: {new_name} claimed by {seen_targets[dup_key]} and {ftp_path}"
            )
            continue
        seen_targets[dup_key] = ftp_path

        asset_id: int | None = None
        if live_assets_by_tag is not None:
            tag_assets = live_assets_by_tag.get(tag, {})
            if old_name != new_name:
                if old_name in tag_assets:
                    asset_id = tag_assets[old_name]
                    if new_name in tag_assets:
                        errors.append(
                            f"Target asset already exists live in {tag}: {new_name} (for {ftp_path})"
                        )
                        continue
                elif new_name in tag_assets:
                    # Already renamed on GitHub Releases cleanly (idempotent resume)
                    asset_id = tag_assets[new_name]
                    old_name = new_name
                else:
                    errors.append(f"Live asset missing in {tag}: {old_name} ({ftp_path})")
                    continue

        new_url = f"https://github.com/{repo}/releases/download/{tag}/{new_name}"
        operations.append(
            RenameOperation(
                ftp_path=ftp_path,
                tag=tag,
                old_name=old_name,
                new_name=new_name,
                asset_id=asset_id,
                old_url=old_url,
                new_url=new_url,
            )
        )

    return enriched, operations, errors, stats


def fetch_live_release_inventory(
    manifest: dict,
    client: GitHubReleaseClient,
) -> dict[str, dict[str, int]]:
    """Fetch asset maps for every release tag referenced by manifest records."""
    tags: set[str] = set()
    for rec in manifest.get("records", {}).values():
        url_tag, _ = parse_release_url(rec.get("release_url"))
        tag = url_tag or (rec.get("metadata") or {}).get("release_tag")
        if tag:
            tags.add(tag)

    inventory: dict[str, dict[str, int]] = {}
    sorted_tags = sorted(tags)
    if client.urlopen_fn is not None or len(sorted_tags) <= 1:
        for idx, tag in enumerate(sorted_tags, start=1):
            inventory[tag] = client.list_release_assets_by_tag(tag)
            if idx % 15 == 0 or idx == len(sorted_tags):
                print(f"Inventoried {idx}/{len(sorted_tags)} release tags ({client.api_calls} API calls)...", flush=True)
        return inventory

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {pool.submit(client.list_release_assets_by_tag, tag): tag for tag in sorted_tags}
        done_count = 0
        for fut in concurrent.futures.as_completed(future_map):
            tag = future_map[fut]
            inventory[tag] = fut.result()
            done_count += 1
            if done_count % 15 == 0 or done_count == len(sorted_tags):
                print(
                    f"Inventoried {done_count}/{len(sorted_tags)} release tags ({client.api_calls} API calls)...",
                    flush=True,
                )
    return inventory


def execute_release_renames(
    config: PipelineConfig,
    *,
    apply: bool = False,
    offline: bool = False,
    token: str | None = None,
    checkpoint_every: int = 200,
    client: GitHubReleaseClient | None = None,
) -> dict:
    """Dry-run or apply structured metadata normalization + in-place release asset renames."""
    manifest = load_manifest(config.manifest_dir, config.manifest_path)
    text_cache = load_page_texts_map(config.state_dir / "texts")
    syllabus_titles = _load_syllabus_titles(config)

    live_inventory: dict[str, dict[str, int]] | None = None
    active_client = client
    if not offline:
        if active_client is None:
            active_client = GitHubReleaseClient(config.github_repo, _resolve_github_token(token))
        live_inventory = fetch_live_release_inventory(manifest, active_client)

    enriched, operations, errors, stats = plan_release_renames(
        manifest,
        text_cache,
        syllabus_titles,
        repo=config.github_repo,
        live_assets_by_tag=live_inventory,
    )

    to_rename = [op for op in operations if op.old_name != op.new_name]
    result = {
        "total_records": stats.total_records,
        "departments_updated": stats.departments_updated,
        "numeric_titles_resolved": stats.numeric_titles_resolved,
        "first_year_semesters_fixed": stats.first_year_semesters_fixed,
        "planned_operations": len(operations),
        "renames_needed": len(to_rename),
        "already_renamed": len(operations) - len(to_rename),
        "errors": errors,
        "renamed_applied": 0,
        "sample_renames": [
            {"tag": op.tag, "old": op.old_name, "new": op.new_name, "ftp_path": op.ftp_path}
            for op in to_rename[:15]
        ],
    }

    if not apply:
        return result

    if errors:
        raise RuntimeError(f"Aborting --apply due to {len(errors)} validation errors; first: {errors[0]}")
    if active_client is None:
        raise RuntimeError("Live GitHubReleaseClient is required for --apply (cannot run --apply with --offline)")

    # Write backup copy outside git-tracked manifest dir before mutating
    backup_path = config.state_dir / "manifest.pre_rename.backup.json"
    if not backup_path.exists():
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path.write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")

    records = enriched["records"]
    # Apply metadata cleanup even for unchanged asset names
    for op in operations:
        rec = records[op.ftp_path]
        if op.old_name == op.new_name:
            rec["release_url"] = op.new_url
            rec["metadata"]["release_tag"] = op.tag
            rec["metadata"]["release_asset_name"] = op.new_name

    applied = 0
    try:
        for op in to_rename:
            if op.asset_id is None:
                raise RuntimeError(f"Missing live asset_id for {op.tag}/{op.old_name}")
            resp = active_client.rename_asset(op.asset_id, op.new_name)
            rec = records[op.ftp_path]
            rec["release_url"] = resp.get("browser_download_url") or op.new_url
            rec["metadata"]["release_tag"] = op.tag
            rec["metadata"]["release_asset_name"] = resp.get("name") or op.new_name
            applied += 1
            if checkpoint_every > 0 and applied % checkpoint_every == 0:
                save_manifest(config.manifest_dir, enriched)
                print(f"Checkpointed {applied}/{len(to_rename)} release asset renames...")
    finally:
        # Always persist completed partial progress so manifest never drifts from live Releases
        save_manifest(config.manifest_dir, enriched)

    result["renamed_applied"] = applied
    return result

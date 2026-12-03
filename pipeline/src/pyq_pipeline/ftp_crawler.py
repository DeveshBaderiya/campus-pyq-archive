"""FTP crawler, IIS LIST parser, path metadata normalizer, and manifest diff engine."""

from __future__ import annotations

import ftplib
import hashlib
import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from .config import PROGRAM_SLUGS, SUPPORTED_EXTENSIONS, PipelineConfig

_FTP_LIST_ERRORS = ftplib.all_errors + (UnicodeDecodeError,)
_MANIFEST_CHUNK_MAX_BYTES = 40 * 1024 * 1024

_DOS_LIST_RE = re.compile(
    r"^(?P<date>\d{2}-\d{2}-\d{2})\s+(?P<time>\d{2}:\d{2}(?:AM|PM))\s+(?P<kind><DIR>|\d+)\s+(?P<name>.+)$"
)
_UNIX_LIST_RE = re.compile(
    r"^(?P<perms>[drwx\-lspStT]{10})\s+\d+\s+\S+\s+\S+\s+(?P<size>\d+)\s+(?P<mtime>\w+\s+\d+\s+[\d:]+)\s+(?P<name>.+)$"
)
_SESSION_YEAR_RE = re.compile(r"\b(SUMMER|WINTER)\s*[-_]?\s*(\d{2,4})\b", re.IGNORECASE)
_EXAM_TYPE_RE = re.compile(r"^(REGULAR|MAKE\s*-?\s*UP)$", re.IGNORECASE)
_SEM_ORDINAL_MAP = {
    "FIRST": 1,
    "1ST": 1,
    "I": 1,
    "SECOND": 2,
    "2ND": 2,
    "II": 2,
    "THIRD": 3,
    "3RD": 3,
    "III": 3,
    "FOURTH": 4,
    "4TH": 4,
    "IV": 4,
    "FIFTH": 5,
    "5TH": 5,
    "V": 5,
    "SIXTH": 6,
    "6TH": 6,
    "VI": 6,
    "SEVENTH": 7,
    "7TH": 7,
    "VII": 7,
    "EIGHTH": 8,
    "8TH": 8,
    "VIII": 8,
}
_SEM_SEGMENT_RE = re.compile(
    r"\b(?:(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|\d+(?:ST|ND|RD|TH)|I{1,3}|IV|VI{0,3})\s*SEM(?:ESTER)?|SEM(?:ESTER)?\s*[-:]?\s*(\d+|I{1,3}|IV|VI{0,3}))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RemoteEntry:
    """Represents a single file discovered on the FTP server."""

    ftp_path: str
    size: int
    mtime_str: str
    name: str
    is_dir: bool = False

    def signature(self) -> str:
        return f"{self.ftp_path}|{self.size}|{self.mtime_str}"


@dataclass(frozen=True)
class NormalizedPathInfo:
    """Structured metadata inferred from an FTP path."""

    paper_id: str
    ftp_path: str
    program: str
    program_slug: str
    branch: str
    exam_type: str
    session: str
    year: int | None
    semester_hint: int | None
    subject_guess: str
    release_tag: str
    release_asset_name: str


def parse_list_line(line: str, parent_dir: str) -> RemoteEntry | None:
    """Parse one Microsoft IIS or Unix FTP LIST line into a RemoteEntry."""
    stripped = line.strip()
    if not stripped:
        return None

    m = _DOS_LIST_RE.match(stripped)
    if m:
        kind = m.group("kind")
        is_dir = kind == "<DIR>"
        size = 0 if is_dir else int(kind)
        name = m.group("name").strip()
        if name in {".", ".."}:
            return None
        full_path = f"{parent_dir.rstrip('/')}/{name}" if parent_dir != "/" else f"/{name}"
        return RemoteEntry(
            ftp_path=full_path,
            size=size,
            mtime_str=f"{m.group('date')} {m.group('time')}",
            name=name,
            is_dir=is_dir,
        )

    m_unix = _UNIX_LIST_RE.match(stripped)
    if m_unix:
        is_dir = m_unix.group("perms").startswith("d")
        name = m_unix.group("name").strip()
        if name in {".", ".."}:
            return None
        full_path = f"{parent_dir.rstrip('/')}/{name}" if parent_dir != "/" else f"/{name}"
        return RemoteEntry(
            ftp_path=full_path,
            size=0 if is_dir else int(m_unix.group("size")),
            mtime_str=m_unix.group("mtime"),
            name=name,
            is_dir=is_dir,
        )

    return None


def _slugify(text: str, max_len: int = 64) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return (cleaned[:max_len].strip("-")) or "paper"


def _parse_semester_token(segment: str) -> int | None:
    m = _SEM_SEGMENT_RE.search(segment)
    if not m:
        return None
    token = (m.group(1) or m.group(2) or "").upper()
    if token.isdigit():
        val = int(token)
        return val if 1 <= val <= 10 else None
    return _SEM_ORDINAL_MAP.get(token)


def normalize_ftp_path(ftp_path: str) -> NormalizedPathInfo:
    """Extract normalized program, branch, exam type, session, year, and release naming."""
    parts = [p.strip() for p in ftp_path.strip("/").split("/") if p.strip()]
    filename = parts[-1] if parts else "paper.pdf"
    dirs = parts[:-1]

    program = dirs[0] if dirs else "Unknown"
    program_key = re.sub(r"\s+", " ", program.upper()).strip()
    program_slug = PROGRAM_SLUGS.get(program_key, _slugify(program, max_len=16))

    exam_idx: int | None = None
    exam_type = "Unknown"
    for idx, seg in enumerate(dirs[1:], start=1):
        if _EXAM_TYPE_RE.match(seg):
            exam_idx = idx
            compact = re.sub(r"[\s-]+", "", seg.upper())
            exam_type = "Make-Up" if compact == "MAKEUP" else "Regular"
            break

    if exam_idx is not None:
        branch_parts = dirs[1:exam_idx]
        after_exam = dirs[exam_idx + 1 :]
    else:
        branch_parts = dirs[1:2] if len(dirs) > 2 else []
        after_exam = dirs[2:] if len(dirs) > 2 else dirs[1:]

    branch = " / ".join(re.sub(r"\s+", " ", b).strip() for b in branch_parts) if branch_parts else "General"

    session = "Unknown"
    year: int | None = None
    semester_hint: int | None = None

    for seg in after_exam:
        m_sy = _SESSION_YEAR_RE.search(seg)
        if m_sy:
            session = m_sy.group(1).capitalize()
            raw_year = int(m_sy.group(2))
            year = 2000 + raw_year if raw_year < 100 else raw_year
        sem_val = _parse_semester_token(seg)
        if sem_val is not None:
            semester_hint = sem_val

    if semester_hint is None and "FIRST YEAR" in branch.upper():
        semester_hint = 1

    stem = Path(filename).stem
    subject_guess = re.sub(r"\s+", " ", stem).strip()
    paper_id = hashlib.sha1(ftp_path.encode("utf-8")).hexdigest()[:12]

    if year is not None:
        bucket = str(year)
    else:
        bucket = "misc"

    release_tag = f"pyqs-{program_slug}-{bucket}"
    release_asset_name = f"{paper_id[:8]}_{_slugify(subject_guess, max_len=56)}.pdf"

    return NormalizedPathInfo(
        paper_id=paper_id,
        ftp_path=ftp_path if ftp_path.startswith("/") else f"/{ftp_path}",
        program=re.sub(r"\s+", " ", program).strip(),
        program_slug=program_slug,
        branch=branch,
        exam_type=exam_type,
        session=session,
        year=year,
        semester_hint=semester_hint,
        subject_guess=subject_guess,
        release_tag=release_tag,
        release_asset_name=release_asset_name,
    )


class ResilientFTPClient:
    """FTP wrapper with passive mode, encoding fallback, and automatic reconnect."""

    def __init__(
        self,
        host: str,
        port: int = 21,
        user: str = "anonymous",
        password: str = "anonymous@example.com",
        timeout: int = 20,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.timeout = timeout
        self.encoding = "utf-8"
        self._ftp: ftplib.FTP | None = None

    def connect(self) -> str:
        self.close()
        ftp = ftplib.FTP(timeout=self.timeout)
        ftp.encoding = self.encoding
        welcome = ftp.connect(self.host, self.port, timeout=self.timeout)
        ftp.login(self.user, self.password)
        ftp.set_pasv(True)
        self._ftp = ftp
        return welcome

    def close(self) -> None:
        if self._ftp is not None:
            try:
                self._ftp.quit()
            except Exception:
                try:
                    self._ftp.close()
                except Exception:
                    pass
            finally:
                self._ftp = None

    def _ensure_connected(self) -> ftplib.FTP:
        if self._ftp is None:
            self.connect()
        assert self._ftp is not None
        return self._ftp

    def list_dir(self, remote_dir: str, retries: int = 3) -> list[RemoteEntry]:
        last_err: Exception | None = None
        for attempt in range(retries):
            try:
                ftp = self._ensure_connected()
                ftp.cwd(remote_dir)
                lines: list[str] = []
                ftp.retrlines("LIST", lines.append)
                entries: list[RemoteEntry] = []
                for line in lines:
                    parsed = parse_list_line(line, remote_dir)
                    if parsed is not None:
                        entries.append(parsed)
                return entries
            except _FTP_LIST_ERRORS as exc:
                last_err = exc
                if isinstance(exc, UnicodeDecodeError):
                    self.encoding = "cp1252"
                if attempt < retries - 1:
                    self.close()
        raise RuntimeError(f"Failed listing FTP directory {remote_dir}: {last_err}")

    def download_file(self, remote_path: str, local_path: Path, retries: int = 3) -> Path:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = local_path.with_suffix(".part")
        last_err: Exception | None = None
        for attempt in range(retries):
            try:
                ftp = self._ensure_connected()
                with tmp_path.open("wb") as fh:
                    ftp.retrbinary(f"RETR {remote_path}", fh.write, blocksize=65536)
                tmp_path.replace(local_path)
                return local_path
            except ftplib.all_errors as exc:
                last_err = exc
                if isinstance(exc, ftplib.error_perm):
                    # IIS FTP with Windows-1252 filenames (e.g. en-dash) can reject UTF-8 RETR with 550
                    self.encoding = "cp1252" if self.encoding == "utf-8" else "utf-8"
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                if attempt < retries - 1:
                    self.close()
        raise RuntimeError(f"Failed downloading {remote_path}: {last_err}")

    def walk_pdfs(
        self,
        roots: Iterable[str] = ("/",),
        extensions: set[str] = SUPPORTED_EXTENSIONS,
        on_dir: Callable[[str], None] | None = None,
        partition: tuple[int, int] | None = None,
    ) -> list[RemoteEntry]:
        """Walk roots, splitting sharded crawls across a shallow directory frontier."""
        queue: list[str] = []
        visited: set[str] = set()
        files: list[RemoteEntry] = []

        if partition is None:
            queue.extend(roots)
        else:
            shard_index, shard_count = partition
            if shard_count < 1 or not 0 <= shard_index < shard_count:
                raise ValueError("Invalid FTP crawl shard")

            def belongs_to_shard(path: str) -> bool:
                digest = hashlib.sha256(path.encode("utf-8")).digest()
                return int.from_bytes(digest[:8], "big") % shard_count == shard_index

            frontier = list(roots)
            for _ in range(4):
                next_frontier: list[str] = []
                for current in frontier:
                    if current in visited:
                        continue
                    visited.add(current)
                    if on_dir is not None:
                        on_dir(current)
                    for entry in self.list_dir(current):
                        if entry.is_dir:
                            next_frontier.append(entry.ftp_path)
                        elif Path(entry.name).suffix.lower() in extensions and belongs_to_shard(entry.ftp_path):
                            files.append(entry)
                frontier = next_frontier
                if len(frontier) >= shard_count * 2:
                    break

            queue.extend(path for path in frontier if belongs_to_shard(path))

        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            if on_dir is not None:
                on_dir(current)
            for entry in self.list_dir(current):
                if entry.is_dir:
                    queue.append(entry.ftp_path)
                elif Path(entry.name).suffix.lower() in extensions:
                    files.append(entry)

        files.sort(key=lambda item: item.ftp_path)
        return files


@dataclass(frozen=True)
class DiffReport:
    """Diff between remote FTP snapshot and committed manifest."""

    checked_at: str
    accessible: bool
    host: str
    error: str | None
    remote_count: int
    added: list[dict]
    modified: list[dict]
    removed: list[str]
    changed: bool
    diff_hash: str


def compute_diff(
    remote_entries: list[RemoteEntry],
    manifest_records: dict[str, dict],
    host: str,
) -> DiffReport:
    """Compare live FTP entries against manifest_records keyed by ftp_path."""
    remote_map = {e.ftp_path: e for e in remote_entries}
    added: list[dict] = []
    modified: list[dict] = []
    removed: list[str] = []

    for path, entry in sorted(remote_map.items()):
        existing = manifest_records.get(path)
        if existing is None:
            added.append({"ftp_path": path, "size": entry.size, "mtime_str": entry.mtime_str})
        elif int(existing.get("size", -1)) != entry.size or existing.get("mtime_str") != entry.mtime_str:
            modified.append({"ftp_path": path, "size": entry.size, "mtime_str": entry.mtime_str})

    for path in sorted(manifest_records.keys()):
        if path not in remote_map:
            removed.append(path)

    changed = bool(added or modified or removed)
    payload_for_hash = json.dumps(
        {"added": added, "modified": modified, "removed": removed},
        sort_keys=True,
    )
    diff_hash = hashlib.sha256(payload_for_hash.encode("utf-8")).hexdigest()[:16] if changed else ""

    return DiffReport(
        checked_at=datetime.now(timezone.utc).isoformat(),
        accessible=True,
        host=host,
        error=None,
        remote_count=len(remote_entries),
        added=added,
        modified=modified,
        removed=removed,
        changed=changed,
        diff_hash=diff_hash,
    )


def crawl_with_fallback(
    config: PipelineConfig,
    roots: tuple[str, ...] = ("/",),
    partition: tuple[int, int] | None = None,
) -> tuple[str, list[RemoteEntry]]:
    """Try primary FTP host first, falling back to campus LAN IP if configured."""
    hosts = [config.ftp_host]
    if config.ftp_fallback_host and config.ftp_fallback_host != config.ftp_host:
        hosts.append(config.ftp_fallback_host)

    errors: list[str] = []
    for host in hosts:
        client = ResilientFTPClient(
            host=host,
            port=config.ftp_port,
            user=config.ftp_user,
            password=config.ftp_password,
            timeout=config.ftp_timeout,
        )
        try:
            client.connect()
            files = client.walk_pdfs(roots=roots, partition=partition)
            return host, files
        except Exception as exc:
            errors.append(f"{host}: {exc}")
        finally:
            client.close()

    raise RuntimeError("All FTP hosts failed: " + " | ".join(errors))


def diff_to_status_json(report: DiffReport) -> dict:
    """Build compact status JSON written to public Gist for the frontend banner."""
    return {
        "checked_at": report.checked_at,
        "accessible": report.accessible,
        "host": report.host,
        "error": report.error,
        "remote_count": report.remote_count,
        "changed": report.changed,
        "added_count": len(report.added),
        "modified_count": len(report.modified),
        "removed_count": len(report.removed),
        "diff_hash": report.diff_hash,
        "new_files_sample": [item["ftp_path"] for item in (report.added + report.modified)[:20]],
    }


def load_manifest(path: Path, legacy_path: Path | None = None) -> dict:
    """Load program-year chunks, falling back to a legacy monolithic file."""
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))

    chunk_paths = sorted(path.glob("*.json")) if path.is_dir() else []
    if not chunk_paths:
        if legacy_path is not None and legacy_path.is_file():
            return json.loads(legacy_path.read_text(encoding="utf-8"))
        return {"version": 1, "generated_at": None, "records": {}}

    manifest = {"version": 1, "generated_at": None, "records": {}}
    for chunk_path in chunk_paths:
        chunk = json.loads(chunk_path.read_text(encoding="utf-8"))
        chunk_records = chunk.get("records")
        if not isinstance(chunk_records, dict):
            raise ValueError(f"Manifest chunk has no records mapping: {chunk_path}")
        for key, value in chunk.items():
            if key != "records":
                manifest[key] = value
        duplicates = manifest["records"].keys() & chunk_records.keys()
        if duplicates:
            sample = sorted(duplicates)[0]
            raise ValueError(f"Duplicate FTP path across manifest chunks: {sample}")
        manifest["records"].update(chunk_records)
    return manifest


def _manifest_bucket_token(value: object) -> str:
    token = re.sub(r"[^a-zA-Z0-9-]+", "-", str(value or "").strip()).strip("-").lower()
    return token or "unknown"


def _manifest_chunk_payload(metadata: dict, records: dict) -> dict:
    return {**metadata, "records": records}


def _partition_manifest_records(records: dict, metadata: dict) -> dict[str, list[dict]]:
    grouped: dict[str, dict] = {}
    for ftp_path, record in records.items():
        record_metadata = record.get("metadata") or {}
        program = _manifest_bucket_token(record_metadata.get("program_slug"))
        year = _manifest_bucket_token(record_metadata.get("year"))
        grouped.setdefault(f"{program}-{year}", {})[ftp_path] = record

    empty_size = len(
        json.dumps(
            _manifest_chunk_payload(metadata, {}),
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    )
    chunks: dict[str, list[dict]] = {}
    for bucket, bucket_records in sorted(grouped.items()):
        parts: list[dict] = []
        current: dict = {}
        current_size = empty_size
        for ftp_path, record in sorted(bucket_records.items()):
            key_size = len(json.dumps(ftp_path, ensure_ascii=False).encode("utf-8"))
            record_size = len(
                json.dumps(
                    record,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    sort_keys=True,
                ).encode("utf-8")
            )
            entry_size = key_size + 1 + record_size
            separator_size = 1 if current else 0
            if current and current_size + separator_size + entry_size > _MANIFEST_CHUNK_MAX_BYTES:
                parts.append(current)
                current = {}
                current_size = empty_size
                separator_size = 0
            if current_size + separator_size + entry_size > _MANIFEST_CHUNK_MAX_BYTES:
                raise ValueError(f"Manifest record exceeds chunk size limit: {ftp_path}")
            current[ftp_path] = record
            current_size += separator_size + entry_size
        if current:
            parts.append(current)
        chunks[bucket] = parts
    return chunks


def _retry_manifest_fs_operation(operation: Callable[[], object]) -> None:
    for attempt in range(1, 9):
        try:
            operation()
            return
        except PermissionError:
            if attempt == 8:
                raise
            time.sleep(0.05 * attempt)


def save_manifest(path: Path, data: dict) -> None:
    """Write deterministic compact program-year chunks below the GitHub file limit."""
    if path.suffix.lower() == ".json":
        raise ValueError("save_manifest expects the manifest directory, not the legacy file path")

    path.mkdir(parents=True, exist_ok=True)
    metadata = {key: value for key, value in data.items() if key != "records"}
    metadata["generated_at"] = datetime.now(timezone.utc).isoformat()
    records = data.get("records", {})
    if not isinstance(records, dict):
        raise ValueError("Manifest records must be a mapping")

    partitions = _partition_manifest_records(records, metadata)
    output: dict[Path, bytes] = {}
    for bucket, parts in partitions.items():
        for index, chunk_records in enumerate(parts, start=1):
            suffix = f"-part-{index:03d}" if len(parts) > 1 else ""
            chunk_path = path / f"{bucket}{suffix}.json"
            payload = _manifest_chunk_payload(metadata, chunk_records)
            content = json.dumps(
                payload,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            if len(content) > _MANIFEST_CHUNK_MAX_BYTES:
                raise ValueError(f"Manifest chunk exceeds size limit: {chunk_path}")
            output[chunk_path] = content

    temporary_paths: list[Path] = []
    try:
        for target, content in output.items():
            temporary = target.with_name(f".{target.name}.tmp")
            temporary.write_bytes(content)
            temporary_paths.append(temporary)
        for temporary, target in zip(temporary_paths, output):
            _retry_manifest_fs_operation(lambda: temporary.replace(target))
    finally:
        for temporary in temporary_paths:
            if temporary.exists():
                temporary.unlink()

    for old_chunk in path.glob("*.json"):
        if old_chunk not in output:
            _retry_manifest_fs_operation(old_chunk.unlink)


def entry_to_dict(entry: RemoteEntry) -> dict:
    return asdict(entry)

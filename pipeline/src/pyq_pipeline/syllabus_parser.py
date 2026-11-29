"""Parse single-course or multi-course university syllabus files into structured units and topics."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pymupdf

from .metadata import normalize_subject_slug
from .ocr_worker import process_pdf

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_PAGE_HEADER_NOISE_RE = re.compile(
    r"(?:Ramdeobaba\s+University,?\s*Nagpur|Shri\s+Ramdeobaba\s+College\s+of\s+Engineering\s+and\s+Management|"
    r"School\s+of\s+[A-Za-z &]+|Department\s+of\s+[A-Za-z &]+|"
    r"B\.?\s*Tech\.?\s+in\s+[A-Za-z &()]+)(?=\s|$)",
    re.IGNORECASE,
)

# Matches:
#   "Course Code: 24EE01TH0107   Course: Computer Architecture"
#   "Course Code: 24EE01TH0107\nCourse: Computer Architecture"
#   "CST201: Data Structures"
_COURSE_HEADER_RE = re.compile(
    r"(?:^|\n)[ \t]*(?:Course\s*Code\s*[:\-]\s*([A-Z0-9][A-Z0-9\-]{3,16})"
    r"(?:[ \t]*(?:\n[ \t]*)?Course(?:\s*(?:Title|Name))?\s*[:\-][ \t]*([^\n]+))?"
    r"|([A-Z]{2,5}\d{3,4}[A-Z]?)\s*[:\-][ \t]*([A-Z][A-Za-z0-9 &,/()\-]{4,80}))",
    re.MULTILINE | re.IGNORECASE,
)

_UNIT_HEADER_RE = re.compile(
    r"(?:^|\n)[ \t]*(?:UNIT|MODULE|MOD)\s*[-:.]?\s*(I{1,3}|IV|VI{0,3}|[1-8])\b\s*[:\-]?\s*(.*?)"
    r"(?:[\[\(]\s*(\d+)\s*(?:Hrs?|Hours?)\s*[\]\)])?[ \t]*(?=\n|$)",
    re.IGNORECASE,
)

_ROMAN_TO_INT = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
}


@dataclass
class SyllabusUnit:
    unit_number: int
    title: str
    hours: int | None
    topics: list[str] = field(default_factory=list)
    raw_text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ParsedSyllabus:
    course_slug: str
    course_code: str | None
    course_name: str
    source_file: str
    units: list[SyllabusUnit] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "course_slug": self.course_slug,
            "course_code": self.course_code,
            "course_name": self.course_name,
            "source_file": self.source_file,
            "units": [u.to_dict() for u in self.units],
        }


def _clean_extracted_text(text: str) -> str:
    text = _ZERO_WIDTH_RE.sub("", text).replace("\u00a0", " ")
    return text


def read_syllabus_text(path: Path, ocr_if_scanned: bool = False) -> str:
    """Read plain text from PDF, Markdown, or TXT syllabus files (with optional OCR fallback)."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        chunks: list[str] = []
        with pymupdf.open(path) as doc:
            for page in doc:
                chunks.append(page.get_text("text") or "")
        text = _clean_extracted_text("\n".join(chunks))
        if ocr_if_scanned and len(text.strip()) < 100:
            try:
                with tempfile.TemporaryDirectory() as tmp_dir:
                    ocr_res = process_pdf(path, Path(tmp_dir) / "ocr.pdf", min_chars_for_digital_pdf=40)
                    text = _clean_extracted_text(ocr_res.full_text)
            except Exception:
                pass
        return text
    return _clean_extracted_text(path.read_text(encoding="utf-8", errors="replace"))


def _split_topics(body: str) -> list[str]:
    """Split a syllabus unit body into clean topic phrases."""
    body = _PAGE_HEADER_NOISE_RE.sub(" ", body)
    normalized = re.sub(r"[•●▪]", ";", body)
    normalized = re.sub(r"\s*\n+\s*", " ", normalized)
    raw_parts = re.split(r"[;|]+|\.\s+(?=[A-Z])", normalized)
    topics: list[str] = []
    for part in raw_parts:
        sub_parts = [part] if len(part) < 90 else re.split(r",\s+(?![^()]*\))", part)
        for sub in sub_parts:
            clean = re.sub(r"\s+", " ", sub).strip(" .,:;-)")
            if len(clean) >= 3 and not re.fullmatch(r"\d*\s*(?:hrs?|hours?)", clean, re.IGNORECASE):
                topics.append(clean)
    seen: set[str] = set()
    unique: list[str] = []
    for t in topics:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            unique.append(t)
    return unique


def _clean_course_name(raw_name: str, code: str | None) -> str:
    name = _ZERO_WIDTH_RE.sub("", raw_name)
    if code:
        name = re.sub(rf"\bCourse\s*Code\s*[:\-]?\s*{re.escape(code)}\b", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\bCourse(?:\s*(?:Title|Name))?\s*[:\-]\s*", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s+", " ", name).strip(" .:-")
    return name


def _parse_units_from_block(block: str) -> list[SyllabusUnit]:
    matches = list(_UNIT_HEADER_RE.finditer(block))
    units: list[SyllabusUnit] = []
    for idx, match in enumerate(matches):
        token = match.group(1).upper()
        unit_num = int(token) if token.isdigit() else _ROMAN_TO_INT.get(token, idx + 1)
        # Stop if a subsequent course's Unit I starts inside an unsplit block
        if units and unit_num == 1 and any(u.unit_number >= 3 for u in units):
            break
        raw_title = re.sub(r"[\[\(]\s*\d+\s*(?:Hrs?|Hours?)\s*[\]\)]", "", match.group(2) or "")
        title = re.sub(r"\s+", " ", raw_title).strip(" .:-")
        hours = int(match.group(3)) if match.group(3) else None

        body_start = match.end()
        body_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(block)
        raw_body = block[body_start:body_end]
        raw_body = re.split(
            r"\n\s*(?:Text\s*Books?|Reference\s*Books?|Suggested\s*Readings?|Course\s*Outcomes?)\b",
            raw_body,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
        topics = _split_topics(raw_body)
        if not title and topics:
            title = topics[0][:70]
        units.append(
            SyllabusUnit(
                unit_number=unit_num,
                title=title or f"Unit {unit_num}",
                hours=hours,
                topics=topics,
                raw_text=re.sub(r"\s+", " ", raw_body).strip(),
            )
        )
    return units


def parse_syllabus_text(text: str, source_name: str) -> list[ParsedSyllabus]:
    """Parse one raw text blob into one or multiple ParsedSyllabus objects."""
    text = _clean_extracted_text(text)
    header_matches = list(_COURSE_HEADER_RE.finditer(text))
    slices: list[tuple[str | None, str, str]] = []

    if len(header_matches) >= 2:
        for idx, m in enumerate(header_matches):
            code = (m.group(1) or m.group(3) or "").strip().upper() or None
            name = (m.group(2) or m.group(4) or "").strip()
            start = m.start()
            end = header_matches[idx + 1].start() if idx + 1 < len(header_matches) else len(text)
            chunk = text[start:end]
            if _UNIT_HEADER_RE.search(chunk):
                if not name:
                    for line in chunk.splitlines()[1:6]:
                        line_c = line.strip()
                        if (
                            line_c
                            and not _UNIT_HEADER_RE.match("\n" + line_c)
                            and not re.match(r"^(?:L\s*:|Total\s*Credits|SYLLABUS|Course\s*(?:Code|Outcomes))", line_c, re.I)
                        ):
                            name = line_c
                            break
                clean_name = _clean_course_name(name, code) or (code or Path(source_name).stem)
                slices.append((code, clean_name, chunk))

    if not slices:
        code = None
        name = Path(source_name).stem.replace("_", " ").replace("-", " ").strip()
        if header_matches:
            m0 = header_matches[0]
            code = (m0.group(1) or m0.group(3) or "").strip().upper() or None
            candidate_name = _clean_course_name(m0.group(2) or m0.group(4) or "", code)
            if candidate_name:
                name = candidate_name
        slices.append((code, name, text))

    results: list[ParsedSyllabus] = []
    for code, name, chunk in slices:
        units = _parse_units_from_block(chunk)
        if not units:
            continue
        clean_name = _clean_course_name(name, code) or (code or "Course")
        results.append(
            ParsedSyllabus(
                course_slug=normalize_subject_slug(clean_name),
                course_code=code,
                course_name=clean_name,
                source_file=source_name,
                units=units,
            )
        )
    return results


def ingest_syllabi_directory(
    raw_dir: Path,
    parsed_dir: Path,
    ocr_scanned: bool = False,
) -> list[ParsedSyllabus]:
    """Parse all syllabus files in raw_dir and write normalized JSON files to parsed_dir."""
    parsed_dir.mkdir(parents=True, exist_ok=True)
    if not raw_dir.exists():
        return []

    source_files = [
        p
        for p in sorted(raw_dir.rglob("*"))
        if p.is_file()
        and p.suffix.lower() in {".pdf", ".txt", ".md"}
        and p.name.lower() != "readme.md"
    ]
    if not source_files:
        return []

    for old_json in parsed_dir.glob("*.json"):
        old_json.unlink()

    all_syllabi: list[ParsedSyllabus] = []
    for file_path in source_files:
        text = read_syllabus_text(file_path, ocr_if_scanned=ocr_scanned)
        parsed_list = parse_syllabus_text(text, file_path.name)
        for syl in parsed_list:
            # Keep distinct scheme/source versions without overwriting same-named courses
            src_hash = hashlib.sha1(f"{syl.source_file}:{syl.course_code}:{syl.course_slug}".encode("utf-8")).hexdigest()[:6]
            code_part = f"{syl.course_code.lower()}__" if syl.course_code else ""
            out_file = parsed_dir / f"{code_part}{syl.course_slug}__{src_hash}.json"
            out_file.write_text(json.dumps(syl.to_dict(), indent=2), encoding="utf-8")
            all_syllabi.append(syl)

    return all_syllabi


def load_parsed_syllabi(parsed_dir: Path) -> dict[str, ParsedSyllabus]:
    """Load all parsed syllabus JSONs keyed by course_slug and course_code (preferring richest unit set)."""
    mapping: dict[str, ParsedSyllabus] = {}
    if not parsed_dir.exists():
        return mapping

    def put_best(key: str, syl: ParsedSyllabus) -> None:
        existing = mapping.get(key)
        if existing is None or len(syl.units) > len(existing.units):
            mapping[key] = syl

    for json_file in sorted(parsed_dir.glob("*.json")):
        data = json.loads(json_file.read_text(encoding="utf-8"))
        units = [SyllabusUnit(**u) for u in data.get("units", [])]
        syl = ParsedSyllabus(
            course_slug=data["course_slug"],
            course_code=data.get("course_code"),
            course_name=data["course_name"],
            source_file=data.get("source_file", json_file.name),
            units=units,
        )
        put_best(syl.course_slug, syl)
        if syl.course_code:
            put_best(syl.course_code.upper(), syl)
    return mapping

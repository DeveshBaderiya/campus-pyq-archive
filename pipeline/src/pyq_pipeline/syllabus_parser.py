"""Parse single-course or multi-course university syllabus files into structured units and topics."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pymupdf

from .metadata import normalize_subject_slug

_COURSE_HEADER_RE = re.compile(
    r"(?:^|\n)\s*(?:Course\s*Code\s*[:\-]\s*([A-Z0-9\-]+)\s*(?:Course\s*(?:Title|Name)\s*[:\-]\s*(.+))?"
    r"|([A-Z]{2,5}\d{3,4}[A-Z]?)\s*[:\-]\s*([A-Z][A-Za-z0-9 &,/()\-]{4,80}))",
    re.MULTILINE,
)

_UNIT_HEADER_RE = re.compile(
    r"(?:^|\n)\s*(?:UNIT|MODULE|MOD)\s*[-:.]?\s*(I{1,3}|IV|VI{0,3}|[1-8])\b\s*[:\-]?\s*(.*?)(?:\[\s*(\d+)\s*(?:Hrs?|Hours?)\s*\])?(?=\n|$)",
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


def read_syllabus_text(path: Path) -> str:
    """Read plain text from PDF, Markdown, or TXT syllabus files."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        chunks: list[str] = []
        with pymupdf.open(path) as doc:
            for page in doc:
                chunks.append(page.get_text("text") or "")
        return "\n".join(chunks)
    return path.read_text(encoding="utf-8", errors="replace")


def _split_topics(body: str) -> list[str]:
    """Split a syllabus unit body into clean topic phrases."""
    normalized = re.sub(r"[•●▪]", ";", body)
    normalized = re.sub(r"\s*\n+\s*", " ", normalized)
    raw_parts = re.split(r"[;|]+|\.\s+(?=[A-Z])", normalized)
    topics: list[str] = []
    for part in raw_parts:
        # Sub-split very long comma chains while keeping parenthetical commas intact
        sub_parts = [part] if len(part) < 90 else re.split(r",\s+(?![^()]*\))", part)
        for sub in sub_parts:
            clean = re.sub(r"\s+", " ", sub).strip(" .,:;-")
            if len(clean) >= 3 and not re.fullmatch(r"\d+\s*(?:hrs?|hours?)", clean, re.IGNORECASE):
                topics.append(clean)
    # Deduplicate preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for t in topics:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            unique.append(t)
    return unique


def _parse_units_from_block(block: str) -> list[SyllabusUnit]:
    matches = list(_UNIT_HEADER_RE.finditer(block))
    units: list[SyllabusUnit] = []
    for idx, match in enumerate(matches):
        token = match.group(1).upper()
        unit_num = int(token) if token.isdigit() else _ROMAN_TO_INT.get(token, idx + 1)
        title = re.sub(r"\s+", " ", (match.group(2) or "")).strip(" .:-")
        hours = int(match.group(3)) if match.group(3) else None

        body_start = match.end()
        body_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(block)
        raw_body = block[body_start:body_end]
        # Stop before Text Books / Reference Books / Course Outcomes trailers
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
    header_matches = list(_COURSE_HEADER_RE.finditer(text))
    # Filter false positives that have no Unit blocks inside their slice
    slices: list[tuple[str | None, str, str]] = []

    if len(header_matches) >= 2:
        for idx, m in enumerate(header_matches):
            code = (m.group(1) or m.group(3) or "").strip() or None
            name = (m.group(2) or m.group(4) or "").strip()
            start = m.start()
            end = header_matches[idx + 1].start() if idx + 1 < len(header_matches) else len(text)
            chunk = text[start:end]
            if _UNIT_HEADER_RE.search(chunk):
                if not name:
                    # Try reading next non-empty line for course name
                    for line in chunk.splitlines()[1:4]:
                        line_c = line.strip()
                        if line_c and not _UNIT_HEADER_RE.match("\n" + line_c):
                            name = line_c
                            break
                slices.append((code, name or Path(source_name).stem, chunk))

    if not slices:
        # Single-course syllabus file
        code: str | None = None
        name = Path(source_name).stem.replace("_", " ").replace("-", " ").strip()
        if header_matches:
            m0 = header_matches[0]
            code = (m0.group(1) or m0.group(3) or "").strip() or None
            candidate_name = (m0.group(2) or m0.group(4) or "").strip()
            if candidate_name:
                name = candidate_name
        slices.append((code, name, text))

    results: list[ParsedSyllabus] = []
    for code, name, chunk in slices:
        units = _parse_units_from_block(chunk)
        if not units:
            continue
        clean_name = re.sub(r"\s+", " ", name).strip(" .:-")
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


def ingest_syllabi_directory(raw_dir: Path, parsed_dir: Path) -> list[ParsedSyllabus]:
    """Parse all syllabus files in raw_dir and write normalized JSON files to parsed_dir."""
    parsed_dir.mkdir(parents=True, exist_ok=True)
    all_syllabi: list[ParsedSyllabus] = []
    if not raw_dir.exists():
        return all_syllabi

    for file_path in sorted(raw_dir.rglob("*")):
        if not file_path.is_file() or file_path.suffix.lower() not in {".pdf", ".txt", ".md"}:
            continue
        text = read_syllabus_text(file_path)
        parsed_list = parse_syllabus_text(text, file_path.name)
        for syl in parsed_list:
            out_file = parsed_dir / f"{syl.course_slug}.json"
            out_file.write_text(json.dumps(syl.to_dict(), indent=2), encoding="utf-8")
            all_syllabi.append(syl)

    return all_syllabi


def load_parsed_syllabi(parsed_dir: Path) -> dict[str, ParsedSyllabus]:
    """Load all parsed syllabus JSONs keyed by course_slug and course_code."""
    mapping: dict[str, ParsedSyllabus] = {}
    if not parsed_dir.exists():
        return mapping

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
        mapping[syl.course_slug] = syl
        if syl.course_code:
            mapping[syl.course_code.upper()] = syl
    return mapping

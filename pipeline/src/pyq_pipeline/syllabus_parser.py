"""Parse single-course or multi-course university syllabus files into structured units and topics."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .metadata import (
    _are_similar_for_merge,
    clean_subject_fragment,
    is_placeholder_subject,
    normalize_subject_slug,
)
from .naming import resolve_department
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
    program: str = ""
    program_slug: str = ""
    department: str = ""
    dept_slug: str = ""

    def to_dict(self) -> dict:
        data = {
            "course_slug": self.course_slug,
            "course_code": self.course_code,
            "course_name": self.course_name,
            "source_file": self.source_file,
            "units": [u.to_dict() for u in self.units],
        }
        if self.program:
            data["program"] = self.program
        if self.program_slug:
            data["program_slug"] = self.program_slug
        if self.department:
            data["department"] = self.department
        if self.dept_slug:
            data["dept_slug"] = self.dept_slug
        return data


_PROGRAM_LABELS = {
    "be": "B. E",
    "mtech": "M. TECH",
    "mba": "MBA",
    "mba-int": "MBA(INTEGRATED)",
    "mca": "MCA",
    "rbu-mba": "RBU MBA",
    "rbu-mca": "RBU MCA",
    "bca": "BCA",
    "bba": "BBA",
}

_SYLLABUS_DEPT_LABELS = {
    "cse": "CSE",
    "ecs": "ECS",
    "ece": "ECE",
    "ee": "EE",
    "ce": "CE",
    "me": "ME",
    "rai": "RAI",
    "fy": "First Year",
    "common": "Common",
    "legacy-it": "Legacy",
    "legacy-ind": "Legacy",
    "legacy-ent": "Legacy",
    "legacy-edt": "Legacy",
    "legacy-biomed": "Legacy",
    "gen": "General",
    "vlsi": "VLSI Design",
    "evt": "Electric Vehicle Tech",
    "aiml": "AIML",
}


def resolve_syllabus_origin(
    file_path: Path | None = None,
    raw_root: Path | None = None,
    *,
    source_name: str = "",
    course_code: str | None = None,
) -> tuple[str, str, str, str]:
    """Resolve `(program, program_slug, department_label, dept_slug)` for a syllabus file/entry."""
    if file_path is not None and raw_root is not None:
        try:
            rel_parts = file_path.resolve().relative_to(raw_root.resolve()).parts[:-1]
            if len(rel_parts) >= 2:
                prog_slug = rel_parts[0].lower()
                dept_slug = rel_parts[1].lower()
                prog = _PROGRAM_LABELS.get(prog_slug, prog_slug.upper())
                if prog_slug == "mtech" and dept_slug == "rai":
                    dept_label = "Robotics & Automation"
                else:
                    dept_label = _SYLLABUS_DEPT_LABELS.get(dept_slug, dept_slug.upper())
                return prog, prog_slug, dept_label, dept_slug
        except ValueError:
            pass

    name = (source_name or (file_path.name if file_path else "")).upper()
    code_up = (course_code or "").upper()

    if "M.TECH" in name or "M-TECH" in name or "M.-TECH" in name:
        if "VLSI" in name:
            return "M. TECH", "mtech", "VLSI Design", "vlsi"
        if "ELECTRICAL-VEHICLE" in name or "ELECTRIC-VEHICLE" in name:
            return "M. TECH", "mtech", "Electric Vehicle Tech", "evt"
        if "ROBOTICS" in name or "AUTO" in name:
            return "M. TECH", "mtech", "Robotics & Automation", "rai"
        return "M. TECH", "mtech", "General", "gen"
    if "BCA" in name:
        return "BCA", "bca", "General", "gen"
    if "BBA" in name:
        return "BBA", "bba", "General", "gen"
    if "MCAAIML" in name or "RBU-MCA" in name:
        return "MCA", "mca", "General", "gen"
    if "MBA" in name:
        return "MBA", "mba", "General", "gen"

    if "BIOMEDICAL" in name:
        return "B. E", "be", "Legacy", "legacy-biomed"
    if "IT-TEACHING" in name or name.startswith("IT_"):
        return "B. E", "be", "Legacy", "legacy-it"
    if "FIRST YEAR" in name or "FIRST-YEAR" in name:
        return "B. E", "be", "First Year", "fy"
    if "RAI-" in name or "ROBOTICS-AI" in name:
        return "B. E", "be", "RAI", "rai"
    if "ECS" in name:
        return "B. E", "be", "ECS", "ecs"
    if "ECE" in name or name.startswith("EC_") or "EC-" in name:
        return "B. E", "be", "ECE", "ece"
    if "ELECTRICAL" in name:
        return "B. E", "be", "EE", "ee"
    if any(k in name for k in ("CIVIL", "NEP-III-YEAR", "RCOEM-VII-VIII")):
        return "B. E", "be", "CE", "ce"
    if any(k in name for k in ("MECHANICAL", "MECH-", "AICTE-SCHEME", "NEP-SCHEME")):
        return "B. E", "be", "ME", "me"
    if any(k in name for k in ("CSE", "AIML", "AIDS", "CYBER", "ARTIFICIAL-INTELLIGENCE", "NON-NEP")):
        return "B. E", "be", "CSE", "cse"

    # Fallback: infer from course code when generic filename provides no cue
    if code_up:
        dept = resolve_department("be", "OPEN ELECTIV All BRANCHES", code_up)
        if dept.slug != "common":
            return "B. E", "be", dept.ui_label, dept.slug
    return "", "", "", ""


def _clean_extracted_text(text: str) -> str:
    text = _ZERO_WIDTH_RE.sub("", text).replace("\u00a0", " ")
    return text


def read_syllabus_text(path: Path, ocr_if_scanned: bool = False) -> str:
    """Read plain text from PDF, Markdown, or TXT syllabus files (with optional OCR fallback)."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pymupdf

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
    name = clean_subject_fragment(name)
    return name


_STOPWORDS = frozenset({"and", "or", "of", "for", "to", "in", "the", "with", "on", "a", "an", "using"})


def slugs_compatible(slug_a: str, slug_b: str) -> bool:
    """Return True if two normalized subject slugs refer to the same subject rather than unrelated electives."""
    if not slug_a or not slug_b:
        return True
    if _are_similar_for_merge(slug_a, slug_b):
        return True
    toks_a = {t for t in slug_a.split("-") if t and t not in _STOPWORDS}
    toks_b = {t for t in slug_b.split("-") if t and t not in _STOPWORDS}
    return bool(toks_a and toks_b and (toks_a & toks_b))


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


def _extend_wrapped_title(name: str, chunk: str) -> str:
    if not name or not re.search(r"(?:&|,|\b(?:and|of|for|to|in|with))\s*$", name, re.IGNORECASE):
        return name
    lines = chunk.splitlines()
    for idx, line in enumerate(lines[:3]):
        if name.strip().lower() in line.strip().lower() and idx + 1 < len(lines):
            nxt = lines[idx + 1].strip()
            if (
                nxt
                and not _UNIT_HEADER_RE.match("\n" + nxt)
                and not re.match(r"^(?:L\s*:|Total\s*Credits|SYLLABUS|Course\s*(?:Code|Title|Outcomes?|Objectives?)|T\s*:|P\s*:)", nxt, re.I)
                and len(nxt) <= 70
            ):
                return f"{name.rstrip()} {nxt}"
    return name


def parse_syllabus_text(text: str, source_name: str) -> list[ParsedSyllabus]:
    """Parse one raw text blob into one or multiple ParsedSyllabus objects."""
    text = _clean_extracted_text(text)
    header_matches = list(_COURSE_HEADER_RE.finditer(text))
    slices: list[tuple[str | None, str, str]] = []

    if len(header_matches) >= 2:
        for idx, m in enumerate(header_matches):
            code = (m.group(1) or m.group(3) or "").strip().upper() or None
            name = _extend_wrapped_title((m.group(2) or m.group(4) or "").strip(), text[m.start() : m.start() + 400])
            start = m.start()
            end = header_matches[idx + 1].start() if idx + 1 < len(header_matches) else len(text)
            chunk = text[start:end]
            if _UNIT_HEADER_RE.search(chunk):
                cleaned_hdr = _clean_course_name(name, code)
                if not cleaned_hdr or is_placeholder_subject(cleaned_hdr, code):
                    for line in chunk.splitlines()[1:8]:
                        line_c = _clean_course_name(line.strip(), code)
                        if (
                            line_c
                            and not _UNIT_HEADER_RE.match("\n" + line.strip())
                            and not re.match(r"^(?:L\s*:|T\s*:|P\s*:|Total\s*Credits|SYLLABUS|Course\s*(?:Code|Outcomes?|Objectives?))", line.strip(), re.I)
                            and not is_placeholder_subject(line_c, code)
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
            raw_hdr = _extend_wrapped_title(m0.group(2) or m0.group(4) or "", text[m0.start() : m0.start() + 400])
            candidate_name = _clean_course_name(raw_hdr, code)
            if candidate_name and not is_placeholder_subject(candidate_name, code):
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

    for old_json in parsed_dir.rglob("*.json"):
        old_json.unlink()

    all_syllabi: list[ParsedSyllabus] = []
    for file_path in source_files:
        text = read_syllabus_text(file_path, ocr_if_scanned=ocr_scanned)
        parsed_list = parse_syllabus_text(text, file_path.name)
        for syl in parsed_list:
            prog, prog_slug, dept_label, dept_slug = resolve_syllabus_origin(
                file_path=file_path,
                raw_root=raw_dir,
                source_name=syl.source_file,
                course_code=syl.course_code,
            )
            syl.program = prog
            syl.program_slug = prog_slug
            syl.department = dept_label
            syl.dept_slug = dept_slug

            src_hash = hashlib.sha1(
                f"{prog_slug}/{dept_slug}/{syl.source_file}:{syl.course_code}:{syl.course_slug}".encode("utf-8")
            ).hexdigest()[:6]
            code_part = f"{syl.course_code.lower()}__" if syl.course_code else ""
            target_dir = (parsed_dir / prog_slug / dept_slug) if (prog_slug and dept_slug) else parsed_dir
            target_dir.mkdir(parents=True, exist_ok=True)
            out_file = target_dir / f"{code_part}{syl.course_slug}__{src_hash}.json"
            out_file.write_text(json.dumps(syl.to_dict(), indent=2), encoding="utf-8")
            all_syllabi.append(syl)

    return all_syllabi


def load_parsed_syllabi(parsed_dir: Path) -> dict[str, ParsedSyllabus]:
    """Load parsed syllabus JSONs keyed globally and by `(program_slug, dept_slug, code/slug)`."""
    mapping: dict[str, ParsedSyllabus] = {}
    if not parsed_dir.exists():
        return mapping

    def put_best(key: str, syl: ParsedSyllabus) -> None:
        existing = mapping.get(key)
        if existing is None:
            mapping[key] = syl
            return
        new_valid = not is_placeholder_subject(syl.course_name, syl.course_code)
        old_valid = not is_placeholder_subject(existing.course_name, existing.course_code)
        if new_valid and not old_valid:
            mapping[key] = syl
        elif new_valid == old_valid and len(syl.units) > len(existing.units):
            mapping[key] = syl

    for json_file in sorted(parsed_dir.rglob("*.json")):
        data = json.loads(json_file.read_text(encoding="utf-8"))
        units = [SyllabusUnit(**u) for u in data.get("units", [])]
        prog = data.get("program", "")
        prog_slug = data.get("program_slug", "")
        dept_label = data.get("department", "")
        dept_slug = data.get("dept_slug", "")
        if not (prog_slug and dept_slug):
            rel = json_file.relative_to(parsed_dir).parts
            if len(rel) >= 3:
                prog_slug = rel[0].lower()
                dept_slug = rel[1].lower()
                prog = prog or _PROGRAM_LABELS.get(prog_slug, prog_slug.upper())
                dept_label = dept_label or _SYLLABUS_DEPT_LABELS.get(dept_slug, dept_slug.upper())
            else:
                prog, prog_slug, dept_label, dept_slug = resolve_syllabus_origin(
                    source_name=data.get("source_file", json_file.name),
                    course_code=data.get("course_code"),
                )
        syl = ParsedSyllabus(
            course_slug=data["course_slug"],
            course_code=data.get("course_code"),
            course_name=data["course_name"],
            source_file=data.get("source_file", json_file.name),
            units=units,
            program=prog,
            program_slug=prog_slug,
            department=dept_label,
            dept_slug=dept_slug,
        )
        put_best(syl.course_slug, syl)
        if prog_slug:
            put_best(f"{prog_slug}::{syl.course_slug}", syl)
            if dept_slug:
                put_best(f"{prog_slug}::{dept_slug}::{syl.course_slug}", syl)
        if syl.course_code:
            code_up = syl.course_code.upper()
            put_best(code_up, syl)
            if prog_slug:
                put_best(f"{prog_slug}::{code_up}", syl)
                if dept_slug:
                    put_best(f"{prog_slug}::{dept_slug}::{code_up}", syl)
    return mapping


def lookup_syllabus(
    syllabi_map: dict[str, ParsedSyllabus],
    *,
    program_slug: str = "",
    dept_slug: str = "",
    course_codes: list[str] | tuple[str, ...] = (),
    subject_slug: str = "",
) -> ParsedSyllabus | None:
    """Resolve the best matching syllabus preferring `(program_slug, dept_slug)` before global keys."""
    p = (program_slug or "").lower().strip()
    d = (dept_slug or "").lower().strip()
    s = (subject_slug or "").strip()
    subj_is_placeholder = not s or is_placeholder_subject(s.replace("-", " "))

    if s and not subj_is_placeholder:
        for key in (
            f"{p}::{d}::{s}" if (p and d) else "",
            f"{p}::{s}" if p else "",
            s,
        ):
            if key and key in syllabi_map:
                hit = syllabi_map[key]
                if not is_placeholder_subject(hit.course_name, hit.course_code):
                    return hit

    placeholder_fallback: ParsedSyllabus | None = None
    for raw_code in course_codes:
        c = (raw_code or "").upper().strip()
        if not c:
            continue
        for key in (
            f"{p}::{d}::{c}" if (p and d) else "",
            f"{p}::{c}" if p else "",
            c,
        ):
            if key and key in syllabi_map:
                hit = syllabi_map[key]
                hit_placeholder = is_placeholder_subject(hit.course_name, hit.course_code)
                if not hit_placeholder:
                    if subj_is_placeholder or slugs_compatible(s, hit.course_slug):
                        return hit
                elif "MDM" not in (hit.course_name or "").upper() and placeholder_fallback is None:
                    placeholder_fallback = hit
    return placeholder_fallback

"""Extract normalized paper metadata by combining FTP paths and Page-1 OCR headers."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .ftp_crawler import NormalizedPathInfo

_ROMAN_MAP = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
}

_ORDINAL_MAP = {
    "FIRST": 1,
    "1ST": 1,
    "SECOND": 2,
    "2ND": 2,
    "THIRD": 3,
    "3RD": 3,
    "FOURTH": 4,
    "4TH": 4,
    "FIFTH": 5,
    "5TH": 5,
    "SIXTH": 6,
    "6TH": 6,
    "SEVENTH": 7,
    "7TH": 7,
    "EIGHTH": 8,
    "8TH": 8,
}

_COURSE_CODE_RE = re.compile(
    r"\b(?:Course\s*Code|Sub(?:ject)?\s*Code|Code)\s*[:\-]?\s*([A-Z0-9]{2,6}[- ]?[A-Z0-9]{2,6})\b"
    r"|\b((?:\d{2})?[A-Z]{2,5}[-]?\d{3,4}[A-Z]?)\b",
    re.IGNORECASE,
)
_FALSE_CODE_PREFIXES = ("PAGE", "MAX", "TIME", "ROLL", "SEAT", "YEAR", "PART", "UNIT", "NOTE", "FIG", "QNO", "SET", "ISO")

_SEM_HEADER_RE = re.compile(
    r"\b(?:(I{1,3}|IV|VI{0,3}|IX|X)\s+SEM(?:ESTER)?|SEM(?:ESTER)?\s*[-:]?\s*(I{1,3}|IV|VI{0,3}|IX|X|\d{1,2})"
    r"|(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|\d+(?:ST|ND|RD|TH))\s+SEM(?:ESTER)?)\b",
    re.IGNORECASE,
)

_MAX_MARKS_RE = re.compile(
    r"\b(?:Max(?:imum)?\.?\s*Marks|Total\s*Marks|M\.?\s*M\.?)\s*[:\-]?\s*(\d{2,3})\b",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    r"\bTime\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:Hrs?|Hours?|Minutes?))\b",
    re.IGNORECASE,
)
_YEAR_IN_TEXT_RE = re.compile(r"\b(SUMMER|WINTER)\s*[-/]?\s*(20\d{2})\b", re.IGNORECASE)


@dataclass
class PaperMetadata:
    """Merged metadata record for one PYQ PDF."""

    paper_id: str
    ftp_path: str
    program: str
    program_slug: str
    branch: str
    course_id: str
    course_code: str | None
    course_name: str
    semester: int | None
    exam_type: str
    session: str
    year: int | None
    max_marks: int | None
    duration: str | None
    release_tag: str
    release_asset_name: str

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_subject_slug(name: str) -> str:
    """Normalize a subject name into a stable slug so legacy and new schemes unify cleanly."""
    cleaned = name.upper()
    cleaned = re.sub(r"\b(?:PAPER|SUB|CODE|NEW|OLD|CBCS|RBU|TH|PR)\b", " ", cleaned)
    cleaned = re.sub(r"[^A-Z0-9]+", "-", cleaned).strip("-").lower()
    return cleaned or "unknown-course"


def _extract_course_code(header_text: str) -> str | None:
    for m in _COURSE_CODE_RE.finditer(header_text):
        raw = (m.group(1) or m.group(2) or "").upper().replace(" ", "")
        if not raw or len(raw) < 4:
            continue
        if any(raw.startswith(p) for p in _FALSE_CODE_PREFIXES):
            continue
        if re.fullmatch(r"\d+", raw):
            continue
        return raw
    return None


def _extract_semester(header_text: str) -> int | None:
    m = _SEM_HEADER_RE.search(header_text)
    if not m:
        return None
    token = (m.group(1) or m.group(2) or m.group(3) or "").upper()
    if token.isdigit():
        val = int(token)
        return val if 1 <= val <= 10 else None
    if token in _ROMAN_MAP:
        return _ROMAN_MAP[token]
    return _ORDINAL_MAP.get(token)


def extract_paper_metadata(path_info: NormalizedPathInfo, page_texts: list[str]) -> PaperMetadata:
    """Merge FTP path cues with Page-1 OCR header signals."""
    first_page = page_texts[0] if page_texts else ""
    header = first_page[:2200]

    course_code = _extract_course_code(header)
    semester = path_info.semester_hint or _extract_semester(header)

    max_marks: int | None = None
    m_marks = _MAX_MARKS_RE.search(header)
    if m_marks:
        val = int(m_marks.group(1))
        if 10 <= val <= 300:
            max_marks = val

    duration: str | None = None
    m_dur = _DURATION_RE.search(header)
    if m_dur:
        duration = re.sub(r"\s+", " ", m_dur.group(1)).strip()

    session = path_info.session
    year = path_info.year
    if year is None or session == "Unknown":
        m_yt = _YEAR_IN_TEXT_RE.search(header)
        if m_yt:
            if session == "Unknown":
                session = m_yt.group(1).capitalize()
            if year is None:
                year = int(m_yt.group(2))

    exam_type = path_info.exam_type
    if exam_type == "Unknown":
        if re.search(r"\bMAKE\s*-?\s*UP\b", header, re.IGNORECASE):
            exam_type = "Make-Up"
        elif re.search(r"\bMID\s*-?\s*SEM\b", header, re.IGNORECASE):
            exam_type = "Mid-Sem"
        elif re.search(r"\bEND\s*-?\s*SEM\b|\bREGULAR\b", header, re.IGNORECASE):
            exam_type = "Regular"

    course_name = path_info.subject_guess.title()
    # Keep acronym words uppercase for readability (e.g., AI, DBMS, OS, VLSI)
    course_name = re.sub(
        r"\b(Ai|Ml|Dbms|Os|Cn|Toc|Vlsi|Iot|Dsa|Oop|Oops|Sql|Java|Cad|Cam|Fem)\b",
        lambda m: m.group(1).upper(),
        course_name,
    )

    subject_slug = normalize_subject_slug(path_info.subject_guess)
    course_id = f"{path_info.program_slug}__{subject_slug}"

    return PaperMetadata(
        paper_id=path_info.paper_id,
        ftp_path=path_info.ftp_path,
        program=path_info.program,
        program_slug=path_info.program_slug,
        branch=path_info.branch,
        course_id=course_id,
        course_code=course_code,
        course_name=course_name,
        semester=semester,
        exam_type=exam_type,
        session=session,
        year=year,
        max_marks=max_marks,
        duration=duration,
        release_tag=path_info.release_tag,
        release_asset_name=path_info.release_asset_name,
    )

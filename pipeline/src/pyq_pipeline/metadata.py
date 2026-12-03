"""Extract normalized paper metadata by combining FTP paths and Page-1 OCR headers."""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .ftp_crawler import NormalizedPathInfo
from .naming import build_structured_asset_name, resolve_department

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
    r"\b(?:Course\s*Code|Sub(?:ject)?\s*Code|Code)\s*[:\-]?\s*([A-Z0-9]{2,6}(?:[- ]?[A-Z0-9]{2,6})*)\b",
    re.IGNORECASE,
)
# Only match strict uppercase code tokens outside explicit "Course Code:" headers
# (prevents English words like "of 1000", "by 500", "IS 100", "rated 500" matching as codes).
_STRICT_INLINE_CODE_RE = re.compile(
    r"\b((?:\d{2}[A-Z]{2}\d{2}[A-Z]{2}\d{3,4}[A-Z]?)|(?:[A-Z]{2,5}[-]?\d{3,4}[A-Z]?)|(?:[A-Z]{2,4}[TMPH]\s+\d{3,4}[A-Z]?))\b"
)
_FALSE_CODE_PREFIXES = frozenset({
    "PAGE", "MAX", "TIME", "ROLL", "SEAT", "YEAR", "PART", "UNIT", "NOTE", "FIG", "QNO",
    "SET", "ISO", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "SEPT",
    "OCT", "NOV", "DEC", "FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH",
    "EIGHTH", "SEM", "SUB", "SUBJECT", "COURSE", "RS", "MS", "RBU", "RCOEM", "NAGPUR",
    "IS", "NO", "TO", "IN", "OF", "ON", "AT", "BY", "IF", "OR", "AS", "SO", "UP", "CO",
    "LO", "PO", "MM", "HR", "OVER", "UNDER", "RATE", "RATED", "HAS", "BEEN", "LR", "IO",
})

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
_NUMERIC_NAME_RE = re.compile(r"^\d+[A-Za-z\-]*$")
_SKIP_HEADER_LINE_RE = re.compile(
    r"^(?:Course\s*Code|Sub(?:ject)?\s*Code|Time\s*[:\[]|\[?\s*Max\.?\s*Marks|Total\s*Marks|"
    r"\(?\s*(?:CBCS|AICTE|NEP|New|Old|Revised|Autonomous|Self\s+Financed|University\s+Grant)[^)]*\)?$|"
    r"RAMDEOBABA\s+UNIVERSITY|SHRI\s+RAMDEOBABA|(?:School|Department)\s+of\b|"
    r"Instructions\s+to|\(1\)\s+All\s+questions|"
    r"(?:Open\s+|Programme?\s+|Program\s+|Department\s+|Core\s+|Group\s+)?Elective\s*[-–:\s]*(?:[IVX\d]+)?$|"
    r"Paper\s*[-–:\s]*[IVX\d]+$|[A-Z]{2,6}/[A-Z]{2,4}\s*[-–]\s*\d+|"
    r"\*+\s*[-–]?\s*\d+)",
    re.IGNORECASE,
)
_PAPER_CODE_BANNER_RE = re.compile(
    r"^(?:Course\s*Code|NRT|GTHS|JSRK|KT|KN|AR|BT|ME|CS|EC|EE|CE|IT|IN|EN|BM|EVFU|KVLU|MXNW|GJHI|JXKW|IRJQ|MQNR|KOLP|JVRP|BACR|GSAK|MKMP)\b.*/",
    re.IGNORECASE,
)
_ELECTIVE_PREFIX_RE = re.compile(
    r"^(?:\(?\s*(?:Group|Programme?|Program|Open|Core|Department)\s+Elective(?:\s*[-–:]\s*[IVX\d]+)?\s*\)?|"
    r"\(?\s*Elective\s*[-–:]\s*[IVX\d]+\s*\)?)\s*",
    re.IGNORECASE,
)
_ACRONYMS_RE = re.compile(
    r"\b(Ai|Ml|Dbms|Os|Cn|Toc|Vlsi|Cmos|Iot|Dsa|Oop|Oops|Sql|Java|Cad|Cam|Fem|Ic|Rcc|Gis|Mems|Rf|Dsp|Hdl|Ev|Pcb|Mdm|Rtos|Hvdc|Bfs|Hr)\b"
)
_ROMAN_SUFFIX_RE = re.compile(r"\b(Ii|Iii|Iv|Vi|Vii|Viii)\b")
_TITLE_TYPO_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bComplier\b", re.IGNORECASE), "Compiler"),
    (re.compile(r"\bMathamatics\b|\bMatheatics\b|\bMathematic\b", re.IGNORECASE), "Mathematics"),
    (re.compile(r"\bAdvaced\b", re.IGNORECASE), "Advanced"),
    (re.compile(r"\bLitrature\b", re.IGNORECASE), "Literature"),
    (re.compile(r"\bIntetrnational\b", re.IGNORECASE), "International"),
    (re.compile(r"\bIntenet\b", re.IGNORECASE), "Internet"),
    (re.compile(r"\bParellel\b", re.IGNORECASE), "Parallel"),
    (re.compile(r"\bProcessinng\b", re.IGNORECASE), "Processing"),
    (re.compile(r"\bTechnolohies\b", re.IGNORECASE), "Technologies"),
    (re.compile(r"\bDatamining\b", re.IGNORECASE), "Data Mining"),
    (re.compile(r"\bDataware\s+Housing\b|\bData\s+Warehouseing\b", re.IGNORECASE), "Data Warehousing"),
    (re.compile(r"\bMarkting\b", re.IGNORECASE), "Marketing"),
    (re.compile(r"\bEnginers\b", re.IGNORECASE), "Engines"),
    (re.compile(r"\bPetterns\b", re.IGNORECASE), "Patterns"),
    (re.compile(r"\bPettern\b", re.IGNORECASE), "Pattern"),
    (re.compile(r"\bMicrocontoller\b", re.IGNORECASE), "Microcontroller"),
    (re.compile(r"\bCmosvlsidesign\b", re.IGNORECASE), "CMOS VLSI Design"),
    (re.compile(r"\bOper\s+System\b", re.IGNORECASE), "Operating Systems"),
    (re.compile(r"\bIntro\s+To\b", re.IGNORECASE), "Introduction To"),
    (re.compile(r"\bDagital\b", re.IGNORECASE), "Digital"),
    (re.compile(r"\bEnviornmental\b", re.IGNORECASE), "Environmental"),
    (re.compile(r"\bElecrtonics\b", re.IGNORECASE), "Electronics"),
    (re.compile(r"\bElectromegnetics\b", re.IGNORECASE), "Electromagnetics"),
    (re.compile(r"\bDevelpoments\b", re.IGNORECASE), "Developments"),
    (re.compile(r"\bHydroulic\b", re.IGNORECASE), "Hydraulic"),
    (re.compile(r"\bOutomation\b", re.IGNORECASE), "Automation"),
    (re.compile(r"\bCommunicatrion\b", re.IGNORECASE), "Communication"),
    (re.compile(r"\bEngg\.?(?=\s)", re.IGNORECASE), "Engineering"),
    (re.compile(r"\bLeraning\b", re.IGNORECASE), "Learning"),
)
_GENERIC_FOLDER_RE = re.compile(
    r"^(?:B\.?\s*E\.?|M\.?\s*TECH|M\.?\s*B\.?\s*A|M\.?\s*C\.?\s*A|B\.?\s*C\.?\s*A|B\.?\s*B\.?\s*A|"
    r"RBU\s+M[BC]A|MBA(?:\s*\(?\s*INTEGRATED\s*\)?)?|REGULAR|MAKE\s*-?\s*UP|GENERAL|FIRST\s+YEAR|UNKNOWN|"
    r"CSE|ECS|ECE|EE|CE|ME|RAI|AIML|AIDS|IT|IND|ENT|EDT|BIOMEDICAL|STRUCTURAL|GEOTECHNICAL|ENVIRONMENTAL|"
    r"(?:COMPUTER|ELECTRICAL|ELECTRONICS|MECHANICAL|CIVIL|INDUSTRIAL|ROBOTICS|POWER)\b.*|"
    r"(?:SUMMER|WINTER)(?:\s*[-_]?\s*\d{2,4})?|"
    r".*(?:\b(?:SEM|SEMESTER|YEAR|ENGG|ENGINEERING|BRANCHES|ELECTIVE|HONORS|MINORS|DISCIPLINARY)\b).*)$",
    re.IGNORECASE,
)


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
    raw_branch: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def load_page_texts_map(texts_dir: Path) -> dict[str, list[str]]:
    """Load all cached per-paper page texts keyed by paper_id from state/texts/*.jsonl.gz."""
    cache: dict[str, list[str]] = {}
    if not texts_dir.exists():
        return cache
    for gz_path in sorted(texts_dir.glob("*.jsonl.gz")):
        with gzip.open(gz_path, "rt", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                obj = json.loads(stripped)
                cache[obj["paper_id"]] = obj.get("page_texts", [])
    return cache


def clean_subject_fragment(raw_name: str) -> str:
    """Strip FTP exam-packet prefixes/suffixes, copy markers, leading codes, and common OCR typos."""
    s = re.sub(r"\s+", " ", (raw_name or "").replace("_", " ").replace("|", " ")).strip()
    if not s:
        return ""

    # Iteratively strip copy markers, -Ok / -Protected tails, trailing paper serials (-M-1572 / -1533), and set tags
    while True:
        prev = s
        s = re.sub(r"(?:\s*[-–]\s*copy(?:\s*\(\d+\))?)+$", "", s, flags=re.IGNORECASE).strip()
        s = re.sub(r"\s*\(\d+\)$", "", s).strip()
        s = re.sub(r"(?:\s*[-–]?\s*\bM)?\s*[-–]\s*\d{3,4}$", "", s).strip()
        s = re.sub(r"(?:[\s\-–]+(?:\b(?:ok|protected)\b))+$", "", s, flags=re.IGNORECASE).strip()
        s = re.sub(r"\s*[-–]?\s*\bSet\s*[-–]?\s*[A-Z]\b$", "", s, flags=re.IGNORECASE).strip()
        s = s.strip(" .,:;-–")
        if s == prev:
            break

    # Strip Set-A / Set-B / shard prefixes & leading course codes embedded in filename stems
    while True:
        prev = s
        s = re.sub(r"^[\"'‘’“”„«»—–~]+\s*(?:I+\s+)?", "", s).strip()
        s = re.sub(r"^(?:I|II|III)\s+(?=[A-Za-z]{4,})", "", s).strip()
        s = re.sub(
            r"^(?:\d{1,2}(?:\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*)?\s*[-– ]*)?"
            r"(?:Set\s*[-– ]?[A-Z]\b|Seta\b|Setb\b)\s*[-–: ]*",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        s = re.sub(r"^\d{1,2}[A-Za-z]?[- ](?:A|B)\s+(?=[A-Z]{2,5}[- ]?\d{2,4})", "", s, flags=re.IGNORECASE).strip()
        s = re.sub(r"^(?:A|B)\s+(?=[A-Z]{2,5}[- ]?\d{2,4})", "", s, flags=re.IGNORECASE).strip()
        s = re.sub(r"^\d{1,2}-\s*Bc\s+", "", s, flags=re.IGNORECASE).strip()
        s = re.sub(
            r"^(?:(?:\d{2}[A-Z]{2}\d{2}[A-Z]{2}\d{4})|\d{0,2}-?[A-Z]{2,5}[- ]?\d{3,4}(?:-\d{1,2})?)\s+"
            r"(?:(?=[A-Za-z0-9]))",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        s = s.strip(" .,:;-–")
        if s == prev:
            break

    # Fix known OCR/filename typos and normalize trailing time/marks/connectors
    for pat, repl in _TITLE_TYPO_FIXES:
        s = pat.sub(repl, s)
    s = re.sub(r"(?<=[A-Za-z]{4})\.(?=\s+[A-Za-z])", "", s)
    s = re.sub(
        r"\s*\b(?:Time|Lime)[’'':;\-]*\s*\d+(?:\.\d+)?\s*(?:Hrs?|Hours?|Minutes?).*$",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(r"\s*[\{\[\(]?\s*Max\.?\s*Marks.*$", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"[\s,&:\-.}\])]+$", "", s).strip()
    s = re.sub(r"^[\s.,;:\-\"'‘’“”|]+", "", s).strip()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_placeholder_subject(name: str, course_code: str | None = None) -> bool:
    """Return True if a candidate title is numeric, semester/scheme-only, generic, or code-only."""
    raw = re.sub(r"\s+", " ", (name or "").replace("_", " ").replace("|", " ")).strip()
    if not raw or sum(ch.isalpha() for ch in raw) < 2:
        return True

    upper = raw.upper()
    code_up = re.sub(r"[^A-Z0-9]", "", (course_code or "").upper())
    raw_compact = re.sub(r"[^A-Z0-9]", "", upper)
    if code_up and raw_compact == code_up:
        return True
    if _NUMERIC_NAME_RE.fullmatch(raw_compact):
        return True
    if re.fullmatch(r"SCAN[\s_-]*\d+(?:[\s_-]*\d+)*", upper):
        return True
    if re.fullmatch(r"(?:\d{2}[A-Z]{2}\d{2}[A-Z]{2}\d{4}(?:-\d+)?|[A-Z]{2,5}[- ]?\d{2,4}(?:-\d{1,2})?)", upper):
        return True
    if re.match(
        r"^(?:COURSE(?:\s+(?:TITLE|NAME|OBJECTIVES?|OUTCOMES?))?|CREDITS?|SYLLABUS|SUBJECT|"
        r"ADVANCED|APPLIED|BASIC|BASICS|FUNDAMENTALS|INTRODUCTION|PRINCIPLES|CONCEPTS|MODERN|DIGITAL|"
        r"\(?\s*MDM\s+COURSE\s*\)?|OPEN\s+ELECTIVE(?:\s*[-:]\s*[IVX\d]+)?|ELECTIVE(?:\s*[-:]\s*[IVX\d]+)?)$",
        upper,
    ):
        return True

    # Detect semester/degree/scheme/schedule placeholders ("A13920202 Mba -Int Sem-VIII", "M2792020 Sem-VI Open Elective")
    if re.search(r"\b(?:SEM(?:EST(?:ER|EER|R)|ISTER)?|[AM]\d{6,9})\b", upper):
        remainder = re.sub(
            r"\b(?:[A-Z]{1,3}\d{4,}|M\.?\s*TECH|B\.?\s*E\.?|B\.?\s*TECH|MBA(?:\s*-?\s*INT(?:EG(?:RATED)?)?)?|"
            r"MCA|BCA|BBA|BE|DEPT|DEPARTMENT|CBCS|OPEN|ELECTIVE|MECH|MECHANICAL|CIVIL|CSE|ENT|EDT|IND|"
            r"FIRST|SECOND|THIRD|THIRDE|FOURTH|FOUTH|FIFTH|SIXTH|SEVENTH|EIGHT|EIGHTH|"
            r"\d+(?:ST|ND|RD|TH)|[IVX]{1,4}|SEM(?:EST(?:ER|EER|R)|ISTER)?|RS|MS|SCHEME|\d{2,5})\b",
            " ",
            upper,
        )
        if not re.search(r"[A-Z]{3,}", remainder):
            return True

    # Year/scheme leftovers after stripping Set-A/Mit310 etc. ("2020-21-B", "Mbaint S2021 B")
    stripped = clean_subject_fragment(raw)
    if not stripped or sum(ch.isalpha() for ch in stripped) < 2:
        return True
    rem_scheme = re.sub(
        r"\b(?:[A-Z]{1,3}\d{4,}|MBAINT|INTEG|INT|CBCS|MBA|MTECH|RS|MS|SET|S20\d{2}|20\d{2}|[A-Z]|\d+)\b",
        " ",
        stripped.upper(),
    )
    if not re.search(r"[A-Z]{2,}", rem_scheme):
        return True

    return False


def _is_short_abbreviation_subject(name: str) -> bool:
    cleaned = clean_subject_fragment(name)
    letters = re.sub(r"[^A-Za-z]", "", cleaned)
    return 0 < len(letters) <= 4 and " " not in cleaned.strip()


def _fallback_subject_from_ftp_path(ftp_path: str) -> str | None:
    parts = [p.strip() for p in (ftp_path or "").strip("/").split("/") if p.strip()]
    for seg in reversed(parts[:-1]):
        cand = clean_subject_fragment(seg)
        if not cand or _GENERIC_FOLDER_RE.match(cand) or is_placeholder_subject(cand):
            continue
        return cand
    return None


def _are_similar_for_merge(name_a: str, name_b: str) -> bool:
    slug_a = normalize_subject_slug(name_a).replace("-", "")
    slug_b = normalize_subject_slug(name_b).replace("-", "")
    if not slug_a or not slug_b:
        return False
    if slug_a == slug_b:
        return True
    from difflib import SequenceMatcher

    return SequenceMatcher(None, slug_a, slug_b).ratio() >= 0.85


def normalize_subject_slug(name: str) -> str:
    """Normalize a subject name into a stable slug so legacy and new schemes unify cleanly."""
    cleaned_frag = clean_subject_fragment(name) or name
    cleaned = cleaned_frag.upper().replace("&", " AND ")
    cleaned = re.sub(r"\b(?:PAPER|SUB|CODE|NEW|OLD|CBCS|RBU|TH|PR)\b", " ", cleaned)
    cleaned = re.sub(r"[^A-Z0-9]+", "-", cleaned).strip("-").lower()
    return cleaned or "unknown-course"


def _is_valid_course_code(raw: str) -> bool:
    compact = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    if len(compact) < 4 or len(compact) > 16:
        return False
    if not (any(ch.isdigit() for ch in compact) and any(ch.isalpha() for ch in compact)):
        return False
    if not re.match(r"^(?:\d{2}[A-Z]{2}\d{2}[A-Z]{2}\d{3,4}[A-Z]?|[A-Z]{2,5}\d{2,4}[A-Z]{0,2})$", compact):
        return False
    alpha_prefix = re.match(r"^[A-Z]+", compact)
    if alpha_prefix and alpha_prefix.group(0) in _FALSE_CODE_PREFIXES:
        return False
    return True


def _extract_course_code(header_text: str) -> str | None:
    for regex in (_COURSE_CODE_RE, _STRICT_INLINE_CODE_RE):
        for m in regex.finditer(header_text):
            raw = re.sub(r"\s+", "", m.group(1).upper()).strip("-")
            if _is_valid_course_code(raw):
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


def extract_subject_title_from_header(page_texts: list[str]) -> str | None:
    """Extract subject title from RCOEM/RBU exam header across initial pages."""
    if not page_texts:
        return None

    for page in page_texts[:4]:
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in page[:2800].splitlines() if ln.strip()]
        exam_idx: int | None = None
        end_idx: int | None = None
        parts: list[str] = []

        for idx, line in enumerate(lines[:35]):
            is_time_or_marks = bool(
                re.search(
                    r"^(?:Time\s*[:\-]|[\[\{“\"*]?\s*Max\.?\s*Marks|Instructions\s+to|\(1\)\s+All\s+questions)",
                    line,
                    re.IGNORECASE,
                )
            )
            if is_time_or_marks:
                if exam_idx is not None:
                    # Wait past `Time:` if title sits between `Time:` and `Max. Marks` / `Instructions`
                    has_candidate = any(
                        not _SKIP_HEADER_LINE_RE.match(ln)
                        and not _PAPER_CODE_BANNER_RE.match(ln)
                        and len(ln) >= 3
                        and any(ch.isalpha() for ch in ln)
                        for ln in lines[exam_idx + 1 : idx]
                    )
                    if has_candidate or not re.match(r"^Time\s*[:\-]", line, re.IGNORECASE):
                        end_idx = idx
                        break
                continue
            if re.search(r"\b(?:Exam(?:ination)?|Bachelor\s+of|Master\s+(?:of|in)|M\.?\s*Tech|B\.?\s*E\.?|M\.?\s*B\.?\s*A|M\.?\s*C\.?\s*A)\b", line, re.IGNORECASE):
                exam_idx = idx

        if exam_idx is not None and end_idx is not None and end_idx > exam_idx + 1:
            for line in lines[exam_idx + 1 : end_idx]:
                if (
                    _SKIP_HEADER_LINE_RE.match(line)
                    or _PAPER_CODE_BANNER_RE.match(line)
                    or re.match(r"^Time\s*[:\-]", line, re.IGNORECASE)
                ):
                    continue
                alpha_cnt = sum(ch.isalpha() for ch in line)
                if alpha_cnt >= 3 or re.fullmatch(r"[-–]?\s*(?:I|II|III|IV|V|VI|VII|VIII)", line, re.IGNORECASE):
                    parts.append(line)
            if parts:
                raw_joined = " ".join(parts)
                # Clipped left margin on scanned headers often leaves curly-quote + 1-4 char word stub
                if re.match(r"^[‘’“”|][A-Za-z]{1,4}\b", raw_joined.strip()):
                    return None
                title = re.sub(r"\s*Course\s*Code\s*[:\-].*$", "", raw_joined, flags=re.IGNORECASE).strip()
                title = _ELECTIVE_PREFIX_RE.sub("", title).strip()
                title = clean_subject_fragment(title)
                if title and not is_placeholder_subject(title):
                    return title

        m_course = re.search(r"\bCourse(?:\s*(?:Title|Name))?\s*[:\-]\s*([^\n]{3,80})", page[:2200], re.IGNORECASE)
        if m_course:
            title = _ELECTIVE_PREFIX_RE.sub("", m_course.group(1).strip()).strip()
            title = clean_subject_fragment(title)
            if title and not re.match(r"^Code\b", title, re.IGNORECASE) and not is_placeholder_subject(title):
                return title
    return None


def format_course_title(raw_name: str) -> str:
    """Clean and title-case course name while keeping acronyms and Roman numerals readable."""
    cleaned = clean_subject_fragment(raw_name) or re.sub(r"\s+", " ", raw_name).strip()
    title = cleaned.title()
    title = _ACRONYMS_RE.sub(lambda m: m.group(1).upper(), title)
    title = _ROMAN_SUFFIX_RE.sub(lambda m: m.group(1).upper(), title)
    return title


def _select_header_page(page_texts: list[str]) -> str:
    for page in page_texts[:4]:
        if re.search(r"\b(?:Course\s*Code|Exam(?:ination)?|Max\.?\s*Marks)\b", page[:2200], re.IGNORECASE):
            return page
    return page_texts[0] if page_texts else ""


def resolve_subject_identity(
    raw_subject: str,
    page_texts: list[str],
    *,
    ftp_path: str = "",
    course_code: str | None = None,
    syllabus_titles: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Resolve `(clean_course_name, normalized_slug)` from cleaned filename, OCR headers, syllabi, or folder."""
    candidate = clean_subject_fragment(raw_subject)
    need_override = is_placeholder_subject(raw_subject, course_code) or is_placeholder_subject(candidate, course_code)
    header_title = extract_subject_title_from_header(page_texts)

    if need_override:
        chosen: str | None = header_title
        if not chosen and syllabus_titles and course_code:
            cand_syl = syllabus_titles.get(course_code.upper())
            if cand_syl and not is_placeholder_subject(cand_syl, course_code):
                chosen = cand_syl
        if not chosen and ftp_path:
            chosen = _fallback_subject_from_ftp_path(ftp_path)
        raw_final = chosen or candidate or raw_subject
    elif _is_short_abbreviation_subject(candidate) and header_title and len(header_title) > len(candidate) + 2:
        raw_final = header_title
    else:
        raw_final = candidate or raw_subject

    clean_title = format_course_title(raw_final)
    return clean_title, normalize_subject_slug(raw_final)


def extract_paper_metadata(
    path_info: NormalizedPathInfo,
    page_texts: list[str],
    *,
    existing_records: dict[str, dict] | None = None,
    syllabus_titles: dict[str, str] | None = None,
) -> PaperMetadata:
    """Merge FTP path cues with Page-1..N OCR header signals."""
    header_page = _select_header_page(page_texts)
    header = header_page[:2500]
    combined_head = "\n".join(page_texts[:4])[:6000] if page_texts else ""

    course_code = _extract_course_code(header) or _extract_course_code(combined_head)
    ocr_semester = _extract_semester(header) or _extract_semester(combined_head)
    if "FIRST YEAR" in path_info.branch.upper() and ocr_semester in (1, 2):
        semester = ocr_semester
    else:
        semester = path_info.semester_hint or ocr_semester

    max_marks: int | None = None
    m_marks = _MAX_MARKS_RE.search(header) or _MAX_MARKS_RE.search(combined_head)
    if m_marks:
        val = int(m_marks.group(1))
        if 10 <= val <= 300:
            max_marks = val

    duration: str | None = None
    m_dur = _DURATION_RE.search(header) or _DURATION_RE.search(combined_head)
    if m_dur:
        duration = re.sub(r"\s+", " ", m_dur.group(1)).strip()

    session = path_info.session
    year = path_info.year
    if year is None or session == "Unknown":
        m_yt = _YEAR_IN_TEXT_RE.search(header) or _YEAR_IN_TEXT_RE.search(combined_head)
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

    course_name, subject_slug = resolve_subject_identity(
        path_info.subject_guess,
        page_texts,
        ftp_path=path_info.ftp_path,
        course_code=course_code,
        syllabus_titles=syllabus_titles,
    )
    course_id = f"{path_info.program_slug}__{subject_slug}"
    dept_info = resolve_department(path_info.program_slug, path_info.branch, course_code)

    prelim_meta = {
        "ftp_path": path_info.ftp_path,
        "program_slug": path_info.program_slug,
        "branch": path_info.branch,
        "course_code": course_code,
        "course_name": course_name,
        "semester": semester,
        "exam_type": exam_type,
        "year": year,
        "session": session,
    }
    structured_name = build_structured_asset_name(prelim_meta, existing_records=existing_records)

    return PaperMetadata(
        paper_id=path_info.paper_id,
        ftp_path=path_info.ftp_path,
        program=path_info.program,
        program_slug=path_info.program_slug,
        branch=dept_info.ui_label,
        raw_branch=path_info.branch,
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
        release_asset_name=structured_name,
    )

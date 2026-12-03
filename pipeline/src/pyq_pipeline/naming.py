"""Canonical department taxonomy and structured PDF asset naming."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class DeptInfo:
    """Normalized department identifier for filenames and UI facets."""

    slug: str
    ui_label: str
    is_legacy: bool = False


_BE_CODE_PREFIX_TO_DEPT: tuple[tuple[str, DeptInfo], ...] = (
    # Specific multi-letter / legacy prefixes before shorter prefixes
    ("ECSTH", DeptInfo("ecs", "ECS")),
    ("ECSTM", DeptInfo("ecs", "ECS")),
    ("ECST", DeptInfo("ecs", "ECS")),
    ("CSTM", DeptInfo("cse", "CSE")),
    ("CSTH", DeptInfo("cse", "CSE")),
    ("CATM", DeptInfo("cse", "CSE")),
    ("CATH", DeptInfo("cse", "CSE")),
    ("CCTM", DeptInfo("cse", "CSE")),
    ("CCTH", DeptInfo("cse", "CSE")),
    ("CDTM", DeptInfo("cse", "CSE")),
    ("CDTH", DeptInfo("cse", "CSE")),
    ("CST", DeptInfo("cse", "CSE")),
    ("CAT", DeptInfo("cse", "CSE")),
    ("CCT", DeptInfo("cse", "CSE")),
    ("CDT", DeptInfo("cse", "CSE")),
    ("ECTH", DeptInfo("ece", "ECE")),
    ("ECTM", DeptInfo("ece", "ECE")),
    ("ECT", DeptInfo("ece", "ECE")),
    ("EETH", DeptInfo("ee", "EE")),
    ("EETM", DeptInfo("ee", "EE")),
    ("EET", DeptInfo("ee", "EE")),
    ("CETH", DeptInfo("ce", "CE")),
    ("CETM", DeptInfo("ce", "CE")),
    ("CET", DeptInfo("ce", "CE")),
    ("METH", DeptInfo("me", "ME")),
    ("METM", DeptInfo("me", "ME")),
    ("MET", DeptInfo("me", "ME")),
    ("MCT", DeptInfo("me", "ME")),
    ("ITTM", DeptInfo("legacy-it", "Legacy", is_legacy=True)),
    ("ITTH", DeptInfo("legacy-it", "Legacy", is_legacy=True)),
    ("ITT", DeptInfo("legacy-it", "Legacy", is_legacy=True)),
    ("INTH", DeptInfo("legacy-ind", "Legacy", is_legacy=True)),
    ("INTM", DeptInfo("legacy-ind", "Legacy", is_legacy=True)),
    ("INT", DeptInfo("legacy-ind", "Legacy", is_legacy=True)),
    ("ENTH", DeptInfo("legacy-ent", "Legacy", is_legacy=True)),
    ("ENTM", DeptInfo("legacy-ent", "Legacy", is_legacy=True)),
    ("ENT", DeptInfo("legacy-ent", "Legacy", is_legacy=True)),
    ("EDTH", DeptInfo("legacy-edt", "Legacy", is_legacy=True)),
    ("EDTM", DeptInfo("legacy-edt", "Legacy", is_legacy=True)),
    ("EDT", DeptInfo("legacy-edt", "Legacy", is_legacy=True)),
    ("BMTH", DeptInfo("legacy-biomed", "Legacy", is_legacy=True)),
    ("BMTM", DeptInfo("legacy-biomed", "Legacy", is_legacy=True)),
    ("BMT", DeptInfo("legacy-biomed", "Legacy", is_legacy=True)),
    # RBU 2024/2025 NEP scheme numeric-prefixed codes
    ("24CS01", DeptInfo("cse", "CSE")),
    ("24CS02", DeptInfo("cse", "CSE")),
    ("24CS03", DeptInfo("cse", "CSE")),
    ("24CS04", DeptInfo("cse", "CSE")),
    ("24CS08", DeptInfo("cse", "CSE")),
    ("25CS01", DeptInfo("cse", "CSE")),
    ("24EE05", DeptInfo("ece", "ECE")),
    ("25EE05", DeptInfo("ece", "ECE")),
    ("24EE07", DeptInfo("ee", "EE")),
    ("25EE07", DeptInfo("ee", "EE")),
    ("24ID27", DeptInfo("ee", "EE")),
    ("25ID27", DeptInfo("ee", "EE")),
    ("24SM07", DeptInfo("ee", "EE")),
    ("25SM07", DeptInfo("ee", "EE")),
    ("24ES01", DeptInfo("ce", "CE")),
    ("25ES01", DeptInfo("ce", "CE")),
    ("24ES04", DeptInfo("me", "ME")),
    ("25ES04", DeptInfo("me", "ME")),
    ("24ES03", DeptInfo("rai", "RAI")),
    ("25ES03", DeptInfo("rai", "RAI")),
    ("24EE03", DeptInfo("legacy-biomed", "Legacy", is_legacy=True)),
    ("25EE03", DeptInfo("legacy-biomed", "Legacy", is_legacy=True)),
)

_MTECH_BRANCH_MAP: tuple[tuple[str, DeptInfo], ...] = (
    ("COMPUTER SCIENCE", DeptInfo("cse", "CSE")),
    ("OPEN ELECTIVE -COMPUTER APPLICATION", DeptInfo("cse", "CSE")),
    ("ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING", DeptInfo("aiml", "AIML")),
    ("VLSI", DeptInfo("vlsi", "VLSI Design")),
    ("STRUCTURAL", DeptInfo("struct", "Structural")),
    ("GEOTECHNICAL", DeptInfo("geotech", "Geotechnical")),
    ("POWER ELECTRONICS", DeptInfo("peps", "Power Electronics")),
    ("INDUSTRIAL AUTOMATION AND ROBOTICS", DeptInfo("rai", "Robotics & Automation")),
    ("ROBOTICS", DeptInfo("rai", "Robotics & Automation")),
    ("INDUSTRIAL ENGG", DeptInfo("ind", "Industrial")),
    ("HEAT POWER", DeptInfo("hp", "Heat Power")),
    ("ENVIRONMENTAL", DeptInfo("env", "Environmental")),
    ("CONSTRUCTION MANAGEMENT", DeptInfo("cm", "Construction Mgmt")),
    ("CIVIL", DeptInfo("ce", "Civil")),
    ("ELECTRIC VEHICLE", DeptInfo("evt", "Electric Vehicle Tech")),
    ("ELECTRICAL", DeptInfo("ee", "Electrical")),
    ("OPEN ELECTIVE", DeptInfo("oe", "Open Elective")),
)

_SHARED_BE_BRANCH_KEYWORDS = (
    "OPEN ELECTIV",
    "HONORS",
    "MINORS",
    "MULTI-DISCIPLINARY",
    "GENERAL",
)


def _slug_words(text: str, max_len: int = 48, fallback: str = "paper") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text or "").strip("-").lower()
    if not cleaned:
        return fallback
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[:max_len]
    if "-" in cut and not cleaned[max_len : max_len + 1] == "-":
        word_cut = cut.rsplit("-", 1)[0]
        if len(word_cut) >= max_len // 2:
            cut = word_cut
    return cut.strip("-") or fallback


def _dept_from_be_code(course_code: str | None) -> DeptInfo | None:
    if not course_code:
        return None
    compact = re.sub(r"[^A-Z0-9]", "", course_code.upper())
    for prefix, info in _BE_CODE_PREFIX_TO_DEPT:
        if compact.startswith(prefix):
            return info
    return None


def resolve_department(
    program_slug: str,
    raw_branch: str | None,
    course_code: str | None = None,
) -> DeptInfo:
    """Resolve canonical department slug and UI label for a paper."""
    prog = (program_slug or "").lower().strip()
    branch_upper = re.sub(r"\s+", " ", (raw_branch or "General").upper()).strip()
    # Fix known FTP folder typos before matching
    branch_upper = (
        branch_upper.replace("INTELLGENCE", "INTELLIGENCE")
        .replace("EIECTRONICS", "ELECTRONICS")
        .replace("ELECTIV ", "ELECTIVE ")
    )

    if prog == "be":
        # First Year is always kept strictly separate regardless of syllabus overlap
        if "FIRST YEAR" in branch_upper:
            return DeptInfo("fy", "First Year")

        # Department-specific OEs belong to their owning department
        # Check longer prefix before shorter ("OPEN ELECTIVE ELECTRONICS..." contains "OPEN ELECTIVE ELE")
        if "OPEN ELECTIVE ELECTRONICS AND COMMUNICATION" in branch_upper:
            return DeptInfo("ece", "ECE")
        if "OPEN ELECTIVE CS" in branch_upper:
            return DeptInfo("cse", "CSE")
        if branch_upper == "OPEN ELECTIVE ELE" or branch_upper.startswith("OPEN ELECTIVE ELE "):
            return DeptInfo("ee", "EE")
        if "OPEN ELECTIVE CIVIL" in branch_upper:
            return DeptInfo("ce", "CE")
        if "OPEN ELECTIVE MECHANICAL" in branch_upper:
            return DeptInfo("me", "ME")
        if "OPEN ELECTIVE IT" in branch_upper:
            return DeptInfo("legacy-it", "Legacy", is_legacy=True)
        if "OPEN ELECTIVE INDUSTRIAL" in branch_upper:
            return DeptInfo("legacy-ind", "Legacy", is_legacy=True)
        if "OPEN ELECTIVE EN & EDT" in branch_upper:
            code_dept = _dept_from_be_code(course_code)
            if code_dept is not None:
                return code_dept
            return DeptInfo("legacy-ent", "Legacy", is_legacy=True)

        # Cross-branch OE / Honors & Minors / Multi-Disciplinary / General:
        # route by course_code prefix first, falling back to 'common' for HUT/MAT/etc.
        if any(k in branch_upper for k in _SHARED_BE_BRANCH_KEYWORDS):
            code_dept = _dept_from_be_code(course_code)
            if code_dept is not None:
                return code_dept
            return DeptInfo("common", "Common")

        # Active B.E departments (accept both raw FTP folders and canonical UI labels idempotently)
        if branch_upper == "CSE" or any(
            k in branch_upper
            for k in (
                "COMPUTER SCIENCE AND ENGG",
                "ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING",
                "AIDS",
                "CYBER SECURITY",
                "DATA SCIENCE",
            )
        ):
            return DeptInfo("cse", "CSE")
        if branch_upper == "ECS" or "ELECTRONICS AND COMPUTER SCIENCE" in branch_upper:
            return DeptInfo("ecs", "ECS")
        if branch_upper == "ECE" or "ELECTRONICS AND COMMUNICATION" in branch_upper:
            return DeptInfo("ece", "ECE")
        if branch_upper == "EE" or "ELECTRICAL ENGG" in branch_upper or "AI AND APPLICATION" in branch_upper:
            return DeptInfo("ee", "EE")
        if branch_upper == "CE" or "CIVIL" in branch_upper:
            return DeptInfo("ce", "CE")
        if branch_upper == "ME" or "MECHANICAL" in branch_upper:
            return DeptInfo("me", "ME")
        if branch_upper == "RAI" or "ROBOTICS" in branch_upper:
            return DeptInfo("rai", "RAI")

        # Legacy B.E departments (canonical `"LEGACY"` only hit if `raw_branch` unavailable)
        if branch_upper == "LEGACY":
            return DeptInfo("legacy", "Legacy", is_legacy=True)
        if "INFORMATION TECHNOLOGY" in branch_upper:
            return DeptInfo("legacy-it", "Legacy", is_legacy=True)
        if "INDUSTRIAL" in branch_upper:
            return DeptInfo("legacy-ind", "Legacy", is_legacy=True)
        if "ELECTRONICS DESIGN TECHNOLOGY" in branch_upper:
            return DeptInfo("legacy-edt", "Legacy", is_legacy=True)
        if "ELECTRONICS ENGG" in branch_upper:
            return DeptInfo("legacy-ent", "Legacy", is_legacy=True)
        if "BIOMEDICAL" in branch_upper:
            return DeptInfo("legacy-biomed", "Legacy", is_legacy=True)

        code_dept = _dept_from_be_code(course_code)
        if code_dept is not None:
            return code_dept
        return DeptInfo("common", "Common")

    if prog == "mtech":
        for key, info in _MTECH_BRANCH_MAP:
            if key in branch_upper:
                return info
        return DeptInfo(_slug_words(branch_upper, max_len=16, fallback="gen"), raw_branch or "General")

    if branch_upper == "GENERAL":
        return DeptInfo("gen", "General")
    return DeptInfo(_slug_words(branch_upper, max_len=16, fallback="gen"), raw_branch or "General")


def _normalize_course_code_token(course_code: str | None) -> str:
    if not course_code:
        return "nocode"
    cleaned = re.sub(r"[^a-zA-Z0-9-]+", "", course_code).strip("-").lower()
    return cleaned or "nocode"


def _normalize_exam_token(exam_type: str | None) -> str:
    compact = re.sub(r"[^a-zA-Z]+", "", (exam_type or "").lower())
    if compact == "regular":
        return "regular"
    if compact == "makeup":
        return "makeup"
    if compact == "midsem":
        return "midsem"
    return "unknown"


def _normalize_year_session(year: int | None, session: str | None) -> str:
    sess = re.sub(r"[^a-zA-Z0-9]+", "", (session or "").lower()) or "unknown"
    if year is not None:
        return f"{year}-{sess}"
    return f"unknown-{sess}" if sess != "unknown" else "unknown"


def build_asset_base_key(meta: dict) -> str:
    """Build `<program>_<dept>_<course>_<coursecode>_sem<n>_<examtype>_<year-session>`."""
    prog = _slug_words(meta.get("program_slug") or meta.get("program") or "pyq", max_len=16, fallback="pyq")
    dept_info = resolve_department(
        prog,
        meta.get("raw_branch") or meta.get("branch"),
        meta.get("course_code"),
    )
    dept_tok = _slug_words(dept_info.slug, max_len=20, fallback="gen")
    course_tok = _slug_words(meta.get("course_name") or "paper", max_len=48, fallback="paper")
    code_tok = _normalize_course_code_token(meta.get("course_code"))
    sem = meta.get("semester")
    sem_tok = f"sem{sem}" if isinstance(sem, int) and 1 <= sem <= 12 else "semx"
    exam_tok = _normalize_exam_token(meta.get("exam_type"))
    ys_tok = _normalize_year_session(meta.get("year"), meta.get("session"))
    return f"{prog}_{dept_tok}_{course_tok}_{code_tok}_{sem_tok}_{exam_tok}_{ys_tok}"


def build_structured_asset_name(
    meta: dict,
    existing_records: dict[str, dict] | None = None,
    counter: int | None = None,
) -> str:
    """Build final `<base>_<counter>.pdf` name, auto-incrementing safely against existing_records."""
    base = build_asset_base_key(meta)
    if counter is None:
        max_seen = 0
        prefix = f"{base}_"
        for ftp_path, rec in (existing_records or {}).items():
            if ftp_path == meta.get("ftp_path"):
                continue
            rec_meta = rec.get("metadata") or {}
            asset = rec_meta.get("release_asset_name") or ""
            if asset.startswith(prefix) and asset.lower().endswith(".pdf"):
                tail = asset[len(prefix) : -4]
                if tail.isdigit():
                    max_seen = max(max_seen, int(tail))
        counter = max_seen + 1
    return f"{base}_{counter}.pdf"


def assign_structured_asset_names(records: dict[str, dict]) -> dict[str, str]:
    """Compute deterministic `<base>_<1..n>.pdf` names, preserving existing valid slots."""
    used: dict[str, set[int]] = {}
    bases: dict[str, str] = {}
    result: dict[str, str] = {}
    pending: list[str] = []

    for ftp_path in sorted(records.keys()):
        rec = records[ftp_path]
        meta = rec.get("metadata")
        if not meta:
            continue
        base = build_asset_base_key(meta)
        bases[ftp_path] = base
        used.setdefault(base, set())

        old_asset = str(meta.get("release_asset_name") or "").strip()
        if not old_asset:
            release_url = str(rec.get("release_url") or "").strip()
            if release_url:
                old_asset = release_url.rsplit("/", 1)[-1]

        prefix = f"{base}_"
        suffix = ".pdf"
        if old_asset.startswith(prefix) and old_asset.endswith(suffix):
            idx_str = old_asset[len(prefix) : -len(suffix)]
            if (
                idx_str.isascii()
                and idx_str.isdigit()
                and int(idx_str) >= 1
                and str(int(idx_str)) == idx_str
            ):
                idx = int(idx_str)
                if idx not in used[base]:
                    used[base].add(idx)
                    result[ftp_path] = old_asset
                    continue
        pending.append(ftp_path)

    next_candidate: dict[str, int] = {}
    for ftp_path in pending:
        base = bases[ftp_path]
        taken = used[base]
        idx = next_candidate.get(base, 1)
        while idx in taken:
            idx += 1
        taken.add(idx)
        next_candidate[base] = idx + 1
        result[ftp_path] = f"{base}_{idx}.pdf"

    return result

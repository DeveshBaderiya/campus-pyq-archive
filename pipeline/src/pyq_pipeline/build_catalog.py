"""Build sharded frontend JSON catalog bundles and Pagefind stub HTML docs."""

from __future__ import annotations

import html
import json
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import PipelineConfig
from .metadata import (
    _are_similar_for_merge,
    clean_subject_fragment,
    format_course_title,
    is_placeholder_subject,
    normalize_subject_slug,
)
from .naming import resolve_department
from .question_ai import ExtractedQuestion, TextSimilarityBackend, analyze_course_questions
from .syllabus_parser import ParsedSyllabus, load_parsed_syllabi, lookup_syllabus


def _match_syllabus(course_record: dict, syllabi_map: dict[str, ParsedSyllabus]) -> ParsedSyllabus | None:
    prog_slug = course_record.get("_program_slug", "")
    dept_slugs = course_record.get("_dept_slugs") or [""]
    codes = course_record.get("course_codes", [])
    slug = course_record.get("subject_slug") or ""

    for dept_slug in dept_slugs:
        hit = lookup_syllabus(
            syllabi_map,
            program_slug=prog_slug,
            dept_slug=dept_slug,
            course_codes=codes,
            subject_slug=slug,
        )
        if hit is not None:
            return hit
    return lookup_syllabus(syllabi_map, course_codes=codes, subject_slug=slug)


def _canonical_course_id(meta: dict, syllabi_map: dict[str, ParsedSyllabus]) -> str:
    """Group papers with the same syllabus course code while keeping First Year and distinct electives separate."""
    dept_info = resolve_department(
        meta["program_slug"],
        meta.get("raw_branch") or meta.get("branch"),
        meta.get("course_code"),
    )
    code = (meta.get("course_code") or "").upper()
    raw_name = meta.get("course_name") or meta["course_id"].split("__")[-1]
    raw_slug = normalize_subject_slug(raw_name)
    syl = lookup_syllabus(
        syllabi_map,
        program_slug=meta["program_slug"],
        dept_slug=dept_info.slug,
        course_codes=[code] if code else (),
        subject_slug=raw_slug,
    )
    canon_slug = raw_slug
    if syl is not None and not is_placeholder_subject(syl.course_name, code):
        canon_slug = normalize_subject_slug(syl.course_name)
    if dept_info.slug == "fy":
        return f"{meta['program_slug']}__fy__{canon_slug}"
    return f"{meta['program_slug']}__{canon_slug}"


def _merge_similar_code_buckets(
    courses_grouped: dict[str, dict],
    papers_by_course: dict[str, list[dict]],
    syllabi_map: dict[str, ParsedSyllabus],
) -> None:
    """Merge near-duplicate typo/plural buckets sharing `(program_slug, is_fy, course_code)` cleanly."""
    merged_into: dict[str, str] = {}

    def find_root(cid: str) -> str:
        while cid in merged_into:
            cid = merged_into[cid]
        return cid

    by_code: dict[tuple[str, bool, str], list[str]] = defaultdict(list)
    for cid, info in sorted(courses_grouped.items()):
        is_fy = "fy" in info["dept_slugs"]
        for code in sorted(info["course_codes"]):
            if code:
                by_code[(info["program_slug"], is_fy, code.upper())].append(cid)

    for (prog_slug, _is_fy, _code), cids in sorted(by_code.items()):
        if len(cids) < 2:
            continue
        roots = []
        for cid in cids:
            r = find_root(cid)
            if r not in roots:
                roots.append(r)
        if len(roots) < 2:
            continue

        def canonical_rank(cid: str) -> tuple[int, int, str]:
            info = courses_grouped[cid]
            syl = _match_syllabus(
                {
                    "course_codes": sorted(info["course_codes"]),
                    "subject_slug": info["subject_slug"],
                    "_program_slug": prog_slug,
                    "_dept_slugs": sorted(info["dept_slugs"]),
                },
                syllabi_map,
            )
            has_valid_syl = int(
                syl is not None and not is_placeholder_subject(syl.course_name, syl.course_code)
            )
            return (-has_valid_syl, -len(papers_by_course[cid]), cid)

        roots.sort(key=canonical_rank)
        kept: list[str] = []
        for cid in roots:
            cid = find_root(cid)
            if cid not in courses_grouped:
                continue
            target_id = None
            for k in kept:
                if _are_similar_for_merge(courses_grouped[k]["subject_slug"], courses_grouped[cid]["subject_slug"]):
                    target_id = k
                    break
            if target_id is None:
                kept.append(cid)
                continue

            tgt = courses_grouped[target_id]
            src = courses_grouped.pop(cid)
            merged_into[cid] = target_id
            tgt["dept_slugs"].update(src["dept_slugs"])
            tgt["branches"].update(src["branches"])
            tgt["semesters"].update(src["semesters"])
            tgt["course_codes"].update(src["course_codes"])
            tgt["years"].update(src["years"])
            tgt["title_counts"].update(src["title_counts"])
            papers_by_course[target_id].extend(papers_by_course.pop(cid))


def _resolve_bucket_display_name(
    info: dict,
    syllabus: ParsedSyllabus | None,
) -> str:
    if syllabus is not None and not is_placeholder_subject(syllabus.course_name, syllabus.course_code):
        cleaned = clean_subject_fragment(syllabus.course_name)
        if cleaned:
            return format_course_title(cleaned) if cleaned.isupper() else cleaned
    most_common = info["title_counts"].most_common()
    for title, _count in most_common:
        if title and not is_placeholder_subject(title):
            return title
    return info["course_name"]


def build_web_bundle(
    manifest: dict,
    config: PipelineConfig,
    ocr_text_dir: Path | None = None,
) -> dict:
    """Generate catalog.json, per-course JSONs, and Pagefind search HTML stubs."""
    records: dict[str, dict] = manifest.get("records", {})
    syllabi_map = load_parsed_syllabi(config.syllabi_parsed_dir)
    backend = TextSimilarityBackend(model_name=config.embedding_model)

    out_data_dir = config.web_data_dir
    out_courses_dir = out_data_dir / "courses"
    out_data_dir.mkdir(parents=True, exist_ok=True)
    if out_courses_dir.exists():
        shutil.rmtree(out_courses_dir)
    out_courses_dir.mkdir(parents=True, exist_ok=True)

    stubs_dir = config.search_stubs_dir
    if stubs_dir.exists():
        shutil.rmtree(stubs_dir)
    stubs_dir.mkdir(parents=True, exist_ok=True)

    courses_grouped: dict[str, dict] = {}
    papers_by_course: dict[str, list[dict]] = defaultdict(list)

    facets = {
        "programs": set(),
        "branches": set(),
        "semesters": set(),
        "years": set(),
        "sessions": set(),
        "exam_types": set(),
    }

    for ftp_path, rec in sorted(records.items()):
        meta = rec.get("metadata")
        if not meta:
            continue
        course_id = _canonical_course_id(meta, syllabi_map)
        subject_slug = course_id.split("__")[-1]
        dept_info = resolve_department(
            meta["program_slug"],
            meta.get("raw_branch") or meta.get("branch"),
            meta.get("course_code"),
        )
        matched_syl = lookup_syllabus(
            syllabi_map,
            program_slug=meta["program_slug"],
            dept_slug=dept_info.slug,
            course_codes=[meta["course_code"]] if meta.get("course_code") else (),
            subject_slug=subject_slug,
        )
        raw_clean_name = format_course_title(meta["course_name"])
        if matched_syl and not is_placeholder_subject(matched_syl.course_name, meta.get("course_code")):
            syl_clean = clean_subject_fragment(matched_syl.course_name) or matched_syl.course_name
            display_name = format_course_title(syl_clean) if syl_clean.isupper() else syl_clean
        else:
            display_name = raw_clean_name
        bucket = courses_grouped.setdefault(
            course_id,
            {
                "course_id": course_id,
                "subject_slug": subject_slug,
                "course_name": display_name,
                "program": meta["program"],
                "program_slug": meta["program_slug"],
                "dept_slugs": set(),
                "branches": set(),
                "semesters": set(),
                "course_codes": set(),
                "years": set(),
                "title_counts": Counter(),
            },
        )
        bucket["title_counts"][raw_clean_name] += 1
        branch_label = dept_info.ui_label
        bucket["dept_slugs"].add(dept_info.slug)
        bucket["branches"].add(branch_label)
        if meta.get("semester"):
            bucket["semesters"].add(meta["semester"])
            facets["semesters"].add(meta["semester"])
        if meta.get("course_code"):
            bucket["course_codes"].add(meta["course_code"])
        if meta.get("year"):
            bucket["years"].add(meta["year"])
            facets["years"].add(meta["year"])

        facets["programs"].add(meta["program"])
        facets["branches"].add(branch_label)
        if meta.get("session") and meta["session"] != "Unknown":
            facets["sessions"].add(meta["session"])
        if meta.get("exam_type") and meta["exam_type"] != "Unknown":
            facets["exam_types"].add(meta["exam_type"])

        papers_by_course[course_id].append(rec)

    _merge_similar_code_buckets(courses_grouped, papers_by_course, syllabi_map)

    catalog_courses: list[dict] = []

    for course_id, info in sorted(courses_grouped.items()):
        info_for_syl = {
            "course_id": course_id,
            "subject_slug": info["subject_slug"],
            "course_name": info["course_name"],
            "program": info["program"],
            "branches": sorted(info["branches"]),
            "semesters": sorted(info["semesters"]),
            "course_codes": sorted(info["course_codes"]),
            "years": sorted(info["years"], reverse=True),
        }
        syllabus = _match_syllabus(
            {
                **info_for_syl,
                "_program_slug": info["program_slug"],
                "_dept_slugs": sorted(info["dept_slugs"]),
            },
            syllabi_map,
        )
        final_course_name = _resolve_bucket_display_name(info, syllabus)
        info_serialized = {
            **info_for_syl,
            "course_name": final_course_name,
        }

        raw_questions: list[ExtractedQuestion] = []
        paper_entries: list[dict] = []

        for rec in papers_by_course[course_id]:
            meta = rec["metadata"]
            page_texts: list[str] = rec.get("page_texts", [])
            if not page_texts and ocr_text_dir is not None:
                text_file = ocr_text_dir / f"{meta['paper_id']}.json"
                if text_file.exists():
                    page_texts = json.loads(text_file.read_text(encoding="utf-8")).get("page_texts", [])

            extracted = rec.get("questions", [])
            if extracted:
                q_objs = [ExtractedQuestion(**q) for q in extracted]
            elif page_texts:
                from .question_ai import split_questions

                q_objs = split_questions(
                    page_texts=page_texts,
                    paper_id=meta["paper_id"],
                    course_id=course_id,
                    year=meta.get("year"),
                    session=meta.get("session", "Unknown"),
                    exam_type=meta.get("exam_type", "Unknown"),
                )
            else:
                q_objs = []

            raw_questions.extend(q_objs)
            branch_label = resolve_department(
                meta["program_slug"],
                meta.get("raw_branch") or meta.get("branch"),
                meta.get("course_code"),
            ).ui_label
            pdf_url = rec.get("release_url") or ""
            asset_filename = meta.get("release_asset_name") or (pdf_url.rsplit("/", 1)[-1] if pdf_url else "")
            paper_entries.append(
                {
                    "paper_id": meta["paper_id"],
                    "ftp_path": meta["ftp_path"],
                    "course_code": meta.get("course_code"),
                    "course_name": meta["course_name"],
                    "program": meta["program"],
                    "branch": branch_label,
                    "semester": meta.get("semester"),
                    "exam_type": meta.get("exam_type", "Unknown"),
                    "session": meta.get("session", "Unknown"),
                    "year": meta.get("year"),
                    "max_marks": meta.get("max_marks"),
                    "duration": meta.get("duration"),
                    "pdf_url": pdf_url,
                    "asset_filename": asset_filename,
                    "pages": rec.get("pages", 0),
                    "chars_per_page": rec.get("chars_per_page", 0),
                    "low_confidence": rec.get("low_confidence", False),
                    "full_text_excerpt": "\n".join(page_texts)[:4000],
                    "question_count": len(q_objs),
                }
            )

        analytics = analyze_course_questions(
            questions=raw_questions,
            syllabus=syllabus,
            backend=backend,
            repeat_threshold=config.repeat_similarity_threshold,
            high_weightage_share=config.high_weightage_share,
            medium_weightage_share=config.medium_weightage_share,
        )

        high_units = [u["unit_number"] for u in analytics["unit_stats"] if u["weightage_tier"] == "High"]

        course_detail = {
            **info_serialized,
            "paper_count": len(paper_entries),
            "question_count": len(raw_questions),
            "has_syllabus": syllabus is not None,
            "syllabus": syllabus.to_dict() if syllabus else None,
            "unit_stats": analytics["unit_stats"],
            "repeated_clusters": analytics["repeated_clusters"],
            "papers": sorted(paper_entries, key=lambda p: (-(p["year"] or 0), p["session"], p["exam_type"])),
            "questions": [q.to_dict() for q in raw_questions],
        }
        (out_courses_dir / f"{course_id}.json").write_text(
            json.dumps(course_detail, indent=2),
            encoding="utf-8",
        )

        catalog_courses.append(
            {
                **info_serialized,
                "paper_count": len(paper_entries),
                "question_count": len(raw_questions),
                "has_syllabus": syllabus is not None,
                "high_weightage_units": high_units,
                "repeated_cluster_count": len(analytics["repeated_clusters"]),
                "topics": sorted(
                    {
                        t
                        for u in (syllabus.units if syllabus else [])
                        for t in u.topics
                    }
                )[:40],
            }
        )

        # Write static HTML stub for Pagefind full-text indexing (every OCR word + question searchable)
        stub_html = _render_pagefind_stub(course_detail)
        (stubs_dir / f"{course_id}.html").write_text(stub_html, encoding="utf-8")

    if not catalog_courses:
        (stubs_dir / "welcome.html").write_text(
            "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Campus PYQ Archive</title></head>"
            "<body><main data-pagefind-body><h1>Campus PYQ Archive</h1>"
            "<p>University PYQ archive portal ready. Run backfill-ocr workflow to index scanned papers.</p>"
            "</main></body></html>",
            encoding="utf-8",
        )

    catalog = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_papers": sum(c["paper_count"] for c in catalog_courses),
        "total_courses": len(catalog_courses),
        "total_questions": sum(c["question_count"] for c in catalog_courses),
        "facets": {
            "programs": sorted(facets["programs"]),
            "branches": sorted(facets["branches"]),
            "semesters": sorted(facets["semesters"]),
            "years": sorted(facets["years"], reverse=True),
            "sessions": sorted(facets["sessions"]),
            "exam_types": sorted(facets["exam_types"]),
        },
        "courses": catalog_courses,
    }
    (out_data_dir / "catalog.json").write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    return catalog


def _render_pagefind_stub(course_detail: dict) -> str:
    title = html.escape(f"{course_detail['course_name']} ({course_detail['program']})")
    codes = html.escape(" ".join(course_detail.get("course_codes", [])))
    branches = html.escape(", ".join(course_detail.get("branches", [])))
    years = html.escape(" ".join(str(y) for y in course_detail.get("years", [])))
    q_blocks = []
    for q in course_detail.get("questions", []):
        topic = html.escape(q.get("topic") or "")
        q_blocks.append(f"<p>{html.escape(q['label'])} {topic}: {html.escape(q['text'])}</p>")
    paper_blocks = []
    for p in course_detail.get("papers", []):
        paper_blocks.append(
            f"<section><h2>{html.escape(str(p.get('year') or ''))} {html.escape(p.get('session', ''))} "
            f"{html.escape(p.get('exam_type', ''))}</h2><pre>{html.escape(p.get('full_text_excerpt', ''))}</pre></section>"
        )

    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{title}</title></head><body><main data-pagefind-body>"
        f"<h1 data-pagefind-meta='title'>{title}</h1>"
        f"<span data-pagefind-meta='course_id:{html.escape(course_detail['course_id'])}'></span>"
        f"<p>Codes: {codes} | Branches: {branches} | Years: {years}</p>"
        + "".join(q_blocks)
        + "".join(paper_blocks)
        + "</main></body></html>"
    )

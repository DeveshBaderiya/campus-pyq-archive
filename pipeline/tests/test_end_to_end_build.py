import json
from pathlib import Path

from pyq_pipeline.build_catalog import build_web_bundle
from pyq_pipeline.config import PipelineConfig
from pyq_pipeline.syllabus_parser import ingest_syllabi_directory


def test_end_to_end_syllabus_and_catalog_build(tmp_path: Path):
    (tmp_path / "syllabi" / "raw").mkdir(parents=True)
    (tmp_path / "syllabi" / "parsed").mkdir(parents=True)
    (tmp_path / "state").mkdir(parents=True)

    (tmp_path / "syllabi" / "raw" / "cst201.txt").write_text(
        """
        Course Code: CST201
        Course Title: Data Structure And Program Design
        Unit I: Asymptotic Analysis and Sparse Matrices [8 Hrs]
        Asymptotic notations Big O Omega Theta; Sparse matrix representation and addition.
        Unit II: Stacks Queues and Trees [10 Hrs]
        Infix to postfix conversion; Threaded binary tree; AVL tree rotations.
        """,
        encoding="utf-8",
    )

    config = PipelineConfig(repo_root=tmp_path)
    parsed = ingest_syllabi_directory(config.syllabi_raw_dir, config.syllabi_parsed_dir)
    assert len(parsed) == 1

    manifest = {
        "records": {
            "/B. E/CSE/MAKE - UP/SUMMER - 2013/DATA STRUCTURE AND PROGRAM DESIGN.pdf": {
                "ftp_path": "/B. E/CSE/MAKE - UP/SUMMER - 2013/DATA STRUCTURE AND PROGRAM DESIGN.pdf",
                "size": 209682,
                "mtime_str": "03-25-15 01:56PM",
                "pages": 2,
                "chars_per_page": 950.0,
                "low_confidence": False,
                "release_url": "https://github.com/deveshbaderiya/rbu-rcoem-pyq-archive/releases/download/pyqs-be-pre2020/d1b53afb_data-structure-and-program-design.pdf",
                "page_texts": [
                    "1. (a) Write a note on Asymptotic Notations. [4 Marks]\n(b) Write a program for addition of two sparse matrices. [6 Marks]\n2. (a) Convert infix expression to postfix expression using stack. [7 Marks]"
                ],
                "metadata": {
                    "paper_id": "d1b53afb54bb",
                    "ftp_path": "/B. E/CSE/MAKE - UP/SUMMER - 2013/DATA STRUCTURE AND PROGRAM DESIGN.pdf",
                    "program": "B. E",
                    "program_slug": "be",
                    "branch": "CSE",
                    "course_id": "be__data-structure-and-program-design",
                    "course_code": "CST201",
                    "course_name": "Data Structure And Program Design",
                    "semester": 3,
                    "exam_type": "Make-Up",
                    "session": "Summer",
                    "year": 2013,
                    "max_marks": 60,
                    "duration": "3 Hours",
                    "release_tag": "pyqs-be-pre2020",
                    "release_asset_name": "d1b53afb_data-structure-and-program-design.pdf",
                },
            }
        }
    }

    catalog = build_web_bundle(manifest, config)
    assert catalog["total_courses"] == 1
    assert catalog["total_papers"] == 1
    assert catalog["total_questions"] == 3

    course_json = json.loads(
        (config.web_data_dir / "courses" / "be__data-structure-and-program-design.json").read_text(encoding="utf-8")
    )
    assert course_json["has_syllabus"] is True
    assert len(course_json["unit_stats"]) == 2
    assert (config.search_stubs_dir / "be__data-structure-and-program-design.html").exists()


def test_first_year_stays_separated_from_shared_syllabus_course_pages(tmp_path: Path):
    raw_dir = tmp_path / "syllabi" / "raw" / "be" / "cse"
    raw_dir.mkdir(parents=True)
    (tmp_path / "syllabi" / "parsed").mkdir(parents=True)
    (tmp_path / "state").mkdir(parents=True)

    (raw_dir / "shared.txt").write_text(
        """
        Course Code: CST101
        Course Title: Programming For Problem Solving
        Unit I: C Basics and Loops [6 Hrs]
        Variables, loops, functions, recursion.
        """,
        encoding="utf-8",
    )

    config = PipelineConfig(repo_root=tmp_path)
    parsed = ingest_syllabi_directory(config.syllabi_raw_dir, config.syllabi_parsed_dir)
    assert len(parsed) == 1
    assert (parsed[0].program_slug, parsed[0].dept_slug, parsed[0].department) == ("be", "cse", "CSE")
    assert list((config.syllabi_parsed_dir / "be" / "cse").glob("*.json"))

    manifest = {
        "records": {
            "/B. E/CSE/REGULAR/SUMMER-2024/PPS.pdf": {
                "ftp_path": "/B. E/CSE/REGULAR/SUMMER-2024/PPS.pdf",
                "pages": 2,
                "release_url": "https://example.invalid/be_cse_pps.pdf",
                "page_texts": ["1. Write a C function using recursion. [5 Marks]"],
                "metadata": {
                    "paper_id": "111111111111",
                    "ftp_path": "/B. E/CSE/REGULAR/SUMMER-2024/PPS.pdf",
                    "program": "B. E",
                    "program_slug": "be",
                    "branch": "CSE",
                    "raw_branch": "COMPUTER SCIENCE AND ENGG. II, III & IV YEAR",
                    "course_id": "be__programming-for-problem-solving",
                    "course_code": "CST101",
                    "course_name": "Programming For Problem Solving",
                    "semester": 1,
                    "exam_type": "Regular",
                    "session": "Summer",
                    "year": 2024,
                    "release_tag": "pyqs-be-2024",
                    "release_asset_name": "be_cse_pps.pdf",
                },
            },
            "/B. E/FIRST YEAR/REGULAR/SUMMER-2024/PPS.pdf": {
                "ftp_path": "/B. E/FIRST YEAR/REGULAR/SUMMER-2024/PPS.pdf",
                "pages": 2,
                "release_url": "https://example.invalid/be_fy_pps.pdf",
                "page_texts": ["1. Write loops in C. [5 Marks]"],
                "metadata": {
                    "paper_id": "222222222222",
                    "ftp_path": "/B. E/FIRST YEAR/REGULAR/SUMMER-2024/PPS.pdf",
                    "program": "B. E",
                    "program_slug": "be",
                    "branch": "First Year",
                    "raw_branch": "FIRST YEAR",
                    "course_id": "be__programming-for-problem-solving",
                    "course_code": "CST101",
                    "course_name": "Programming For Problem Solving",
                    "semester": 1,
                    "exam_type": "Regular",
                    "session": "Summer",
                    "year": 2024,
                    "release_tag": "pyqs-be-2024",
                    "release_asset_name": "be_fy_pps.pdf",
                },
            },
        }
    }

    catalog = build_web_bundle(manifest, config)
    assert catalog["total_courses"] == 2
    ids = {c["course_id"]: c for c in catalog["courses"]}
    assert "be__programming-for-problem-solving" in ids
    assert "be__fy__programming-for-problem-solving" in ids
    assert ids["be__programming-for-problem-solving"]["branches"] == ["CSE"]
    assert ids["be__fy__programming-for-problem-solving"]["branches"] == ["First Year"]
    assert ids["be__fy__programming-for-problem-solving"]["has_syllabus"] is True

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
                "release_url": "https://github.com/deveshbaderiya/campus-pyq-archive/releases/download/pyqs-be-pre2020/d1b53afb_data-structure-and-program-design.pdf",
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

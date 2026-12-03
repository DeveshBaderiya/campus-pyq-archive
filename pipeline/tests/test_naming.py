from pathlib import Path

from pyq_pipeline.ftp_crawler import normalize_ftp_path
from pyq_pipeline.metadata import extract_paper_metadata
from pyq_pipeline.naming import (
    assign_structured_asset_names,
    build_structured_asset_name,
    resolve_department,
)


def test_be_department_organization_and_oe_routing():
    assert resolve_department("be", "COMPUTER SCIENCE AND ENGG. II, III & IV YEAR").slug == "cse"
    assert resolve_department("be", "ARTIFICIAL INTELLGENCE AND MACHINE LEARNING").slug == "cse"
    assert resolve_department("be", "AIDS").slug == "cse"
    assert resolve_department("be", "CYBER SECURITY ENGG").slug == "cse"
    assert resolve_department("be", "DATA SCIENCE AND ANALYTICS(DSA)").slug == "cse"
    assert resolve_department("be", "OPEN ELECTIVE CS").slug == "cse"

    assert resolve_department("be", "ELECTRONICS AND COMPUTER SCIENCE").slug == "ecs"
    assert resolve_department("be", "ELECTRONICS AND COMMUNICATION ENGG. II, III & IV YEAR").slug == "ece"
    assert resolve_department("be", "OPEN ELECTIVE ELECTRONICS AND COMMUNICATION").slug == "ece"

    assert resolve_department("be", "ELECTRICAL ENGG. II, III & IV YEAR").slug == "ee"
    assert resolve_department("be", "AI AND APPLICATION", "24EE07TH0301").slug == "ee"
    assert resolve_department("be", "OPEN ELECTIVE ELE").slug == "ee"

    assert resolve_department("be", "CIVIL AND INFRASTRUCTURE ENGINEERING", "24ES01TH0301").slug == "ce"
    assert resolve_department("be", "OPEN ELECTIVE CIVIL").slug == "ce"
    assert resolve_department("be", "MECHANICAL SMART MANUFACTURING", "24ES04TH0201").slug == "me"
    assert resolve_department("be", "OPEN ELECTIVE MECHANICAL").slug == "me"
    assert resolve_department("be", "ROBOTICS AND ARTIFICIAL INTELLIGENCE(ROBOTICS & AI)", "24ES03TH0101").slug == "rai"

    # First Year always separated regardless of overlapping codes
    fy = resolve_department("be", "FIRST YEAR", "CST101")
    assert (fy.slug, fy.ui_label) == ("fy", "First Year")

    # Legacy departments
    it = resolve_department("be", "INFORMATION TECHNOLOGY II, III & IV YEAR")
    assert (it.slug, it.ui_label, it.is_legacy) == ("legacy-it", "Legacy", True)
    assert resolve_department("be", "OPEN ELECTIVE IT").slug == "legacy-it"
    assert resolve_department("be", "INDUSTRIAL ENGG. I, II & III YEAR").slug == "legacy-ind"
    assert resolve_department("be", "EIECTRONICS DESIGN TECHNOLOGY II, III & IV YEAR").slug == "legacy-edt"
    assert resolve_department("be", "ELECTRONICS ENGG. II, III & IV YEAR").slug == "legacy-ent"
    assert resolve_department("be", "BIOMEDICAL ELECTRONICS ENGINEERING", "24EE03TH0201").slug == "legacy-biomed"

    # Cross-branch OE / Honors / MDM route by course code or fall back to Common
    assert resolve_department("be", "OPEN ELECTIV All BRANCHES", "CST402").slug == "cse"
    assert resolve_department("be", "HONORS , MINORS", "CETH501").slug == "ce"
    assert resolve_department("be", "MULTI-DISCIPLINARY", "24EE05TH0101").slug == "ece"
    assert resolve_department("be", "OPEN ELECTIVE - SIXTH SEM", "ITT601").slug == "legacy-it"
    assert resolve_department("be", "OPEN ELECTIV All BRANCHES", "HUT302").ui_label == "Common"


def test_mtech_remains_separated_and_program_defaults():
    assert resolve_department("mtech", "ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING").slug == "aiml"
    assert resolve_department("mtech", "VLSI DESIGN").slug == "vlsi"
    assert resolve_department("mba", "General").slug == "gen"


def test_structured_asset_naming_and_counter_stability():
    meta = {
        "ftp_path": "/B. E/ARTIFICIAL INTELLGENCE AND MACHINE LEARNING/MAKE - UP/WINTER-2024/FIVE/DEEP LEARNING.pdf",
        "program_slug": "be",
        "branch": "ARTIFICIAL INTELLGENCE AND MACHINE LEARNING",
        "course_name": "Deep Learning",
        "course_code": "CAT310",
        "semester": 5,
        "exam_type": "Make-Up",
        "year": 2024,
        "session": "Winter",
    }
    first_name = build_structured_asset_name(meta)
    assert first_name == "be_cse_deep-learning_cat310_sem5_makeup_2024-winter_1.pdf"

    existing = {
        meta["ftp_path"]: {"metadata": {**meta, "release_asset_name": first_name}},
    }
    new_meta = {**meta, "ftp_path": "/B. E/CSE/MAKE-UP/WINTER-2024/FIVE/DEEP LEARNING COPY.pdf"}
    second_name = build_structured_asset_name(new_meta, existing_records=existing)
    assert second_name == "be_cse_deep-learning_cat310_sem5_makeup_2024-winter_2.pdf"

    fallback_name = build_structured_asset_name(
        {
            "ftp_path": "/MBA/General/REGULAR/2020/X.pdf",
            "program_slug": "mba",
            "branch": "General",
            "course_name": "Organizational Behavior",
            "course_code": None,
            "semester": None,
            "exam_type": "Unknown",
            "year": None,
            "session": "Unknown",
        }
    )
    assert fallback_name == "mba_gen_organizational-behavior_nocode_semx_unknown_unknown_1.pdf"


def test_extract_metadata_fixes_numeric_filename_and_first_year_sem2():
    path_num = normalize_ftp_path("/M. TECH/VLSI DESIGN/MAKE - UP/WINTER-2017/THIRD SEMESTER/2187.pdf")
    p1_num = """
    Course Code : ENT 602 - 4 / ENT 652 - 2
    JSRK/MW - 17 / 2187
    Third Semester M. Tech. ( Very Large Scale Integration Design ) Examination
    Elective - III
    NANOELECTRONICS
    Time : 3 Hours ]
    [ Max. Marks : 60
    """
    meta_num = extract_paper_metadata(path_num, [p1_num])
    assert meta_num.course_name == "Nanoelectronics"
    assert meta_num.course_id == "mtech__nanoelectronics"
    assert meta_num.branch == "VLSI Design"
    assert meta_num.release_asset_name == "mtech_vlsi_nanoelectronics_ent602_sem3_makeup_2017-winter_1.pdf"

    path_fy = normalize_ftp_path("/B. E/FIRST YEAR/REGULAR/SUMMER-2023/ENGINEERING PHYSICS.pdf")
    p1_fy = """
    Second Semester B. E. Examination
    Course Code : PHT 101
    ENGINEERING PHYSICS
    Time : 3 Hours
    """
    meta_fy = extract_paper_metadata(path_fy, [p1_fy])
    assert meta_fy.branch == "First Year"
    assert meta_fy.semester == 2
    assert meta_fy.release_asset_name == "be_fy_engineering-physics_pht101_sem2_regular_2023-summer_1.pdf"


def test_assign_structured_asset_names_batch_deterministic():
    recs = {
        "/B. E/CSE/REGULAR/SUMMER-2025/FIFTH/DBMS_B.pdf": {
            "metadata": {
                "ftp_path": "/B. E/CSE/REGULAR/SUMMER-2025/FIFTH/DBMS_B.pdf",
                "program_slug": "be",
                "branch": "COMPUTER SCIENCE AND ENGG. II, III & IV YEAR",
                "course_name": "Database Management Systems",
                "course_code": "CST301",
                "semester": 5,
                "exam_type": "Regular",
                "year": 2025,
                "session": "Summer",
            }
        },
        "/B. E/AIDS/REGULAR/SUMMER-2025/FIFTH/DBMS_A.pdf": {
            "metadata": {
                "ftp_path": "/B. E/AIDS/REGULAR/SUMMER-2025/FIFTH/DBMS_A.pdf",
                "program_slug": "be",
                "branch": "AIDS",
                "course_name": "Database Management Systems",
                "course_code": "CST301",
                "semester": 5,
                "exam_type": "Regular",
                "year": 2025,
                "session": "Summer",
            }
        },
    }
    assigned = assign_structured_asset_names(recs)
    assert assigned["/B. E/AIDS/REGULAR/SUMMER-2025/FIFTH/DBMS_A.pdf"].endswith("_1.pdf")
    assert assigned["/B. E/CSE/REGULAR/SUMMER-2025/FIFTH/DBMS_B.pdf"].endswith("_2.pdf")


def test_raw_branch_preserved_and_resolve_department_idempotent():
    for label, expected_slug in [
        ("CSE", "cse"),
        ("ECS", "ecs"),
        ("ECE", "ece"),
        ("EE", "ee"),
        ("CE", "ce"),
        ("ME", "me"),
        ("RAI", "rai"),
        ("First Year", "fy"),
    ]:
        assert resolve_department("be", label, "24HS03TH0301").slug == expected_slug

    # Even with shared 24HS03 code, AIDS folded into branch='CSE' keeps dept slug 'cse'
    name_cs = build_structured_asset_name(
        {
            "ftp_path": "/B. E/AIDS/MAKE-UP/WINTER-2025/THIRD/DM.pdf",
            "program_slug": "be",
            "branch": "CSE",
            "raw_branch": "AIDS",
            "course_name": "Discrete Mathematics",
            "course_code": "24HS03TH0301",
            "semester": 3,
            "exam_type": "Make-Up",
            "year": 2025,
            "session": "Winter",
        }
    )
    assert name_cs.startswith("be_cse_discrete-mathematics_")

    # Legacy raw_branch keeps legacy-it even when branch UI label is 'Legacy'
    name_leg = build_structured_asset_name(
        {
            "ftp_path": "/B. E/INFORMATION TECHNOLOGY II, III & IV YEAR/REGULAR/SUMMER-2022/NET.pdf",
            "program_slug": "be",
            "branch": "Legacy",
            "raw_branch": "INFORMATION TECHNOLOGY II, III & IV YEAR",
            "course_name": "Computer Networks",
            "course_code": "ITT501",
            "semester": 5,
            "exam_type": "Regular",
            "year": 2022,
            "session": "Summer",
        }
    )
    assert name_leg.startswith("be_legacy-it_computer-networks_")


def test_build_catalog_merges_typo_duplicates_without_merging_distinct_subjects(tmp_path: Path):
    import json
    from pyq_pipeline.build_catalog import build_web_bundle
    from pyq_pipeline.config import PipelineConfig
    from pyq_pipeline.metadata import extract_paper_metadata

    config = PipelineConfig(repo_root=tmp_path)
    recs = {}
    samples = [
        ("/B. E/CSE/REGULAR/SUMMER-2023/SEM5/2-Seta_Cst358_Complier Design-Ok.pdf", "Course Code: CST 358"),
        ("/B. E/CSE/REGULAR/SUMMER-2024/SEM5/Compiler Design.pdf", "Course Code: CST 358"),
        ("/B. E/CSE/REGULAR/SUMMER-2022/SEM5/5-Seta_Cst323_Artificial Intelligence-Ok.pdf", "Course Code: CST 323"),
        ("/B. E/CSE/REGULAR/SUMMER-2023/SEM5/Computer Networks.pdf", "Course Code: CST 323"),
        ("/MBA/MAKE UP/SUMMER-2017/FINANCIAL MANAGEMENT/SCAN_20170920_124601260.pdf", "Calculate EBIT and NPV."),
    ]
    for ftp_path, header in samples:
        info = normalize_ftp_path(ftp_path)
        meta = extract_paper_metadata(info, [header])
        recs[ftp_path] = {
            "ftp_path": ftp_path,
            "metadata": meta.to_dict(),
            "release_url": f"https://github.com/o/r/releases/download/{meta.release_tag}/{meta.release_asset_name}",
            "page_texts": [header],
            "pages": 1,
            "chars_per_page": 50,
            "low_confidence": False,
        }
    (tmp_path / "syllabi" / "parsed").mkdir(parents=True)
    (tmp_path / "web" / "public" / "data").mkdir(parents=True)
    catalog = build_web_bundle({"records": recs}, config)
    by_name = {c["course_name"]: c for c in catalog["courses"]}
    assert "Compiler Design" in by_name and by_name["Compiler Design"]["paper_count"] == 2
    assert "Artificial Intelligence" in by_name
    assert "Computer Networks" in by_name
    assert "Financial Management" in by_name


def test_assign_structured_asset_names_preserves_existing_live_slot():
    base_meta = {
        "program_slug": "be",
        "branch": "CSE",
        "raw_branch": "CSE",
        "course_name": "Machine Learning",
        "course_code": "CST301",
        "semester": 5,
        "exam_type": "Regular",
        "year": 2023,
        "session": "Summer",
    }
    earlier_path = "/B. E/CSE/REGULAR/SUMMER-2023/MACHINE LEARNING (2).pdf"
    later_clean_path = "/B. E/CSE/MINORS/REGULAR/SUMMER-2023/MACHINE LEARNING.pdf"
    recs = {
        earlier_path: {
            "ftp_path": earlier_path,
            "metadata": {
                **base_meta,
                "release_asset_name": "be_cse_old-dirty-name_cst301_sem5_regular_2023-summer_1.pdf",
            },
        },
        later_clean_path: {
            "ftp_path": later_clean_path,
            "metadata": {
                **base_meta,
                "release_asset_name": "be_cse_machine-learning_cst301_sem5_regular_2023-summer_1.pdf",
            },
        },
    }
    assigned = assign_structured_asset_names(recs)
    assert assigned[later_clean_path] == "be_cse_machine-learning_cst301_sem5_regular_2023-summer_1.pdf"
    assert assigned[earlier_path] == "be_cse_machine-learning_cst301_sem5_regular_2023-summer_2.pdf"

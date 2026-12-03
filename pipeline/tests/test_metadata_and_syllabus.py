from pathlib import Path

from pyq_pipeline.ftp_crawler import normalize_ftp_path
from pyq_pipeline.metadata import extract_paper_metadata
from pyq_pipeline.syllabus_parser import parse_syllabus_text


def test_extract_paper_metadata_merges_header_and_path():
    path_info = normalize_ftp_path(
        "/B. E/COMPUTER SCIENCE AND ENGG. II, III & IV YEAR/REGULAR/SUMMER - 2023/DATA STRUCTURE AND PROGRAM DESIGN.pdf"
    )
    page1 = """
    B.E. IV SEMESTER EXAMINATION SUMMER 2023
    Course Code: CST201
    Time: 3 Hours
    Max. Marks: 60
    DATA STRUCTURE AND PROGRAM DESIGN
    """
    meta = extract_paper_metadata(path_info, [page1])
    assert meta.course_code == "CST201"
    assert meta.semester == 4
    assert meta.max_marks == 60
    assert meta.duration == "3 Hours"
    assert meta.year == 2023
    assert meta.session == "Summer"
    assert meta.exam_type == "Regular"


def test_parse_multi_course_syllabus_handbook():
    handbook = """
    Course Code: CST201
    Course Title: Data Structures and Algorithms
    Unit I: Linear Data Structures [8 Hrs]
    Arrays, sparse matrices, singly linked list, doubly linked list, circular linked list; Stacks and Queues; Infix to postfix conversion.
    Unit II: Trees and Graphs [10 Hrs]
    Binary search trees, AVL tree rotations, B-trees; Graph traversals BFS and DFS, Dijkstra shortest path, Minimum spanning tree Prim and Kruskal.
    Text Books:
    1. Cormen et al.

    Course Code: CST202
    Course Title: Operating Systems
    Unit I: Process Management [8 Hrs]
    Process states, PCB, CPU scheduling FCFS SJF Round Robin; Threads and synchronization.
    Unit II: Memory Management [9 Hrs]
    Paging, segmentation, virtual memory, page replacement LRU FIFO optimal.
    """
    parsed = parse_syllabus_text(handbook, "BTech_CSE_Handbook.pdf")
    assert len(parsed) == 2
    assert parsed[0].course_code == "CST201"
    assert parsed[0].course_name == "Data Structures and Algorithms"
    assert len(parsed[0].units) == 2
    assert parsed[0].units[0].hours == 8
    assert any("AVL tree rotations" in t for t in parsed[0].units[1].topics)

    assert parsed[1].course_code == "CST202"
    assert parsed[1].units[1].unit_number == 2
    assert any("Paging" in t for t in parsed[1].units[1].topics)


def test_parse_real_rbu_course_colon_and_hours_format():
    rbu_text = """
    Syllabus for Semester I, B. Tech. Computer Science & Engineering
    Course Code: 24EE01TH0107\u200b
    Course: Computer Architecture and Organization
    L: 3 Hrs, P: 0Hr, Per Week
    SYLLABUS
    UNIT I: Fundamentals of Computer Architecture (08 Hours)
    Number Systems and their operations; Floating Point representation.
    UNIT II: Instruction Set Architecture (06 Hours)
    Addressing modes; Pipelining Architecture.

    Course Code: 24EE07HT0301    Course: Electric Vehicle Fundamentals
    UNIT I: Environmental Impact (05 Hours)
    Air Pollution; Global Warming.
    """
    parsed = parse_syllabus_text(rbu_text, "RBU-CSE-AIML-2024-25.pdf")
    assert len(parsed) == 2
    assert parsed[0].course_code == "24EE01TH0107"
    assert parsed[0].course_name == "Computer Architecture and Organization"
    assert parsed[0].course_slug == "computer-architecture-and-organization"
    assert parsed[0].units[0].hours == 8
    assert parsed[0].units[0].title == "Fundamentals of Computer Architecture"

    assert parsed[1].course_code == "24EE07HT0301"
    assert parsed[1].course_name == "Electric Vehicle Fundamentals"


def test_cleans_exam_packet_names_and_bad_syllabus_overrides(tmp_path: Path):
    import json
    from pyq_pipeline.metadata import (
        _extract_course_code,
        clean_subject_fragment,
        extract_subject_title_from_header,
        is_placeholder_subject,
    )
    from pyq_pipeline.syllabus_parser import load_parsed_syllabi, lookup_syllabus

    assert (
        clean_subject_fragment("13-Seta _Mat399-3_Statistical Methods For Business And Management-Ok")
        == "Statistical Methods For Business And Management"
    )
    assert clean_subject_fragment("2-Seta_Cst256_Object Oriented Programming-Ok") == "Object Oriented Programming"
    assert clean_subject_fragment("5-Seta_Cst358_Complier Design-Ok") == "Compiler Design"
    assert clean_subject_fragment("Machine Learning M-1572") == "Machine Learning"
    assert clean_subject_fragment("Environmental Engineering - I - 1528") == "Environmental Engineering - I"
    assert clean_subject_fragment("Cloud Computing (2)") == "Cloud Computing"

    assert is_placeholder_subject("Fifth Semester-16")
    assert is_placeholder_subject("A13920202 Mba -Int Sem-VIII")
    assert is_placeholder_subject("24EE03TH0202", "24EE03TH0202")
    assert not is_placeholder_subject("OS")

    # False inline prepositions + ordinals must not become course codes; multi-page headers must resolve
    assert _extract_course_code("Divide by 500 or refer IS 100 and Code: FIRST") is None
    assert _extract_course_code("Course Code : CET\n207") == "CET207"
    assert (
        extract_subject_title_from_header(
            [
                "5. (a) Some question text pushed to page 1",
                "Course Code : EDT 405 - 1\nSeventh Semester B. E. Examination\nPOWER ELECTRONICS AND INDUSTRIAL AUTOMATION\nTime : 3 Hours",
            ]
        )
        == "POWER ELECTRONICS AND INDUSTRIAL AUTOMATION"
    )

    # Time before subject title + clipped margin safety
    assert (
        extract_subject_title_from_header(
            ["Course Code : MCT 501\nFirst Semester MCA Examination\nTime : 3 Hours\nDISCRETE MATHEMATICS AND GRAPH THEORY\n[Max. Marks : 60]"]
        )
        == "DISCRETE MATHEMATICS AND GRAPH THEORY"
    )
    assert extract_subject_title_from_header(["First Semester Examination\n‘Ced Thermodynamics\nTime : 3 Hours"]) is None

    # Bad placeholder syllabus (MDM Course / CAT304) must never clobber incompatible or cleaner subjects
    p_dir = tmp_path / "parsed" / "be" / "ece"
    p_dir.mkdir(parents=True)
    (p_dir / "mdm.json").write_text(
        json.dumps(
            {
                "course_slug": "mdm-course",
                "course_code": "24EE05TH0306",
                "course_name": "(MDM Course)",
                "source_file": "ec.pdf",
                "units": [{"unit_number": 1, "title": "Unit 1", "hours": 5, "topics": ["Sensors"], "raw_text": ""}],
            }
        ),
        encoding="utf-8",
    )
    (p_dir / "sensors.json").write_text(
        json.dumps(
            {
                "course_slug": "sensors-for-iot",
                "course_code": "24EE05TH0306",
                "course_name": "Sensors for IoT",
                "source_file": "ec.pdf",
                "units": [{"unit_number": 1, "title": "Sensors", "hours": 5, "topics": ["Sensors"], "raw_text": ""}],
            }
        ),
        encoding="utf-8",
    )
    syl_map = load_parsed_syllabi(tmp_path / "parsed")
    hit_iot = lookup_syllabus(
        syl_map, program_slug="be", dept_slug="ece", course_codes=["24EE05TH0306"], subject_slug="sensors-for-iot"
    )
    hit_comm = lookup_syllabus(
        syl_map,
        program_slug="be",
        dept_slug="ece",
        course_codes=["24EE05TH0306"],
        subject_slug="fundamentals-of-communication",
    )
    assert hit_iot is not None and hit_iot.course_name == "Sensors for IoT"
    assert hit_comm is None

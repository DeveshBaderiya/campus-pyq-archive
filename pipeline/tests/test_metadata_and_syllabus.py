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

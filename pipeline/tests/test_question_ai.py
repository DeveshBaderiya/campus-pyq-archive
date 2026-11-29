from pyq_pipeline.question_ai import (
    TextSimilarityBackend,
    analyze_course_questions,
    split_questions,
)
from pyq_pipeline.syllabus_parser import ParsedSyllabus, SyllabusUnit


def test_split_questions_and_analyze_weightage_and_repeats():
    syllabus = ParsedSyllabus(
        course_slug="data-structures",
        course_code="CST201",
        course_name="Data Structures",
        source_file="cst201.txt",
        units=[
            SyllabusUnit(1, "Linear Structures", 8, ["Linked list operations", "Stack infix to postfix conversion"]),
            SyllabusUnit(2, "Trees and Graphs", 10, ["AVL tree rotations", "Dijkstra shortest path algorithm"]),
            SyllabusUnit(3, "Hashing", 6, ["Hash collision resolution chaining linear probing"]),
        ],
    )

    paper_2022 = [
        """
        P.T.O.
        Q.1 (a) Explain AVL tree rotations with an example insertion sequence. [8 Marks]
        (b) Apply Dijkstra shortest path algorithm on a weighted graph. (7 Marks)
        OR
        Q.2 (a) Convert an infix expression to postfix using a stack. [5 Marks]
        (b) Explain linear probing and chaining in hash tables. [5 Marks]
        """
    ]
    paper_2024 = [
        """
        Q.1 (a) Explain AVL tree rotations with an example insertion sequence. [8 Marks]
        (b) Write an algorithm for Dijkstra shortest path in a directed graph. [7 Marks]
        Q.2 (a) Compare singly and doubly linked list operations. [5 Marks]
        """
    ]

    qs_2022 = split_questions(paper_2022, "p2022", "be__ds", 2022, "Summer", "Regular")
    qs_2024 = split_questions(paper_2024, "p2024", "be__ds", 2024, "Summer", "Regular")
    assert len(qs_2022) == 4
    assert qs_2022[0].label == "Q1(a)"
    assert qs_2022[0].marks == 8.0
    assert qs_2022[1].marks == 7.0

    all_qs = qs_2022 + qs_2024
    backend = TextSimilarityBackend()
    analytics = analyze_course_questions(all_qs, syllabus, backend)

    unit2_stat = next(u for u in analytics["unit_stats"] if u["unit_number"] == 2)
    assert unit2_stat["weightage_tier"] == "High"
    assert unit2_stat["marks_share_pct"] >= 50.0
    assert len(analytics["repeated_clusters"]) >= 1
    assert any(c["repeat_count"] == 2 and 2022 in c["years"] and 2024 in c["years"] for c in analytics["repeated_clusters"])


def test_split_questions_real_rbu_format_multiline_and_co_marks():
    real_rbu_page = """
    KVLU/MW - 25 / 5614
    RAMDEOBABA UNIVERSITY, NAGPUR
    Course Code : 24EE07HT0301
    Time : 3 Hours ] [ Max. Marks : 50
    Instructions to Candidates :-
    (1) Due credit will be given to neatness.
    (2) Use of non-programmable calculator is permitted.
    1.
    (a)
    Compare Electric Vehicle with Conventional Vehicle.
    5(CO1/L2)
    (b) Explain the current Electric Vehicle policies and emissions. 5(CO1/L2)
    OR
    2.
    (a) Find the tractive efforts for the following vehicles at velocity V1.
    10(CO2/L3)
    """
    qs = split_questions([real_rbu_page], "rbu1", "be__ev", 2025, "Winter", "Make-Up")
    assert len(qs) == 3
    assert qs[0].label == "Q1(a)"
    assert qs[0].marks == 5.0
    assert "Compare Electric Vehicle" in qs[0].text
    assert qs[1].label == "Q1(b)"
    assert qs[1].marks == 5.0
    assert qs[2].label == "Q2(a)"
    assert qs[2].marks == 10.0

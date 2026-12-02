import { useEffect, useMemo, useRef, useState } from "react";
import { applySearchHighlights } from "../lib/highlight";
import type { CourseDetail } from "../lib/types";

interface Props {
  course: CourseDetail;
  globalQuery: string;
  onlyHighWeightage: boolean;
  onlyRepeated: boolean;
}

export function CourseDetailView({
  course,
  globalQuery,
  onlyHighWeightage,
  onlyRepeated,
}: Props) {
  const [selectedUnit, setSelectedUnit] = useState<string>("all");
  const [selectedTopic, setSelectedTopic] = useState<string>("all");
  const [selectedYear, setSelectedYear] = useState<string>("all");
  const [selectedExamType, setSelectedExamType] = useState<string>("all");
  const questionsRef = useRef<HTMLUListElement | null>(null);

  useEffect(() => {
    setSelectedUnit("all");
    setSelectedTopic("all");
    setSelectedYear("all");
    setSelectedExamType("all");
  }, [course.course_id]);

  const allTopics = useMemo(() => {
    const set = new Set<string>();
    for (const q of course.questions) {
      if (q.topic) set.add(q.topic);
    }
    return Array.from(set).sort();
  }, [course.questions]);

  const filteredQuestions = useMemo(() => {
    const qLower = globalQuery.trim().toLowerCase();
    return course.questions.filter((q) => {
      if (selectedUnit !== "all" && String(q.unit_number) !== selectedUnit) return false;
      if (selectedTopic !== "all" && q.topic !== selectedTopic) return false;
      if (selectedYear !== "all" && String(q.year) !== selectedYear) return false;
      if (selectedExamType !== "all" && q.exam_type !== selectedExamType) return false;
      if (onlyHighWeightage && q.weightage_tier !== "High") return false;
      if (onlyRepeated && q.repeat_count < 2) return false;
      if (qLower) {
        const hay = `${q.label} ${q.text} ${q.topic || ""} ${q.unit_title || ""}`.toLowerCase();
        if (!hay.includes(qLower)) return false;
      }
      return true;
    });
  }, [course.questions, selectedUnit, selectedTopic, selectedYear, selectedExamType, onlyHighWeightage, onlyRepeated, globalQuery]);

  const filteredPapers = useMemo(() => {
    return course.papers.filter((p) => {
      if (selectedYear !== "all" && String(p.year) !== selectedYear) return false;
      if (selectedExamType !== "all" && p.exam_type !== selectedExamType) return false;
      return true;
    });
  }, [course.papers, selectedYear, selectedExamType]);

  useEffect(() => {
    applySearchHighlights(questionsRef.current, globalQuery);
  }, [filteredQuestions, globalQuery]);

  return (
    <section aria-labelledby="course-detail-heading">
      <div className="panel">
        <div className="badge-row">
          <span className="badge">{course.program}</span>
          {course.course_codes.map((code) => (
            <span key={code} className="badge">
              {code}
            </span>
          ))}
          {course.semesters.map((sem) => (
            <span key={sem} className="badge">
              Sem {sem}
            </span>
          ))}
        </div>
        <h2 id="course-detail-heading">{course.course_name}</h2>
        <p className="muted">
          Branches: {course.branches.join(", ")} · {course.paper_count} papers · {course.question_count} extracted questions
        </p>

        {course.unit_stats.length > 0 && (
          <div style={{ marginBlockStart: "1rem" }}>
            <h3>Syllabus Unit Weightage Breakdown</h3>
            {course.unit_stats.map((u) => (
              <div key={u.unit_number} className="unit-bar-row">
                <div className="unit-bar-head">
                  <span>
                    <strong>Unit {u.unit_number}:</strong> {u.unit_title}
                  </span>
                  <span className="badge-row">
                    <span
                      className={`badge ${
                        u.weightage_tier === "High"
                          ? "high"
                          : u.weightage_tier === "Medium"
                            ? "medium"
                            : ""
                      }`}
                    >
                      {u.weightage_tier} Weightage
                    </span>
                    <span className="badge">
                      {u.marks_share_pct}% marks ({u.question_count} qs in {u.papers_appeared} papers)
                    </span>
                  </span>
                </div>
                <progress
                  aria-label={`Unit ${u.unit_number} marks share`}
                  value={u.marks_share_pct}
                  max={100}
                />
              </div>
            ))}
          </div>
        )}

        {course.repeated_clusters.length > 0 && (
          <div style={{ marginBlockStart: "1rem" }}>
            <h3>Frequently Repeated Questions ({course.repeated_clusters.length})</h3>
            {course.repeated_clusters.slice(0, 10).map((cluster) => (
              <details key={cluster.cluster_id}>
                <summary>
                  Asked {cluster.repeat_count}x ({cluster.years.join(", ") || "Multiple years"}) —{" "}
                  {cluster.representative_text.slice(0, 110)}
                  {cluster.representative_text.length > 110 ? "..." : ""}
                </summary>
                <p>{cluster.representative_text}</p>
                {cluster.topic && (
                  <p className="muted">
                    Unit {cluster.unit_number} · Topic: {cluster.topic}
                  </p>
                )}
              </details>
            ))}
          </div>
        )}
      </div>

      <div className="panel">
        <h3>OCR PDF Papers ({filteredPapers.length})</h3>
        {filteredPapers.length === 0 ? (
          <p className="muted">No papers match the active year/exam filter.</p>
        ) : (
          <ul className="paper-list">
            {filteredPapers.map((paper) => (
              <li key={paper.paper_id} className="item-card">
                <div className="unit-bar-head">
                  <div>
                    <strong>
                      {paper.year || "Year N/A"} · {paper.session} · {paper.exam_type}
                    </strong>
                    <p className="muted">
                      {paper.course_code ? `${paper.course_code} · ` : ""}
                      {paper.branch}
                      {paper.max_marks ? ` · Max Marks: ${paper.max_marks}` : ""}
                      {` · ${paper.pages} pages · ${paper.question_count} questions`}
                    </p>
                    {paper.asset_filename && (
                      <p className="muted" style={{ fontSize: "0.78rem", wordBreak: "break-all" }}>
                        {paper.asset_filename}
                      </p>
                    )}
                  </div>
                  {paper.pdf_url ? (
                    <a
                      className="btn primary"
                      href={paper.pdf_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Open OCR PDF ({paper.year || "Archive"} {paper.session})
                    </a>
                  ) : (
                    <span className="badge">Pending Release Upload</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="panel">
        <h3>Extracted Questions ({filteredQuestions.length})</h3>
        <div className="search-grid">
          <div className="field">
            <label htmlFor="filter-unit">Syllabus Unit</label>
            <select
              id="filter-unit"
              value={selectedUnit}
              onChange={(e) => setSelectedUnit(e.target.value)}
            >
              <option value="all">All units</option>
              {course.unit_stats.map((u) => (
                <option key={u.unit_number} value={String(u.unit_number)}>
                  Unit {u.unit_number}: {u.unit_title} ({u.weightage_tier})
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="filter-topic">Syllabus Topic</label>
            <select
              id="filter-topic"
              value={selectedTopic}
              onChange={(e) => setSelectedTopic(e.target.value)}
            >
              <option value="all">All topics</option>
              {allTopics.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="filter-c-year">Year</label>
            <select
              id="filter-c-year"
              value={selectedYear}
              onChange={(e) => setSelectedYear(e.target.value)}
            >
              <option value="all">All years</option>
              {course.years.map((y) => (
                <option key={y} value={String(y)}>
                  {y}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="filter-c-exam">Exam Type</label>
            <select
              id="filter-c-exam"
              value={selectedExamType}
              onChange={(e) => setSelectedExamType(e.target.value)}
            >
              <option value="all">Regular &amp; Make-Up</option>
              <option value="Regular">Regular</option>
              <option value="Make-Up">Make-Up</option>
              <option value="Mid-Sem">Mid-Sem</option>
            </select>
          </div>
        </div>

        <ul ref={questionsRef} className="question-list" style={{ marginBlockStart: "1rem" }}>
          {filteredQuestions.map((q) => (
            <li key={q.question_id} className="item-card">
              <div className="badge-row">
                <span className="badge">{q.label}</span>
                {q.year && <span className="badge">{q.year} {q.session}</span>}
                <span className="badge">{q.exam_type}</span>
                {q.marks !== null && <span className="badge">{q.marks} Marks</span>}
                {q.unit_number !== null && (
                  <span
                    className={`badge ${
                      q.weightage_tier === "High"
                        ? "high"
                        : q.weightage_tier === "Medium"
                          ? "medium"
                          : ""
                    }`}
                  >
                    Unit {q.unit_number} · {q.weightage_tier}
                  </span>
                )}
                {q.repeat_count >= 2 && (
                  <span className="badge high">
                    Repeated {q.repeat_count}x ({q.repeat_years.join(", ")})
                  </span>
                )}
              </div>
              <p style={{ marginBlock: "0.5rem 0.2rem" }}>{q.text}</p>
              {q.topic && <p className="muted">Matched topic: {q.topic}</p>}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

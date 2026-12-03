import { useEffect, useMemo, useRef, useState } from "react";
import { formatProgramLabel, inlinePdfUrl, plural } from "../lib/config";
import { applySearchHighlights } from "../lib/highlight";
import type { CourseDetail, PaperRecord } from "../lib/types";

interface Props {
  course: CourseDetail;
  globalQuery: string;
  globalYear: string;
  onlyHighWeightage: boolean;
  onlyRepeated: boolean;
  onOpenPdf: (paper: PaperRecord) => void;
}

type StudyTab = "prep" | "papers" | "syllabus" | "bank";

export function CourseDetailView({
  course,
  globalQuery,
  globalYear,
  onlyHighWeightage,
  onlyRepeated,
  onOpenPdf,
}: Props) {
  const [activeTab, setActiveTab] = useState<StudyTab>("prep");
  const [selectedUnit, setSelectedUnit] = useState<string>("all");
  const [selectedTopic, setSelectedTopic] = useState<string>("all");
  const [selectedYear, setSelectedYear] = useState<string>(globalYear);
  const [selectedExamType, setSelectedExamType] = useState<string>("all");
  const [selectedPaperIdx, setSelectedPaperIdx] = useState<number>(0);
  const [bankQuery, setBankQuery] = useState<string>("");
  const [localHighOnly, setLocalHighOnly] = useState<boolean>(false);
  const [localRepeatedOnly, setLocalRepeatedOnly] = useState<boolean>(false);
  const questionsRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setSelectedUnit("all");
    setSelectedTopic("all");
    setSelectedYear(globalYear);
    setSelectedExamType("all");
    setSelectedPaperIdx(0);
    setBankQuery("");
    setLocalHighOnly(false);
    setLocalRepeatedOnly(false);
  }, [course.course_id, globalYear]);

  const yearEntries = useMemo(() => {
    const counts = new Map<number, number>();
    for (const p of course.papers) {
      if (typeof p.year === "number") {
        counts.set(p.year, (counts.get(p.year) ?? 0) + 1);
      }
    }
    return Array.from(counts.entries()).sort((a, b) => a[0] - b[0]);
  }, [course.papers]);

  const maxYearCount = useMemo(
    () => Math.max(1, ...yearEntries.map(([, count]) => count)),
    [yearEntries]
  );

  const unitStatByNumber = useMemo(() => {
    const map = new Map<number, (typeof course.unit_stats)[number]>();
    for (const stat of course.unit_stats) {
      map.set(stat.unit_number, stat);
    }
    return map;
  }, [course.unit_stats]);

  const sortedUnits = useMemo(
    () => [...course.unit_stats].sort((a, b) => b.marks_share_pct - a.marks_share_pct),
    [course.unit_stats]
  );

  const paperById = useMemo(() => {
    const map = new Map<string, PaperRecord>();
    for (const p of course.papers) {
      map.set(p.paper_id, p);
    }
    return map;
  }, [course.papers]);

  const questionById = useMemo(() => {
    const map = new Map<string, (typeof course.questions)[number]>();
    for (const q of course.questions) {
      map.set(q.question_id, q);
    }
    return map;
  }, [course.questions]);

  const allTopics = useMemo(() => {
    const set = new Set<string>();
    for (const q of course.questions) {
      if (q.topic) set.add(q.topic);
    }
    return Array.from(set).sort();
  }, [course.questions]);

  const filteredPapers = useMemo(() => {
    return course.papers.filter((p) => {
      if (selectedYear !== "all" && String(p.year) !== selectedYear) return false;
      if (selectedExamType !== "all" && p.exam_type !== selectedExamType) return false;
      return true;
    });
  }, [course.papers, selectedYear, selectedExamType]);

  const filteredClusters = useMemo(() => {
    if (selectedYear === "all") return course.repeated_clusters;
    const yr = Number(selectedYear);
    return course.repeated_clusters.filter((c) => c.years.includes(yr));
  }, [course.repeated_clusters, selectedYear]);

  const effectiveBankQuery = (bankQuery.trim() || globalQuery.trim()).toLowerCase();

  const filteredQuestions = useMemo(() => {
    return course.questions.filter((q) => {
      if (selectedUnit !== "all" && String(q.unit_number) !== selectedUnit) return false;
      if (selectedTopic !== "all" && q.topic !== selectedTopic) return false;
      if (selectedYear !== "all" && String(q.year) !== selectedYear) return false;
      if (selectedExamType !== "all" && q.exam_type !== selectedExamType) return false;
      if ((onlyHighWeightage || localHighOnly) && q.weightage_tier !== "High") return false;
      if ((onlyRepeated || localRepeatedOnly) && q.repeat_count < 2) return false;
      if (effectiveBankQuery) {
        const hay = `${q.label} ${q.text} ${q.topic || ""} ${q.unit_title || ""}`.toLowerCase();
        if (!hay.includes(effectiveBankQuery)) return false;
      }
      return true;
    });
  }, [
    course.questions,
    selectedUnit,
    selectedTopic,
    selectedYear,
    selectedExamType,
    onlyHighWeightage,
    localHighOnly,
    onlyRepeated,
    localRepeatedOnly,
    effectiveBankQuery,
  ]);

  useEffect(() => {
    if (activeTab === "bank") {
      applySearchHighlights(questionsRef.current, bankQuery.trim() || globalQuery.trim());
    }
  }, [activeTab, filteredQuestions, bankQuery, globalQuery]);

  const activePaper = filteredPapers[selectedPaperIdx] ?? filteredPapers[0] ?? null;
  const syllabusUnits = course.syllabus?.units ?? [];
  const primaryCodes = course.course_codes.slice(0, 3);
  const extraCodes = course.course_codes.slice(3);
  const topUnit = sortedUnits[0] ?? null;
  const peakYear = useMemo(() => {
    if (!yearEntries.length) return null;
    return [...yearEntries].sort((a, b) => b[1] - a[1] || b[0] - a[0])[0];
  }, [yearEntries]);

  return (
    <section className="study-canvas" aria-labelledby="course-detail-heading">
      <div className="studio-hero">
        <div className="hero-top">
          <div className="crumb">
            <span>{formatProgramLabel(course.program)}</span>
            {course.branches.length > 0 && (
              <>
                <span aria-hidden="true">/</span>
                <span>{course.branches.join(" · ")}</span>
              </>
            )}
            {course.semesters.length > 0 && (
              <>
                <span aria-hidden="true">/</span>
                <span className="tabular">Sem {course.semesters.join(", ")}</span>
              </>
            )}
            <span aria-hidden="true">/</span>
            <span className="tabular">
              {plural(course.paper_count, "paper")} · {course.question_count.toLocaleString()} questions
            </span>
          </div>

          <span className={`status-badge ${course.has_syllabus ? "status-badge--ok" : "status-badge--muted"}`}>
            {course.has_syllabus
              ? `✓ ${course.syllabus?.course_code || "Syllabus"} Mapped`
              : "PYQ Archive"}
          </span>
        </div>

        <div className="hero-grid">
          <div style={{ minWidth: 0 }}>
            <h2 id="course-detail-heading" className="hero-title">
              {course.course_name}
            </h2>
            {course.course_codes.length > 0 && (
              <div className="code-strip">
                {primaryCodes.map((code) => (
                  <span key={code} className="code-pill">
                    {code}
                  </span>
                ))}
                {extraCodes.length > 0 && (
                  <details className="more-codes">
                    <summary>+{extraCodes.length} equivalent codes</summary>
                    <div className="more-codes-body">
                      {extraCodes.map((code) => (
                        <span key={code} className="code-pill">
                          {code}
                        </span>
                      ))}
                    </div>
                  </details>
                )}
              </div>
            )}
          </div>

          {yearEntries.length > 0 && (
            <div className="year-spark-card">
              <div className="spark-head">
                <span>Exam Years (tap to filter)</span>
                {selectedYear !== "all" && (
                  <button
                    type="button"
                    className="clear-btn"
                    onClick={() => setSelectedYear("all")}
                  >
                    All yrs
                  </button>
                )}
              </div>
              <div className="spark-bars" role="group" aria-label="Filter by exam year">
                {yearEntries.map(([yr, count]) => {
                  const barHeight = Math.max(7, Math.round((count / maxYearCount) * 28));
                  const pressed = selectedYear === String(yr);
                  return (
                    <button
                      key={yr}
                      type="button"
                      className="spark-col"
                      aria-pressed={pressed}
                      title={`${yr}: ${plural(count, "paper")}`}
                      onClick={() => setSelectedYear(pressed ? "all" : String(yr))}
                    >
                      <span className="spark-bar" style={{ height: `${barHeight}px` }} />
                      <span className="spark-yr">{String(yr).slice(-2)}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        <div className="studio-tabs" role="tablist" aria-label="Course study views">
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === "prep"}
            onClick={() => setActiveTab("prep")}
          >
            Exam Prep <span className="tab-count tabular">{filteredClusters.length}</span>
          </button>
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === "papers"}
            onClick={() => setActiveTab("papers")}
          >
            Question Papers <span className="tab-count tabular">{filteredPapers.length}</span>
          </button>
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === "syllabus"}
            onClick={() => setActiveTab("syllabus")}
          >
            Syllabus Units <span className="tab-count tabular">{syllabusUnits.length}</span>
          </button>
          <button
            type="button"
            className="tab-btn"
            role="tab"
            aria-selected={activeTab === "bank"}
            onClick={() => setActiveTab("bank")}
          >
            Question Bank <span className="tab-count tabular">{filteredQuestions.length}</span>
          </button>
        </div>
      </div>

      <div className="studio-body">
        {selectedYear !== "all" && (
          <div className="active-year-banner">
            <span>
              Filtered to <strong>{selectedYear}</strong> exam papers &amp; questions
            </span>
            <button type="button" className="btn-ghost" onClick={() => setSelectedYear("all")}>
              Show all years
            </button>
          </div>
        )}

        {activeTab === "prep" && (
          <>
            {course.unit_stats.length > 0 ? (
              <div className="prep-top-grid">
                <div className="section-panel">
                  <div className="panel-title-row">
                    <h3 className="panel-heading">Unit Weightage Blueprint</h3>
                    <span className="muted-text">Tap unit to practice</span>
                  </div>
                  <div className="unit-bars">
                    {course.unit_stats.map((u) => (
                      <button
                        key={u.unit_number}
                        type="button"
                        className="unit-row-btn"
                        onClick={() => {
                          setSelectedUnit(String(u.unit_number));
                          setActiveTab("bank");
                        }}
                      >
                        <div className="unit-row-head">
                          <span className="unit-name">
                            Unit {u.unit_number} · {u.unit_title}
                          </span>
                          <span className="unit-share tabular">
                            <strong>{u.marks_share_pct.toFixed(1)}%</strong> ·{" "}
                            {u.papers_appeared_pct.toFixed(0)}% papers
                          </span>
                        </div>
                        <div className="meter-track">
                          <div
                            className={`meter-fill ${u.weightage_tier === "High" ? "meter-fill--high" : ""}`}
                            style={{ width: `${Math.min(100, Math.max(4, u.marks_share_pct * 1.9))}%` }}
                          />
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="section-panel" style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                  <h3 className="panel-heading">Study Focus Radar</h3>
                  <div className="radar-stats">
                    {topUnit && (
                      <div className="radar-item">
                        <div className="radar-label">Highest Weightage Unit</div>
                        <div className="radar-val">
                          Unit {topUnit.unit_number} ({topUnit.marks_share_pct.toFixed(1)}% of marks)
                        </div>
                      </div>
                    )}
                    {peakYear && (
                      <div className="radar-item">
                        <div className="radar-label">Peak Exam Volume</div>
                        <div className="radar-val tabular">
                          {peakYear[0]} ({plural(peakYear[1], "paper")})
                        </div>
                      </div>
                    )}
                    <div className="radar-item">
                      <div className="radar-label">Cross-Branch Coverage</div>
                      <div className="radar-val">{course.branches.join(" · ") || "General"}</div>
                    </div>
                  </div>
                  {course.papers.length > 0 && (
                    <button
                      type="button"
                      className="cta-primary"
                      onClick={() => {
                        setSelectedPaperIdx(0);
                        setActiveTab("papers");
                      }}
                    >
                      Open Latest {course.papers[0].year || "Exam"} Paper →
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div className="section-panel empty-syl-row">
                <div>
                  <div style={{ fontWeight: 700, fontSize: "14px" }}>
                    Syllabus PDF not mapped for this course yet
                  </div>
                  <div className="muted-text" style={{ marginTop: "2px" }}>
                    Explore recurring question clusters, OCR text previews, and PDFs across{" "}
                    {plural(course.paper_count, "paper")}.
                  </div>
                </div>
                {course.papers.length > 0 && (
                  <button
                    type="button"
                    className="cta-primary"
                    style={{ width: "auto", paddingInline: "16px" }}
                    onClick={() => {
                      setSelectedPaperIdx(0);
                      setActiveTab("papers");
                    }}
                  >
                    Open Latest {course.papers[0].year || "Exam"} Paper →
                  </button>
                )}
              </div>
            )}

            <div>
              <div className="panel-title-row">
                <h3 className="panel-heading">Frequently Repeated Questions</h3>
                <span className="muted-text">{plural(filteredClusters.length, "cluster")}</span>
              </div>
              {filteredClusters.length === 0 ? (
                <div className="section-panel muted-text">
                  No multi-year repeat clusters match the current year selection. Check Question Papers or Question Bank.
                </div>
              ) : (
                <div className="q-stream">
                  {filteredClusters.slice(0, 15).map((cluster) => (
                    <article key={cluster.cluster_id} className="q-card">
                      <div className="q-meta">
                        <div className="q-tags">
                          <span className="repeat-pill tabular">Asked {cluster.repeat_count}×</span>
                          {cluster.unit_number !== null && (
                            <span className="soft-pill">Unit {cluster.unit_number}</span>
                          )}
                          {cluster.topic && <span className="soft-pill">{cluster.topic}</span>}
                          {cluster.years.length > 0 && (
                            <span className="soft-pill tabular">{cluster.years.join(", ")}</span>
                          )}
                        </div>
                      </div>
                      <p className="q-prose">{cluster.representative_text}</p>
                      {cluster.question_ids.length > 0 && (
                        <details className="q-appearances">
                          <summary>
                            ▸ Appeared {cluster.question_ids.length} times across exam papers
                          </summary>
                          <div className="appearances-list">
                            {cluster.question_ids.slice(0, 8).map((qid) => {
                              const q = questionById.get(qid);
                              const p = q ? paperById.get(q.paper_id) : undefined;
                              if (!q) return null;
                              return (
                                <div key={qid}>
                                  • {q.year || "N/A"} {q.session} ({q.exam_type})
                                  {p?.course_code ? ` · ${p.course_code}` : ""} · {q.label}
                                  {q.marks !== null ? ` (${q.marks}M)` : ""}
                                </div>
                              );
                            })}
                          </div>
                        </details>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </div>
          </>
        )}

        {activeTab === "papers" && (
          <>
            {filteredPapers.length === 0 ? (
              <div className="section-panel muted-text">
                No papers match the active year/exam filter.
              </div>
            ) : (
              <div className="papers-split">
                <div className="paper-list">
                  {filteredPapers.map((paper, idx) => {
                    const isSelected = activePaper?.paper_id === paper.paper_id;
                    const viewerUrl = inlinePdfUrl(paper.pdf_url);
                    return (
                      <article
                        key={paper.paper_id}
                        className={`paper-card ${isSelected ? "is-selected" : ""}`}
                      >
                        <div className="paper-card-top">
                          <span className="paper-session-title tabular">
                            {paper.year || "Year N/A"} {paper.session} · {paper.exam_type}
                          </span>
                          {paper.course_code && <span className="code-tag">{paper.course_code}</span>}
                        </div>
                        <div className="muted-text tabular">
                          {[
                            paper.branch,
                            paper.semester ? `Sem ${paper.semester}` : null,
                            paper.max_marks ? `${paper.max_marks} Marks` : null,
                            paper.duration,
                            `${paper.pages} pages`,
                            plural(paper.question_count, "question"),
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </div>
                        {paper.asset_filename && (
                          <div className="muted-text mono" style={{ fontSize: "12px", overflowWrap: "anywhere" }}>
                            {paper.asset_filename}
                          </div>
                        )}
                        <div className="paper-actions">
                          {paper.pdf_url ? (
                            <>
                              <button
                                type="button"
                                className="cta-primary"
                                style={{ width: "auto", paddingInline: "13px", minHeight: "34px" }}
                                onClick={() => onOpenPdf(paper)}
                              >
                                View PDF in Browser
                              </button>
                              <a
                                className="btn-ghost"
                                href={viewerUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                New Tab ↗
                              </a>
                            </>
                          ) : (
                            <span className="soft-pill">Pending Release Upload</span>
                          )}
                          {paper.full_text_excerpt && (
                            <button
                              type="button"
                              className={`btn-ghost ${isSelected ? "is-active" : ""}`}
                              onClick={() => setSelectedPaperIdx(idx)}
                            >
                              {isSelected ? "Reading OCR" : "Preview OCR"}
                            </button>
                          )}
                        </div>
                      </article>
                    );
                  })}
                </div>

                {activePaper && (
                  <aside className="ocr-sheet" aria-label="OCR Exam Paper Preview">
                    <div className="ocr-sheet-head">
                      <strong className="mono">
                        {[activePaper.course_code, activePaper.year, activePaper.session]
                          .filter(Boolean)
                          .join(" · ")}
                      </strong>
                      {activePaper.pdf_url && (
                        <button
                          type="button"
                          className="btn-ghost"
                          onClick={() => onOpenPdf(activePaper)}
                        >
                          Open Native PDF
                        </button>
                      )}
                    </div>
                    <pre className="ocr-sheet-body">
                      {activePaper.full_text_excerpt || "OCR text preview unavailable for this paper."}
                    </pre>
                  </aside>
                )}
              </div>
            )}
          </>
        )}

        {activeTab === "syllabus" && (
          <>
            {syllabusUnits.length === 0 ? (
              <div className="section-panel muted-text">
                No structured syllabus PDF matched {course.course_name}. Use <strong>Exam Prep</strong> or{" "}
                <strong>Question Papers</strong> to review exam patterns.
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                {syllabusUnits.map((unit) => {
                  const stat = unitStatByNumber.get(unit.unit_number);
                  return (
                    <details key={unit.unit_number} className="syl-card" open={unit.unit_number <= 2}>
                      <summary>
                        <span>
                          Unit {unit.unit_number}: {unit.title}
                        </span>
                        {stat && (
                          <span className="soft-pill tabular">
                            {stat.marks_share_pct.toFixed(1)}% weightage · {stat.question_count} Qs
                          </span>
                        )}
                      </summary>
                      <div className="syl-body">
                        {unit.topics.length > 0 && (
                          <div className="topic-chips">
                            {unit.topics.map((topic) => (
                              <span key={topic} className="soft-pill">
                                {topic}
                              </span>
                            ))}
                          </div>
                        )}
                        {unit.raw_text && (
                          <p className="muted-text" style={{ margin: 0, lineHeight: 1.6 }}>
                            {unit.raw_text}
                          </p>
                        )}
                        <div>
                          <button
                            type="button"
                            className="btn-ghost"
                            onClick={() => {
                              setSelectedUnit(String(unit.unit_number));
                              setActiveTab("bank");
                            }}
                          >
                            View Unit {unit.unit_number} Questions →
                          </button>
                        </div>
                      </div>
                    </details>
                  );
                })}
              </div>
            )}
          </>
        )}

        {activeTab === "bank" && (
          <>
            <div className="bank-toolbar">
              <label htmlFor="bank-search-input" className="sr-only">
                Filter questions inside course
              </label>
              <input
                id="bank-search-input"
                className="bank-input"
                type="search"
                value={bankQuery}
                onChange={(e) => setBankQuery(e.target.value)}
                placeholder={`Filter ${course.question_count.toLocaleString()} extracted questions...`}
              />

              {course.unit_stats.length > 0 && (
                <select
                  aria-label="Filter by syllabus unit"
                  className="field-select"
                  style={{ width: "auto", minWidth: "135px" }}
                  value={selectedUnit}
                  onChange={(e) => setSelectedUnit(e.target.value)}
                >
                  <option value="all">All Units</option>
                  {course.unit_stats.map((u) => (
                    <option key={u.unit_number} value={String(u.unit_number)}>
                      Unit {u.unit_number} ({u.weightage_tier})
                    </option>
                  ))}
                </select>
              )}

              {allTopics.length > 0 && (
                <select
                  aria-label="Filter by syllabus topic"
                  className="field-select"
                  style={{ width: "auto", maxWidth: "220px" }}
                  value={selectedTopic}
                  onChange={(e) => setSelectedTopic(e.target.value)}
                >
                  <option value="all">All Topics</option>
                  {allTopics.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              )}

              <select
                aria-label="Filter by exam type"
                className="field-select"
                style={{ width: "auto", minWidth: "125px" }}
                value={selectedExamType}
                onChange={(e) => setSelectedExamType(e.target.value)}
              >
                <option value="all">All Exams</option>
                <option value="Regular">Regular</option>
                <option value="Make-Up">Make-Up</option>
                <option value="Mid-Sem">Mid-Sem</option>
              </select>

              <button
                type="button"
                className="toggle-chip"
                aria-pressed={localHighOnly}
                onClick={() => setLocalHighOnly((v) => !v)}
              >
                High Weightage
              </button>

              <button
                type="button"
                className="toggle-chip"
                aria-pressed={localRepeatedOnly}
                onClick={() => setLocalRepeatedOnly((v) => !v)}
              >
                Repeated 2+
              </button>
            </div>

            <div ref={questionsRef} className="q-stream">
              {filteredQuestions.length === 0 ? (
                <div className="section-panel muted-text">
                  No extracted questions match this filter combination.
                </div>
              ) : (
                filteredQuestions.map((q) => {
                  const sourcePaper = paperById.get(q.paper_id);
                  return (
                    <article
                      key={q.question_id}
                      className="q-card"
                      style={{ borderLeftColor: "var(--line-strong)" }}
                    >
                      <div className="q-meta">
                        <div className="q-tags">
                          <span className="code-tag">{q.label}</span>
                          {q.year && (
                            <span className="soft-pill tabular">
                              {q.year} {q.session} · {q.exam_type}
                            </span>
                          )}
                          {q.unit_number !== null && (
                            <span className="soft-pill">
                              Unit {q.unit_number} · {q.weightage_tier}
                            </span>
                          )}
                          {q.repeat_count >= 2 && (
                            <span className="repeat-pill tabular">{q.repeat_count}× Repeated</span>
                          )}
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                          {q.marks !== null && (
                            <span className="mono muted-text">{q.marks} Marks</span>
                          )}
                          {sourcePaper?.pdf_url && (
                            <button
                              type="button"
                              className="clear-btn"
                              onClick={() => onOpenPdf(sourcePaper)}
                            >
                              PDF ↗
                            </button>
                          )}
                        </div>
                      </div>
                      <p className="q-prose">{q.text}</p>
                      {q.topic && <div className="muted-text">Topic: {q.topic}</div>}
                    </article>
                  );
                })
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
}

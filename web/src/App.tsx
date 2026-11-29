import { useEffect, useMemo, useState } from "react";
import { CourseDetailView } from "./components/CourseDetailView";
import { StatusBanner } from "./components/StatusBanner";
import { ThemeToggle } from "./components/ThemeToggle";
import { dataUrl } from "./lib/config";
import { searchPagefind, type PagefindHit } from "./lib/pagefind";
import type { CatalogIndex, CourseDetail } from "./lib/types";

export function App() {
  const [catalog, setCatalog] = useState<CatalogIndex | null>(null);
  const [loadError, setLoadError] = useState<string>("");

  const [query, setQuery] = useState<string>("");
  const [pagefindHits, setPagefindHits] = useState<PagefindHit[] | null>(null);
  const [program, setProgram] = useState<string>("all");
  const [branch, setBranch] = useState<string>("all");
  const [semester, setSemester] = useState<string>("all");
  const [year, setYear] = useState<string>("all");
  const [onlyHighWeightage, setOnlyHighWeightage] = useState<boolean>(false);
  const [onlyRepeated, setOnlyRepeated] = useState<boolean>(false);
  const [onlyWithSyllabus, setOnlyWithSyllabus] = useState<boolean>(false);

  const [selectedCourseId, setSelectedCourseId] = useState<string>("");
  const [courseDetail, setCourseDetail] = useState<CourseDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState<boolean>(false);

  useEffect(() => {
    let active = true;
    fetch(dataUrl("data/catalog.json"))
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<CatalogIndex>;
      })
      .then((data) => {
        if (!active) return;
        setCatalog(data);
        if (data.courses.length > 0) {
          setSelectedCourseId(data.courses[0].course_id);
        }
      })
      .catch((err) => {
        if (active) setLoadError(String(err));
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setPagefindHits(null);
      return;
    }
    const timer = window.setTimeout(() => {
      void searchPagefind(trimmed).then((hits) => setPagefindHits(hits));
    }, 180);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    if (!selectedCourseId) {
      setCourseDetail(null);
      return;
    }
    let active = true;
    setLoadingDetail(true);
    fetch(dataUrl(`data/courses/${selectedCourseId}.json`))
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<CourseDetail>;
      })
      .then((detail) => {
        if (!active) return;
        setCourseDetail(detail);
        document.title = `${detail.course_name} | Campus PYQ Archive`;
      })
      .catch(() => {
        if (active) setCourseDetail(null);
      })
      .finally(() => {
        if (active) setLoadingDetail(false);
      });
    return () => {
      active = false;
    };
  }, [selectedCourseId]);

  const branchOptions = useMemo(() => {
    if (!catalog) return [];
    if (program === "all") return catalog.facets.branches;
    const set = new Set<string>();
    for (const c of catalog.courses) {
      if (c.program === program) {
        c.branches.forEach((b) => set.add(b));
      }
    }
    return Array.from(set).sort();
  }, [catalog, program]);

  const filteredCourses = useMemo(() => {
    if (!catalog) return [];
    const hitIds = pagefindHits ? new Set(pagefindHits.map((h) => h.courseId)) : null;
    const qLower = query.trim().toLowerCase();

    return catalog.courses.filter((c) => {
      if (program !== "all" && c.program !== program) return false;
      if (branch !== "all" && !c.branches.includes(branch)) return false;
      if (semester !== "all" && !c.semesters.includes(Number(semester))) return false;
      if (year !== "all" && !c.years.includes(Number(year))) return false;
      if (onlyWithSyllabus && !c.has_syllabus) return false;
      if (onlyHighWeightage && c.high_weightage_units.length === 0) return false;
      if (onlyRepeated && c.repeated_cluster_count === 0) return false;

      if (qLower.length >= 2) {
        if (hitIds && hitIds.has(c.course_id)) return true;
        const metaHay = `${c.course_name} ${c.course_codes.join(" ")} ${c.topics.join(" ")} ${c.branches.join(" ")}`.toLowerCase();
        return metaHay.includes(qLower);
      }
      return true;
    });
  }, [catalog, pagefindHits, query, program, branch, semester, year, onlyWithSyllabus, onlyHighWeightage, onlyRepeated]);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      <header className="site-header">
        <div className="header-brand">
          <h1>Campus PYQ Archive</h1>
          <p className="muted">
            OCR-searchable previous year papers, syllabus topic filters, and unit weightage insights
          </p>
        </div>
        <div className="header-actions">
          <StatusBanner />
          <ThemeToggle />
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        <section className="panel" aria-label="Search and filter papers">
          <search>
            <form onSubmit={(e) => e.preventDefault()}>
              <div className="search-grid">
                <div className="field field-full">
                  <label htmlFor="global-search">
                    Search across OCR text, questions, course codes, or syllabus topics
                  </label>
                  <input
                    id="global-search"
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="e.g. Dijkstra, AVL tree, CST201, thermodynamic cycle..."
                  />
                </div>

                <div className="field">
                  <label htmlFor="filter-program">Program</label>
                  <select
                    id="filter-program"
                    value={program}
                    onChange={(e) => {
                      setProgram(e.target.value);
                      setBranch("all");
                    }}
                  >
                    <option value="all">All programs</option>
                    {catalog?.facets.programs.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="filter-branch">Branch / Department</label>
                  <select
                    id="filter-branch"
                    value={branch}
                    onChange={(e) => setBranch(e.target.value)}
                  >
                    <option value="all">All branches</option>
                    {branchOptions.map((b) => (
                      <option key={b} value={b}>
                        {b}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="filter-semester">Semester</label>
                  <select
                    id="filter-semester"
                    value={semester}
                    onChange={(e) => setSemester(e.target.value)}
                  >
                    <option value="all">All semesters</option>
                    {catalog?.facets.semesters.map((s) => (
                      <option key={s} value={String(s)}>
                        Semester {s}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="filter-year">Year</label>
                  <select
                    id="filter-year"
                    value={year}
                    onChange={(e) => setYear(e.target.value)}
                  >
                    <option value="all">All years</option>
                    {catalog?.facets.years.map((y) => (
                      <option key={y} value={String(y)}>
                        {y}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="chip-row">
                <button
                  type="button"
                  className="btn"
                  aria-pressed={onlyHighWeightage}
                  onClick={() => setOnlyHighWeightage((v) => !v)}
                >
                  High Weightage Units
                </button>
                <button
                  type="button"
                  className="btn"
                  aria-pressed={onlyRepeated}
                  onClick={() => setOnlyRepeated((v) => !v)}
                >
                  Repeated Questions (2+ Yrs)
                </button>
                <button
                  type="button"
                  className="btn"
                  aria-pressed={onlyWithSyllabus}
                  onClick={() => setOnlyWithSyllabus((v) => !v)}
                >
                  Has Syllabus Mapped
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setQuery("");
                    setProgram("all");
                    setBranch("all");
                    setSemester("all");
                    setYear("all");
                    setOnlyHighWeightage(false);
                    setOnlyRepeated(false);
                    setOnlyWithSyllabus(false);
                  }}
                >
                  Reset Filters
                </button>
              </div>
            </form>
          </search>

          <p className="muted" aria-live="polite" style={{ marginBlockStart: "0.75rem" }}>
            {loadError
              ? `Failed loading catalog: ${loadError}`
              : catalog
                ? `Showing ${filteredCourses.length} of ${catalog.total_courses} courses (${catalog.total_papers} papers, ${catalog.total_questions} extracted questions).`
                : "Loading course index..."}
          </p>
        </section>

        {catalog && catalog.courses.length === 0 ? (
          <div className="panel">
            <h2>No PYQs indexed yet</h2>
            <p className="muted">
              Run the <code>backfill-ocr</code> GitHub Actions workflow to crawl the campus FTP,
              OCR all PDFs, upload them to GitHub Releases, and rebuild the site index.
            </p>
          </div>
        ) : (
          <div className="workspace">
            <aside aria-label="Matching courses">
              <ul className="course-list">
                {filteredCourses.map((c) => (
                  <li key={c.course_id}>
                    <button
                      type="button"
                      className="course-card-btn"
                      aria-current={selectedCourseId === c.course_id ? "true" : undefined}
                      onClick={() => setSelectedCourseId(c.course_id)}
                    >
                      <strong>{c.course_name}</strong>
                      <span className="muted">
                        {c.program} · {c.branches[0]}
                      </span>
                      <span className="badge-row">
                        <span className="badge">{c.paper_count} papers</span>
                        {c.course_codes.slice(0, 2).map((code) => (
                          <span key={code} className="badge">
                            {code}
                          </span>
                        ))}
                        {c.high_weightage_units.length > 0 && (
                          <span className="badge high">
                            High-wt: Unit {c.high_weightage_units.join(", ")}
                          </span>
                        )}
                        {c.repeated_cluster_count > 0 && (
                          <span className="badge medium">
                            {c.repeated_cluster_count} repeated
                          </span>
                        )}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </aside>

            <div>
              {loadingDetail ? (
                <div className="panel">
                  <progress aria-label="Loading course details" />
                </div>
              ) : courseDetail ? (
                <CourseDetailView
                  course={courseDetail}
                  globalQuery={query}
                  onlyHighWeightage={onlyHighWeightage}
                  onlyRepeated={onlyRepeated}
                />
              ) : (
                <div className="panel">
                  <p className="muted">Select a course from the list to explore papers and syllabus analytics.</p>
                </div>
              )}
            </div>
          </div>
        )}
      </main>

      <footer className="site-footer">
        Served via GitHub Pages &amp; GitHub Releases · Automated FTP check &amp; OCR pipeline
      </footer>
    </div>
  );
}

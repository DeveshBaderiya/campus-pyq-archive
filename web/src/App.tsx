import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CourseDetailView } from "./components/CourseDetailView";
import { PdfViewerDialog } from "./components/PdfViewerDialog";
import { StarRepoButton, StarRepoPopup } from "./components/StarRepoPopup";
import { StatusBanner } from "./components/StatusBanner";
import { ThemeToggle } from "./components/ThemeToggle";
import { REPO_URL, dataUrl, formatProgramLabel, plural } from "./lib/config";
import { searchPagefind, type PagefindHit } from "./lib/pagefind";
import type { CatalogIndex, CourseDetail, PaperRecord } from "./lib/types";

type SortMode = "papers" | "repeats" | "recent" | "az";

export function App() {
  const [catalog, setCatalog] = useState<CatalogIndex | null>(null);
  const [loadError, setLoadError] = useState<string>("");

  const [query, setQuery] = useState<string>("");
  const [pagefindHits, setPagefindHits] = useState<PagefindHit[] | null>(null);
  const [program, setProgram] = useState<string>("all");
  const [branch, setBranch] = useState<string>("all");
  const [semester, setSemester] = useState<string>("all");
  const [year, setYear] = useState<string>("all");
  const [sortMode, setSortMode] = useState<SortMode>("papers");
  const [onlyHighWeightage, setOnlyHighWeightage] = useState<boolean>(false);
  const [onlyRepeated, setOnlyRepeated] = useState<boolean>(false);
  const [onlyWithSyllabus, setOnlyWithSyllabus] = useState<boolean>(false);
  const [studyDrawerOpen, setStudyDrawerOpen] = useState<boolean>(false);
  const [mobileRailOpen, setMobileRailOpen] = useState<boolean>(false);

  const [selectedCourseId, setSelectedCourseId] = useState<string>("");
  const [courseDetail, setCourseDetail] = useState<CourseDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState<boolean>(false);
  const [activePdfPaper, setActivePdfPaper] = useState<PaperRecord | null>(null);

  const searchInputRef = useRef<HTMLInputElement | null>(null);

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
          const sortedFirst = [...data.courses].sort((a, b) => b.paper_count - a.paper_count)[0];
          setSelectedCourseId(sortedFirst.course_id);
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
        document.title = `${detail.course_name} | RBU & RCOEM PYQ Archive`;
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
    if (program === "all") return [...catalog.facets.branches].sort((a, b) => a.localeCompare(b));
    const set = new Set<string>();
    for (const c of catalog.courses) {
      if (c.program === program) {
        c.branches.forEach((b) => set.add(b));
      }
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [catalog, program]);

  const semesterOptions = useMemo(() => {
    if (!catalog) return [];
    if (program === "all") return [...catalog.facets.semesters].sort((a, b) => a - b);
    const set = new Set<number>();
    for (const c of catalog.courses) {
      if (c.program === program) {
        c.semesters.forEach((s) => set.add(s));
      }
    }
    return Array.from(set).sort((a, b) => a - b);
  }, [catalog, program]);

  const pagefindHitMap = useMemo(() => {
    const map = new Map<string, PagefindHit>();
    if (!pagefindHits) return map;
    for (const hit of pagefindHits) {
      if (!map.has(hit.courseId)) map.set(hit.courseId, hit);
    }
    return map;
  }, [pagefindHits]);

  const filteredCourses = useMemo(() => {
    if (!catalog) return [];
    const qLower = query.trim().toLowerCase();

    const list = catalog.courses.filter((c) => {
      if (program !== "all" && c.program !== program) return false;
      if (branch !== "all" && !c.branches.includes(branch)) return false;
      if (semester !== "all" && !c.semesters.includes(Number(semester))) return false;
      if (year !== "all" && !c.years.includes(Number(year))) return false;
      if (onlyWithSyllabus && !c.has_syllabus) return false;
      if (onlyHighWeightage && c.high_weightage_units.length === 0) return false;
      if (onlyRepeated && c.repeated_cluster_count === 0) return false;

      if (qLower.length >= 2) {
        if (pagefindHitMap.has(c.course_id)) return true;
        const metaHay = `${c.course_name} ${c.course_codes.join(" ")} ${c.topics.join(" ")} ${c.branches.join(" ")}`.toLowerCase();
        return metaHay.includes(qLower);
      }
      return true;
    });

    list.sort((a, b) => {
      if (sortMode === "az") return a.course_name.localeCompare(b.course_name);
      if (sortMode === "repeats") {
        return b.repeated_cluster_count - a.repeated_cluster_count || b.paper_count - a.paper_count;
      }
      if (sortMode === "recent") {
        const maxA = a.years.length ? Math.max(...a.years) : 0;
        const maxB = b.years.length ? Math.max(...b.years) : 0;
        return maxB - maxA || b.paper_count - a.paper_count;
      }
      return b.paper_count - a.paper_count || a.course_name.localeCompare(b.course_name);
    });
    return list;
  }, [
    catalog,
    pagefindHitMap,
    query,
    program,
    branch,
    semester,
    year,
    onlyWithSyllabus,
    onlyHighWeightage,
    onlyRepeated,
    sortMode,
  ]);

  useEffect(() => {
    if (filteredCourses.length > 0 && !filteredCourses.some((c) => c.course_id === selectedCourseId)) {
      setSelectedCourseId(filteredCourses[0].course_id);
    }
  }, [filteredCourses, selectedCourseId]);

  const handleProgramChange = useCallback(
    (nextProg: string) => {
      setProgram(nextProg);
      if (!catalog || nextProg === "all") return;
      const nextBranches = new Set<string>();
      const nextSems = new Set<number>();
      for (const c of catalog.courses) {
        if (c.program === nextProg) {
          c.branches.forEach((b) => nextBranches.add(b));
          c.semesters.forEach((s) => nextSems.add(s));
        }
      }
      if (branch !== "all" && !nextBranches.has(branch)) setBranch("all");
      if (semester !== "all" && !nextSems.has(Number(semester))) setSemester("all");
    },
    [catalog, branch, semester]
  );

  const resetAllFilters = useCallback(() => {
    setQuery("");
    setProgram("all");
    setBranch("all");
    setSemester("all");
    setYear("all");
    setOnlyHighWeightage(false);
    setOnlyRepeated(false);
    setOnlyWithSyllabus(false);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput = target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
      if (e.key === "/" && !inInput) {
        e.preventDefault();
        searchInputRef.current?.focus();
      } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && !inInput && !activePdfPaper) {
        const idx = filteredCourses.findIndex((c) => c.course_id === selectedCourseId);
        if (idx === -1 || filteredCourses.length === 0) return;
        const nextIdx =
          e.key === "ArrowDown"
            ? Math.min(filteredCourses.length - 1, idx + 1)
            : Math.max(0, idx - 1);
        if (nextIdx !== idx) {
          e.preventDefault();
          setSelectedCourseId(filteredCourses[nextIdx].course_id);
        }
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [filteredCourses, selectedCourseId, activePdfPaper]);

  const activeSummary = useMemo(() => {
    if (courseDetail) return courseDetail;
    return filteredCourses.find((c) => c.course_id === selectedCourseId) ?? null;
  }, [courseDetail, filteredCourses, selectedCourseId]);

  const activeStudyFilterCount =
    (year !== "all" ? 1 : 0) +
    (onlyHighWeightage ? 1 : 0) +
    (onlyRepeated ? 1 : 0) +
    (onlyWithSyllabus ? 1 : 0);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-mark" aria-hidden="true">
              <svg width="34" height="34" viewBox="0 0 64 64" fill="none">
                <defs>
                  <linearGradient id="brandGrad" x1="6" y1="6" x2="58" y2="58" gradientUnits="userSpaceOnUse">
                    <stop offset="0%" stopColor="#5b8cff" />
                    <stop offset="100%" stopColor="#7c3aed" />
                  </linearGradient>
                </defs>
                <rect x="2" y="2" width="60" height="60" rx="15" fill="url(#brandGrad)" />
                <path
                  d="M17 45.5V19.5A5.5 5.5 0 0 1 22.5 14H45a2 2 0 0 1 2 2v32a2 2 0 0 1-2 2H22.5a5.5 5.5 0 0 1-5.5-4.5Zm0 0A4.5 4.5 0 0 1 21.5 41H47"
                  stroke="#ffffff"
                  strokeWidth="3.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path d="M25 22h14M25 29h10" stroke="#e2e8f0" strokeWidth="2.8" strokeLinecap="round" />
                <circle cx="48" cy="16" r="6" fill="#34d399" stroke="#0f172a" strokeWidth="2.2" />
              </svg>
            </div>
            <div style={{ minWidth: 0 }}>
              <h1 className="brand-title">RBU &amp; RCOEM PYQ Archive</h1>
              <p className="brand-sub tabular">
                {catalog
                  ? `${catalog.total_courses.toLocaleString()} courses · ${catalog.total_papers.toLocaleString()} papers · ${catalog.total_questions.toLocaleString()} questions`
                  : "Loading archive index..."}
              </p>
            </div>
          </div>

          <search className="search-wrap" role="search">
            <span className="search-icon" aria-hidden="true">
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="11" cy="11" r="8" />
                <path d="m21 21-4.3-4.3" />
              </svg>
            </span>
            <label htmlFor="global-search" className="sr-only">
              Search courses, codes, or exam questions
            </label>
            <input
              ref={searchInputRef}
              id="global-search"
              className="search-input"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search courses, codes, or questions..."
            />
            <div className="search-kbd">
              {query.trim() && (
                <button
                  type="button"
                  className="clear-btn"
                  aria-label="Clear search"
                  onClick={() => {
                    setQuery("");
                    searchInputRef.current?.focus();
                  }}
                >
                  Clear
                </button>
              )}
              <span className="kbd-chip">/</span>
            </div>
          </search>

          <div className="topbar-actions">
            <StarRepoButton />
            <StatusBanner />
            <ThemeToggle />
          </div>
        </div>

        <nav className="filter-bar" aria-label="Catalog filters">
          <div className="filter-inner">
            <div className="field-group">
              <label htmlFor="filter-program" className="field-label">
                Program
              </label>
              <select
                id="filter-program"
                className="field-select"
                value={program}
                onChange={(e) => handleProgramChange(e.target.value)}
              >
                <option value="all">All Programs</option>
                {catalog?.facets.programs.map((p) => (
                  <option key={p} value={p}>
                    {formatProgramLabel(p)}
                  </option>
                ))}
              </select>
            </div>

            <div className="field-group">
              <label htmlFor="filter-branch" className="field-label">
                <span>Branch / Specialization</span>
                <span className="muted-text">{branchOptions.length}</span>
              </label>
              <select
                id="filter-branch"
                className="field-select"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
              >
                <option value="all">All Branches ({branchOptions.length})</option>
                {branchOptions.map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
              </select>
            </div>

            <div className="field-group">
              <label htmlFor="filter-semester" className="field-label">
                Semester
              </label>
              <select
                id="filter-semester"
                className="field-select"
                value={semester}
                onChange={(e) => setSemester(e.target.value)}
              >
                <option value="all">All Semesters</option>
                {semesterOptions.map((s) => (
                  <option key={s} value={String(s)}>
                    Sem {s}
                  </option>
                ))}
              </select>
            </div>

            <div className="field-group">
              <label htmlFor="filter-sort" className="field-label">
                Sort Order
              </label>
              <select
                id="filter-sort"
                className="field-select"
                value={sortMode}
                onChange={(e) => setSortMode(e.target.value as SortMode)}
              >
                <option value="papers">Most Papers</option>
                <option value="repeats">Most Repeated</option>
                <option value="recent">Latest Year First</option>
                <option value="az">Course Name A → Z</option>
              </select>
            </div>

            <div className="filter-actions-cell">
              <button
                type="button"
                className="pill-btn"
                style={{ height: "35px" }}
                aria-expanded={studyDrawerOpen}
                onClick={() => setStudyDrawerOpen((v) => !v)}
              >
                <span>Study Filters</span>
                {activeStudyFilterCount > 0 && (
                  <span className="mono" style={{ color: "var(--accent)" }}>
                    ({activeStudyFilterCount})
                  </span>
                )}
              </button>
            </div>
          </div>

          {studyDrawerOpen && (
            <div className="study-drawer">
              <select
                aria-label="Filter by exam year"
                className="field-select"
                style={{ width: "auto", minWidth: "120px" }}
                value={year}
                onChange={(e) => setYear(e.target.value)}
              >
                <option value="all">All Years</option>
                {catalog?.facets.years.map((y) => (
                  <option key={y} value={String(y)}>
                    {y}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="toggle-chip"
                aria-pressed={onlyWithSyllabus}
                onClick={() => setOnlyWithSyllabus((v) => !v)}
              >
                ✓ Has Syllabus Mapped
              </button>
              <button
                type="button"
                className="toggle-chip"
                aria-pressed={onlyHighWeightage}
                onClick={() => setOnlyHighWeightage((v) => !v)}
              >
                ★ High Weightage Units
              </button>
              <button
                type="button"
                className="toggle-chip"
                aria-pressed={onlyRepeated}
                onClick={() => setOnlyRepeated((v) => !v)}
              >
                ↻ Repeated Questions (2+ Yrs)
              </button>
              <button
                type="button"
                className="clear-btn"
                style={{ marginLeft: "auto" }}
                onClick={resetAllFilters}
              >
                Reset all filters
              </button>
            </div>
          )}
        </nav>
      </header>

      <main id="main-content" tabIndex={-1} className="workspace">
        {loadError ? (
          <div className="section-panel" style={{ gridColumn: "1 / -1" }}>
            <h2 style={{ marginTop: 0 }}>Failed loading archive index</h2>
            <p className="muted-text">{loadError}</p>
          </div>
        ) : catalog && catalog.courses.length === 0 ? (
          <div className="section-panel" style={{ gridColumn: "1 / -1" }}>
            <h2 style={{ marginTop: 0 }}>No PYQs indexed yet</h2>
            <p className="muted-text">
              Run the <code>backfill-ocr</code> workflow to crawl the campus FTP, OCR all PDFs, upload release assets, and rebuild the site index.
            </p>
          </div>
        ) : (
          <>
            <div className="mobile-switcher-bar">
              <div className="mobile-switcher-info">
                <span className="mobile-switcher-sub">
                  {activeSummary
                    ? `${formatProgramLabel(activeSummary.program)} · ${activeSummary.branches[0] || "General"}`
                    : "Select subject"}
                </span>
                <span className="mobile-switcher-title">
                  {activeSummary?.course_name || "Browse Courses"}
                </span>
              </div>
              <button
                type="button"
                className="pill-btn"
                aria-expanded={mobileRailOpen}
                aria-controls="course-rail"
                onClick={() => setMobileRailOpen((v) => !v)}
              >
                <span>Courses ({filteredCourses.length})</span>
                <span aria-hidden="true">{mobileRailOpen ? "▴" : "▾"}</span>
              </button>
            </div>

            <aside
              id="course-rail"
              className={`course-rail ${mobileRailOpen ? "is-mobile-open" : ""}`}
              aria-label="Matching courses"
            >
              <div className="rail-head" aria-live="polite">
                <span>
                  <strong className="tabular">Showing {filteredCourses.length}</strong> of{" "}
                  {catalog ? catalog.total_courses.toLocaleString() : "…"} courses
                </span>
                <span className="mono">↑ ↓</span>
              </div>
              <ul className="course-list" role="listbox" aria-label="Courses">
                {filteredCourses.length === 0 ? (
                  <li style={{ padding: "22px 12px", textAlign: "center" }}>
                    <div className="muted-text">No subjects match those filters.</div>
                    <button
                      type="button"
                      className="btn-ghost"
                      style={{ marginTop: "10px" }}
                      onClick={resetAllFilters}
                    >
                      Reset filters
                    </button>
                  </li>
                ) : (
                  filteredCourses.map((c) => {
                    const active = selectedCourseId === c.course_id;
                    const pfHit = query.trim().length >= 2 ? pagefindHitMap.get(c.course_id) : undefined;
                    return (
                      <li key={c.course_id}>
                        <button
                          type="button"
                          role="option"
                          aria-selected={active}
                          className={`course-item-btn ${active ? "is-active" : ""}`}
                          onClick={() => {
                            setSelectedCourseId(c.course_id);
                            setMobileRailOpen(false);
                          }}
                        >
                          <span className="course-item-title">{c.course_name}</span>
                          <span className="course-item-meta">
                            {c.course_codes[0] && (
                              <span className="code-tag">{c.course_codes[0]}</span>
                            )}
                            {c.course_codes.length > 1 && (
                              <span className="tabular">+{c.course_codes.length - 1}</span>
                            )}
                            <span>·</span>
                            <span>{c.branches[0] || formatProgramLabel(c.program)}</span>
                            <span>·</span>
                            <span className="tabular">{plural(c.paper_count, "paper")}</span>
                          </span>
                          {pfHit && <span className="qhit-pill">Question match</span>}
                        </button>
                      </li>
                    );
                  })
                )}
              </ul>
            </aside>

            <div style={{ minWidth: 0 }}>
              {loadingDetail ? (
                <div className="study-canvas" style={{ padding: "28px" }}>
                  <progress aria-label="Loading course details" style={{ width: "100%" }} />
                </div>
              ) : courseDetail ? (
                <CourseDetailView
                  course={courseDetail}
                  globalQuery={query}
                  globalYear={year}
                  onlyHighWeightage={onlyHighWeightage}
                  onlyRepeated={onlyRepeated}
                  onOpenPdf={setActivePdfPaper}
                />
              ) : (
                <div className="study-canvas" style={{ padding: "28px" }}>
                  <p className="muted-text" style={{ margin: 0 }}>
                    Select a course from the list to explore papers, inline PDFs, and syllabus analytics.
                  </p>
                </div>
              )}
            </div>
          </>
        )}
      </main>

      <footer className="site-footer">
        <span>Served via GitHub Pages &amp; GitHub Releases · Automated FTP check &amp; OCR pipeline · </span>
        <a href={REPO_URL} target="_blank" rel="noopener noreferrer">
          Star on GitHub ★
        </a>
      </footer>

      <PdfViewerDialog paper={activePdfPaper} onClose={() => setActivePdfPaper(null)} />
      <StarRepoPopup />
    </div>
  );
}

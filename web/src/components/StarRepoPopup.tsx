import { useEffect, useState } from "react";
import { REPO_API_URL, REPO_URL } from "../lib/config";

const DISMISS_KEY = "campus-pyq-star-dismissed-at";
const STARRED_KEY = "campus-pyq-star-clicked";
const SNOOZE_MS = 14 * 24 * 60 * 60 * 1000;

function shouldShowInitialPopup(): boolean {
  try {
    if (localStorage.getItem(STARRED_KEY) === "1") return false;
    const raw = localStorage.getItem(DISMISS_KEY);
    if (!raw) return true;
    const ts = Number(raw);
    return Number.isNaN(ts) || Date.now() - ts > SNOOZE_MS;
  } catch {
    return false;
  }
}

export function StarRepoButton() {
  const [stars, setStars] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    fetch(REPO_API_URL)
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { stargazers_count?: unknown } | null) => {
        if (active && data && typeof data.stargazers_count === "number") {
          setStars(data.stargazers_count);
        }
      })
      .catch(() => {
        // Optional cosmetic star counter
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <a
      className="pill-btn pill-btn--star"
      href={REPO_URL}
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Star RBU & RCOEM PYQ Archive on GitHub"
      onClick={() => {
        try {
          localStorage.setItem(STARRED_KEY, "1");
        } catch {
          // ignore
        }
      }}
    >
      <span aria-hidden="true">★</span>
      <span>Star</span>
      {stars !== null && <span className="star-count tabular">{stars}</span>}
    </a>
  );
}

export function StarRepoPopup() {
  const [visible, setVisible] = useState<boolean>(false);

  useEffect(() => {
    if (!shouldShowInitialPopup()) return;
    const timer = window.setTimeout(() => {
      setVisible(true);
    }, 3500);
    return () => window.clearTimeout(timer);
  }, []);

  if (!visible) return null;

  const dismiss = () => {
    try {
      localStorage.setItem(DISMISS_KEY, String(Date.now()));
    } catch {
      // ignore
    }
    setVisible(false);
  };

  const handleStarClick = () => {
    try {
      localStorage.setItem(STARRED_KEY, "1");
    } catch {
      // ignore
    }
    setVisible(false);
  };

  return (
    <aside className="star-popup" role="dialog" aria-labelledby="star-popup-title">
      <div className="star-popup-head">
        <div className="star-popup-title-row">
          <span className="star-emblem" aria-hidden="true">★</span>
          <h2 id="star-popup-title" className="star-popup-title">
            Finding this archive helpful?
          </h2>
        </div>
        <button
          type="button"
          className="clear-btn"
          aria-label="Close reminder"
          onClick={dismiss}
        >
          ✕
        </button>
      </div>
      <p className="star-popup-copy">
        Star the repository on GitHub so fellow RBU &amp; RCOEM students can discover these papers and syllabus breakdowns.
      </p>
      <div className="star-popup-actions">
        <a
          href={REPO_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="cta-primary"
          style={{ width: "auto", paddingInline: "14px" }}
          onClick={handleStarClick}
        >
          ★ Star on GitHub ↗
        </a>
        <button type="button" className="btn-ghost" onClick={dismiss}>
          Maybe later
        </button>
      </div>
    </aside>
  );
}

import { useEffect, useState } from "react";

type Override = "light" | "dark" | null;

function readStored(): Override {
  try {
    const val = localStorage.getItem("color-scheme");
    return val === "light" || val === "dark" ? val : null;
  } catch {
    return null;
  }
}

function getSystemDark(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function syncThemeDom(override: Override, systemDark: boolean): void {
  const resolved = override ?? (systemDark ? "dark" : "light");
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) {
    meta.setAttribute("content", override ?? "light dark");
  }
  document.documentElement.setAttribute("data-theme", resolved);
}

export function ThemeToggle() {
  const [override, setOverride] = useState<Override>(readStored);
  const [systemDark, setSystemDark] = useState<boolean>(getSystemDark);

  useEffect(() => {
    syncThemeDom(override, systemDark);
  }, [override, systemDark]);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onMqChange = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    const onStorage = (e: StorageEvent) => {
      if (e.key === "color-scheme") {
        setOverride(readStored());
      }
    };
    mq.addEventListener("change", onMqChange);
    window.addEventListener("storage", onStorage);
    return () => {
      mq.removeEventListener("change", onMqChange);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const renderedDark = override ? override === "dark" : systemDark;

  const handleToggle = () => {
    const target: "light" | "dark" = renderedDark ? "light" : "dark";
    const sysPref: "light" | "dark" = systemDark ? "dark" : "light";
    if (target === sysPref) {
      try {
        localStorage.removeItem("color-scheme");
      } catch {
        // ignore storage errors
      }
      setOverride(null);
    } else {
      try {
        localStorage.setItem("color-scheme", target);
      } catch {
        // ignore storage errors
      }
      setOverride(target);
    }
  };

  return (
    <button
      type="button"
      className="pill-btn"
      onClick={handleToggle}
      aria-label={renderedDark ? "Switch to light color scheme" : "Switch to dark color scheme"}
      title={renderedDark ? "Switch to Paper Light" : "Switch to Midnight Ink"}
    >
      <span aria-hidden="true">{renderedDark ? "☀" : "☾"}</span>
      <span className="hide-xs">{renderedDark ? "Light" : "Dark"}</span>
    </button>
  );
}

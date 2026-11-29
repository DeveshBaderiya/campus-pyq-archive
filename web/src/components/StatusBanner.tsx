import { useCallback, useEffect, useState } from "react";
import { SITE_CONFIG } from "../lib/config";
import type { FtpStatusFeed } from "../lib/types";

function isStale(checkedAt: string | undefined, staleMinutes: number): boolean {
  if (!checkedAt) return true;
  const ts = Date.parse(checkedAt);
  if (Number.isNaN(ts)) return true;
  return Date.now() - ts > staleMinutes * 60_000;
}

function formatRelative(iso: string): string {
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return iso;
  const mins = Math.max(0, Math.round((Date.now() - ts) / 60_000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 48) return `${hrs}h ago`;
  return new Date(ts).toLocaleDateString();
}

export function StatusBanner() {
  const [status, setStatus] = useState<FtpStatusFeed | null>(null);
  const [pingNote, setPingNote] = useState<string>("");

  const triggerBackgroundPing = useCallback(async (forceNote: boolean) => {
    if (!SITE_CONFIG.pingWorkerUrl) return;
    try {
      const resp = await fetch(SITE_CONFIG.pingWorkerUrl, { method: "POST" });
      if (!resp.ok) return;
      const body = (await resp.json()) as { status?: string };
      if (forceNote) {
        setPingNote(
          body.status === "dispatched"
            ? "Background FTP check started — email will be sent automatically if files changed."
            : "Checked recently (30-min cooldown active)."
        );
      }
    } catch {
      // Non-blocking background check
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function loadStatus() {
      if (!SITE_CONFIG.statusGistUrl) {
        if (SITE_CONFIG.pingWorkerUrl) {
          void triggerBackgroundPing(false);
        }
        return;
      }
      try {
        const resp = await fetch(`${SITE_CONFIG.statusGistUrl}?t=${Math.floor(Date.now() / 60_000)}`);
        if (!resp.ok) return;
        const data = (await resp.json()) as FtpStatusFeed;
        if (!active) return;
        setStatus(data);
        if (isStale(data.checked_at, SITE_CONFIG.staleMinutes)) {
          void triggerBackgroundPing(false);
        }
      } catch {
        if (SITE_CONFIG.pingWorkerUrl) {
          void triggerBackgroundPing(false);
        }
      }
    }
    void loadStatus();
    return () => {
      active = false;
    };
  }, [triggerBackgroundPing]);

  if (!SITE_CONFIG.statusGistUrl && !SITE_CONFIG.pingWorkerUrl) {
    return (
      <span className="status-pill">
        Watcher not linked yet (set Gist &amp; Worker env vars)
      </span>
    );
  }

  let pillClass = "status-pill";
  let label = "Awaiting first FTP check...";
  if (status && typeof status.accessible === "boolean" && Boolean(status.checked_at)) {
    if (!status.accessible) {
      pillClass = "status-pill err";
      label = `FTP Unreachable (${formatRelative(status.checked_at)})`;
    } else if (status.changed) {
      pillClass = "status-pill warn";
      label = `FTP Online · ${status.added_count + status.modified_count} new/updated files (Maintainer notified)`;
    } else {
      pillClass = "status-pill ok";
      label = `FTP Online (${status.remote_count} PDFs) · Up to date · ${formatRelative(status.checked_at)}`;
    }
  }

  return (
    <div className="header-actions">
      <span className={pillClass} role="status">
        {label}
      </span>
      {SITE_CONFIG.pingWorkerUrl && (
        <button
          type="button"
          className="btn"
          onClick={() => void triggerBackgroundPing(true)}
        >
          Check FTP
        </button>
      )}
      {pingNote && <span className="muted">{pingNote}</span>}
      {status?.changed && status.new_files_sample.length > 0 && (
        <details>
          <summary>View {status.new_files_sample.length} detected FTP changes</summary>
          <ul>
            {status.new_files_sample.map((path) => (
              <li key={path}>
                <code>{path}</code>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

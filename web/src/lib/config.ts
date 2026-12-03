export const SITE_CONFIG = {
  // Public raw URL to your GitHub Gist holding ftp-status.json
  // Configured via VITE_STATUS_GIST_URL at build time (or edited here)
  statusGistUrl: import.meta.env.VITE_STATUS_GIST_URL || "",
  // Cloudflare Worker proxy URL for rate-limited background FTP check dispatch
  pingWorkerUrl: import.meta.env.VITE_PING_WORKER_URL || "",
  // Cooldown before a page visit triggers a background check (10 days)
  staleMinutes: 14400,
};

export function dataUrl(relativePath: string): string {
  const base = import.meta.env.BASE_URL || "/";
  const cleanBase = base.endsWith("/") ? base : `${base}/`;
  const cleanRel = relativePath.startsWith("/") ? relativePath.slice(1) : relativePath;
  return `${cleanBase}${cleanRel}`;
}

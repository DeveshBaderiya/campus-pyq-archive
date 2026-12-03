export interface Env {
  GITHUB_PAT: string;
  GITHUB_REPO: string;
  GITHUB_BRANCH: string;
  WORKFLOW_FILE: string;
  ALLOWED_ORIGIN: string;
  COOLDOWN_SECONDS: string;
  AUTO_COOLDOWN_SECONDS?: string;
}

interface WorkflowRunsResponse {
  workflow_runs?: Array<{
    id: number;
    status: string;
    created_at: string;
  }>;
}

const ACTIVE_RUN_STATUSES = new Set([
  "queued",
  "in_progress",
  "waiting",
  "requested",
  "pending",
]);

function corsHeaders(origin: string | null, allowedOrigin: string): Record<string, string> {
  const allow =
    origin && (origin === allowedOrigin || origin.startsWith("http://localhost:"))
      ? origin
      : allowedOrigin;
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Content-Type": "application/json",
  };
}

function pdfCorsHeaders(): Record<string, string> {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
    "Access-Control-Allow-Headers": "Range, Content-Type",
    "Access-Control-Expose-Headers": "Accept-Ranges, Content-Length, Content-Range",
  };
}

function parseAllowedReleasePdf(rawUrl: string | null, githubRepo: string): { url: URL; filename: string } | null {
  if (!rawUrl) return null;
  let parsed: URL;
  try {
    parsed = new URL(rawUrl);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:" || parsed.username || parsed.password) return null;
  if (parsed.hostname.toLowerCase() !== "github.com") return null;

  const lowerPath = parsed.pathname.toLowerCase();
  const allowedPrefixes = [
    `/${githubRepo.toLowerCase()}/releases/download/`,
    "/deveshbaderiya/campus-pyq-archive/releases/download/",
  ];
  if (!allowedPrefixes.some((p) => lowerPath.startsWith(p)) || !lowerPath.endsWith(".pdf")) {
    return null;
  }
  const rawName = parsed.pathname.split("/").pop() || "question-paper.pdf";
  const safeName = rawName.replace(/[^A-Za-z0-9._-]/g, "_");
  return { url: parsed, filename: safeName };
}

async function handlePdfRequest(request: Request, env: Env, reqUrl: URL): Promise<Response> {
  const baseHeaders = pdfCorsHeaders();
  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: baseHeaders });
  }
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response("Method not allowed", { status: 405, headers: baseHeaders });
  }

  const target = parseAllowedReleasePdf(reqUrl.searchParams.get("url"), env.GITHUB_REPO);
  if (!target) {
    return new Response("Invalid or disallowed PDF URL", { status: 403, headers: baseHeaders });
  }

  const upstreamHeaders: Record<string, string> = {
    "User-Agent": "campus-pyq-ping-worker",
  };
  const range = request.headers.get("Range");
  if (range) upstreamHeaders["Range"] = range;

  const upstream = await fetch(target.url.toString(), {
    method: request.method,
    headers: upstreamHeaders,
    redirect: "follow",
  });
  if (!upstream.ok && upstream.status !== 206) {
    return new Response(`Upstream asset returned ${upstream.status}`, {
      status: upstream.status === 404 ? 404 : 502,
      headers: baseHeaders,
    });
  }

  const headers = new Headers(baseHeaders);
  headers.set("Content-Type", "application/pdf");
  headers.set("Content-Disposition", `inline; filename="${target.filename}"`);
  headers.set("Cache-Control", "public, max-age=86400");
  headers.set("Accept-Ranges", upstream.headers.get("Accept-Ranges") || "bytes");
  const len = upstream.headers.get("Content-Length");
  if (len) headers.set("Content-Length", len);
  const contentRange = upstream.headers.get("Content-Range");
  if (contentRange) headers.set("Content-Range", contentRange);
  const etag = upstream.headers.get("ETag");
  if (etag) headers.set("ETag", etag);

  return new Response(request.method === "HEAD" ? null : upstream.body, {
    status: upstream.status,
    headers,
  });
}

function githubHeaders(pat: string): Record<string, string> {
  return {
    Authorization: `Bearer ${pat}`,
    Accept: "application/vnd.github+json",
    "User-Agent": "campus-pyq-ping-worker",
    "Content-Type": "application/json",
  };
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const reqUrl = new URL(request.url);
    if (reqUrl.pathname === "/pdf") {
      return handlePdfRequest(request, env, reqUrl);
    }

    const origin = request.headers.get("Origin");
    const headers = corsHeaders(origin, env.ALLOWED_ORIGIN);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers });
    }
    if (request.method !== "POST") {
      return new Response(JSON.stringify({ error: "Method not allowed" }), { status: 405, headers });
    }

    let isManual = false;
    try {
      const text = await request.text();
      if (text) {
        const body = JSON.parse(text) as { manual?: unknown };
        isManual = body.manual === true;
      }
    } catch {
      // Treat malformed/empty body as non-manual automatic check
    }

    const manualCooldown = Math.max(60, Number(env.COOLDOWN_SECONDS || "5400"));
    const autoCooldown = Math.max(manualCooldown, Number(env.AUTO_COOLDOWN_SECONDS || "864000"));
    const effectiveCooldown = isManual ? manualCooldown : autoCooldown;

    // Query GitHub Actions directly because caches.default is a no-op on *.workers.dev
    // and per-POP caches do not prevent concurrent triggers across datacenters.
    const runsUrl =
      `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${env.WORKFLOW_FILE}/runs?per_page=1`;
    const runsResp = await fetch(runsUrl, {
      method: "GET",
      headers: githubHeaders(env.GITHUB_PAT),
    });

    if (runsResp.ok) {
      const runsData = (await runsResp.json()) as WorkflowRunsResponse;
      const latest = runsData.workflow_runs?.[0];
      if (latest) {
        if (ACTIVE_RUN_STATUSES.has(latest.status)) {
          return new Response(
            JSON.stringify({
              status: "already_running",
              run_id: latest.id,
              created_at: latest.created_at,
            }),
            { status: 200, headers }
          );
        }
        const createdMs = Date.parse(latest.created_at);
        if (!Number.isNaN(createdMs) && Date.now() - createdMs < effectiveCooldown * 1000) {
          return new Response(
            JSON.stringify({
              status: "cooldown",
              last_run_at: latest.created_at,
              cooldown_seconds: effectiveCooldown,
            }),
            { status: 200, headers }
          );
        }
      }
    }

    const ghUrl =
      `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${env.WORKFLOW_FILE}/dispatches`;
    const ghResp = await fetch(ghUrl, {
      method: "POST",
      headers: githubHeaders(env.GITHUB_PAT),
      body: JSON.stringify({ ref: env.GITHUB_BRANCH || "main" }),
    });

    if (!ghResp.ok) {
      const errText = await ghResp.text();
      return new Response(
        JSON.stringify({ status: "error", github_status: ghResp.status, detail: errText }),
        { status: 502, headers }
      );
    }

    return new Response(
      JSON.stringify({ status: "dispatched", manual: isManual, cooldown_seconds: effectiveCooldown }),
      {
        status: 202,
        headers,
      }
    );
  },
};

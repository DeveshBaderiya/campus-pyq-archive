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

export interface Env {
  GITHUB_PAT: string;
  GITHUB_REPO: string;
  GITHUB_BRANCH: string;
  WORKFLOW_FILE: string;
  ALLOWED_ORIGIN: string;
  COOLDOWN_SECONDS: string;
}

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

    const cooldownSec = Math.max(60, Number(env.COOLDOWN_SECONDS || "1800"));
    const cache = caches.default;
    const cacheKey = new Request("https://cooldown.internal/pyq-ping-lock");

    const cached = await cache.match(cacheKey);
    if (cached) {
      return new Response(JSON.stringify({ status: "cooldown", cached: true }), {
        status: 200,
        headers,
      });
    }

    const lockResp = new Response("locked", {
      headers: { "Cache-Control": `public, max-age=${cooldownSec}` },
    });
    await cache.put(cacheKey, lockResp);

    const ghUrl = `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${env.WORKFLOW_FILE}/dispatches`;
    const ghResp = await fetch(ghUrl, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_PAT}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "campus-pyq-ping-worker",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: env.GITHUB_BRANCH || "main" }),
    });

    if (!ghResp.ok) {
      const errText = await ghResp.text();
      return new Response(
        JSON.stringify({ status: "error", github_status: ghResp.status, detail: errText }),
        { status: 502, headers }
      );
    }

    return new Response(JSON.stringify({ status: "dispatched", cooldown_seconds: cooldownSec }), {
      status: 202,
      headers,
    });
  },
};

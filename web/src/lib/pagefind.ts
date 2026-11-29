import { dataUrl } from "./config";

export interface PagefindHit {
  courseId: string;
  excerpt: string;
  title: string;
}

interface PagefindModule {
  init: () => Promise<void>;
  search: (query: string) => Promise<{
    results: Array<{
      id: string;
      data: () => Promise<{
        url: string;
        excerpt: string;
        meta?: { title?: string; course_id?: string };
      }>;
    }>;
  }>;
}

let cachedPagefind: PagefindModule | null = null;
let loadAttempted = false;

async function getPagefind(): Promise<PagefindModule | null> {
  if (cachedPagefind) return cachedPagefind;
  if (loadAttempted) return null;
  loadAttempted = true;
  try {
    const pfUrl = dataUrl("pagefind/pagefind.js");
    const mod = (await import(/* @vite-ignore */ pfUrl)) as PagefindModule;
    await mod.init();
    cachedPagefind = mod;
    return mod;
  } catch {
    return null;
  }
}

export async function searchPagefind(query: string): Promise<PagefindHit[] | null> {
  const q = query.trim();
  if (q.length < 2) return null;
  const pf = await getPagefind();
  if (!pf) return null;

  const res = await pf.search(q);
  const hits: PagefindHit[] = [];
  for (const item of res.results.slice(0, 40)) {
    const data = await item.data();
    let courseId = data.meta?.course_id || "";
    if (!courseId && data.url) {
      const m = data.url.match(/search-docs\/([^/.]+)\.html/);
      if (m) courseId = m[1];
    }
    if (courseId) {
      hits.push({
        courseId,
        excerpt: data.excerpt,
        title: data.meta?.title || courseId,
      });
    }
  }
  return hits;
}

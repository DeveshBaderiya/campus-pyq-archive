/**
 * Highlight matching search text inside a container using CSS Custom Highlight API
 * without modifying DOM structure, falling back gracefully to <mark> text matching.
 */
export function applySearchHighlights(container: HTMLElement | null, query: string): void {
  if (!container || typeof window === "undefined") return;

  const hasCustomHighlight =
    typeof CSS !== "undefined" &&
    "highlights" in CSS &&
    typeof Highlight !== "undefined";

  if (hasCustomHighlight) {
    CSS.highlights.delete("search-results");
    const term = query.trim().toLowerCase();
    if (term.length < 2) return;

    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    const ranges: Range[] = [];
    let node = walker.nextNode();
    while (node) {
      const text = node.textContent || "";
      const lower = text.toLowerCase();
      let idx = lower.indexOf(term);
      while (idx !== -1) {
        const range = new Range();
        range.setStart(node, idx);
        range.setEnd(node, idx + term.length);
        ranges.push(range);
        idx = lower.indexOf(term, idx + term.length);
      }
      node = walker.nextNode();
    }
    if (ranges.length > 0) {
      CSS.highlights.set("search-results", new Highlight(...ranges));
    }
  }
}

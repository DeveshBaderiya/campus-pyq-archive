import { useEffect, useRef } from "react";
import { inlinePdfUrl } from "../lib/config";
import type { PaperRecord } from "../lib/types";

interface Props {
  paper: PaperRecord | null;
  onClose: () => void;
}

export function PdfViewerDialog({ paper, onClose }: Props) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (paper) {
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [paper]);

  const viewerUrl = paper ? inlinePdfUrl(paper.pdf_url) : "";
  const isCompactViewport =
    typeof window !== "undefined" && window.matchMedia("(max-width: 768px)").matches;

  return (
    <dialog
      ref={dialogRef}
      className="pdf-dialog"
      aria-labelledby="pdf-viewer-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose();
      }}
    >
      {paper && (
        <div className="pdf-dialog-shell">
          <header className="pdf-dialog-head">
            <div className="pdf-dialog-meta">
              <strong id="pdf-viewer-title" className="pdf-dialog-title">
                {paper.course_name} · {paper.year || "Archive"} {paper.session} ({paper.exam_type})
              </strong>
              <span className="muted-text mono">
                {[paper.course_code, paper.branch, paper.semester ? `Sem ${paper.semester}` : null]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </div>

            <div className="pdf-dialog-actions">
              <a
                className="btn-ghost"
                href={viewerUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Open Full Tab ↗
              </a>
              <a
                className="btn-ghost"
                href={paper.pdf_url}
                download={paper.asset_filename || undefined}
                rel="noopener noreferrer"
              >
                Download
              </a>
              <button type="button" className="pill-btn" onClick={onClose}>
                Close ✕
              </button>
            </div>
          </header>

          {isCompactViewport ? (
            <div className="pdf-mobile-fallback">
              <p className="pdf-mobile-note">
                Mobile browsers display multi-page PDFs best directly in a browser tab (with native pinch-to-zoom and search).
              </p>
              <div className="pdf-mobile-buttons">
                <a
                  className="cta-primary"
                  href={viewerUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Open PDF in Browser Tab ↗
                </a>
                <a
                  className="btn-ghost"
                  href={paper.pdf_url}
                  download={paper.asset_filename || undefined}
                  rel="noopener noreferrer"
                >
                  Download File
                </a>
              </div>
              {paper.full_text_excerpt && (
                <pre className="ocr-sheet-body" style={{ maxHeight: "48vh", marginTop: "14px" }}>
                  {paper.full_text_excerpt}
                </pre>
              )}
            </div>
          ) : (
            <iframe
              key={paper.paper_id}
              className="pdf-iframe"
              src={viewerUrl}
              title={`${paper.course_name} ${paper.year || ""} ${paper.session} PDF`}
            />
          )}
        </div>
      )}
    </dialog>
  );
}

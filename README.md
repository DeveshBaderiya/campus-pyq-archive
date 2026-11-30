# Campus PYQ Archive (`deveshbaderiya.github.io/projects/1249`)

Zero-cost, zero-local-daemon archive for **1,000+ scanned university PYQ PDFs** from the campus FTP (`103.220.82.76`), with embedded searchable OCR PDFs, syllabus-mapped topic filters, unit weightage analytics, repeated-question clustering, and automated background FTP change monitoring with Gmail alerts.

## Architecture

- **`pipeline/` (Python 3.12)**:
  - `ftp_crawler.py`: IIS FTP `LIST` parser, inconsistent folder normalizer (`MAKE - UP` / `SUMMER-15` / `WINTER- 2021`), manifest diff engine, and balanced session/year-level crawl sharding.
  - `ocr_worker.py`: `OCRmyPDF` + `Tesseract` runner (embeds invisible Ctrl+F text layer into scanned PDFs) with local `rapidocr-onnxruntime` fallback.
  - `metadata.py`: Merges FTP folder hierarchy with Page-1 OCR headers (`Course Code`, `Semester`, `Max. Marks`, `Time`).
  - `syllabus_parser.py`: Splits multi-course curriculum handbooks or single-course files in `syllabi/raw/` into structured unit/topic JSONs in `syllabi/parsed/`.
  - `question_ai.py`: Splits papers into numbered questions + RBU `(CO/L)` marks, maps questions to syllabus topics (`BAAI/bge-small-en-v1.5` + `BM25`), and calculates unit weightage tiers + repeated question clusters.
  - `release_sync.py`: Uploads OCR'd PDFs to per-program, per-year GitHub Releases (`pyqs-<program>-<year>`) with rate-limit-aware retries.
  - `build_catalog.py`: Emits sharded static JSON (`web/public/data/`) and Pagefind full-text HTML stubs (`web/public/search-docs/`).
- **`web/` (React + TypeScript + Vite + Pagefind)**:
  - Deployed to `https://deveshbaderiya.github.io/projects/1249/` (`VITE_BASE_PATH=/projects/1249/`).
  - Client-side Pagefind full-text search, cascading filters, unit weightage bars, repeated question disclosures, and live FTP watcher status bar.
- **`worker/` (Cloudflare Worker)**:
  - Rate-limited (`30m` cooldown via Cloudflare Cache API) proxy that lets site visits trigger `check-ftp.yml` without exposing GitHub PATs in the browser.
- **`.github/workflows/`**:
  - `probe-ftp.yml`: Diagnostic test for FTP reachability from GitHub runners.
  - `check-ftp.yml`: Runs every 6h + on visitor trigger; updates `ftp-status.json` Gist, sends deduped Gmail SMTP alerts on change, and auto-triggers `ingest-new.yml`.
  - `backfill-ocr.yml`: 12-shard parallel matrix OCR & GitHub Releases publisher; failed records stay retryable on later runs.
  - `ingest-new.yml`: Incremental 4-shard auto-ingest when new FTP files drop.
  - `build-site.yml`: Rebuilds catalog + Vite + Pagefind and syncs `dist/` to `deveshbaderiya.github.io/projects/1249`.

## Adding University Syllabi

Drop `.pdf`, `.txt`, or `.md` syllabus files (single-course or full department handbooks) into `syllabi/raw/` and push to `main`. `build-site.yml` will automatically parse them, re-map all cached OCR questions without re-downloading FTP PDFs, and redeploy the live site.

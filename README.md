<div align="center">

# Campus PYQ Archive — RBU & RCOEM Nagpur Exam Papers

**OCR-searchable previous year question papers (PYQs), official syllabus unit-weightage analytics, and repeated-question clustering for Ramdeobaba University (RBU), Nagpur & Shri Ramdeobaba College of Engineering and Management (RCOEM).**

[![Live Portal](https://img.shields.io/badge/Live%20Archive-deveshbaderiya.github.io%2Fprojects%2F1249-0ea5e9?style=for-the-badge&logo=githubpages&logoColor=white)](https://deveshbaderiya.github.io/projects/1249/)
[![Build & Deploy Archive Site](https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive/actions/workflows/build-site.yml/badge.svg)](https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive/actions/workflows/build-site.yml)
[![Check FTP & Notify on Changes](https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive/actions/workflows/check-ftp.yml/badge.svg)](https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive/actions/workflows/check-ftp.yml)
[![GitHub Stars](https://img.shields.io/github/stars/DeveshBaderiya/rbu-rcoem-pyq-archive?style=flat&logo=github)](https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive/stargazers)
[![GitHub Last Commit](https://img.shields.io/github/last-commit/DeveshBaderiya/rbu-rcoem-pyq-archive?style=flat&logo=git)](https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive/commits/main)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b?style=flat)](LICENSE)

![Papers Indexed](https://img.shields.io/badge/PYQ%20PDFs-12%2C742-16a34a?style=flat-square)
![Extracted Questions](https://img.shields.io/badge/Extracted%20Questions-216%2C563-2563eb?style=flat-square)
![Years Covered](https://img.shields.io/badge/Exam%20Sessions-2011%E2%80%932026-7c3aed?style=flat-square)
![Tech Stack](https://img.shields.io/badge/Stack-Python%203.12%20%7C%20React%2019%20%7C%20Pagefind%20%7C%20Cloudflare%20Workers-111827?style=flat-square)

[Explore Live Archive](https://deveshbaderiya.github.io/projects/1249/) •
[Coverage & Departments](#programs--department-coverage) •
[Architecture](#architecture) •
[FAQ](#frequently-asked-questions) •
[Star History](#star-history)

</div>

---

## Overview

**Campus PYQ Archive** indexes **12,742 scanned and digital question papers** (**216,563 extracted questions**, **2011–2026**) from **Ramdeobaba University (RBU), Nagpur** (formerly **Shri Ramdeobaba College of Engineering and Management / RCOEM**). Every paper is automatically fetched from the campus FTP archive, enhanced with an invisible `Ctrl+F`-searchable OCR text layer via `OCRmyPDF` + `Tesseract`, mapped unit-by-unit against official university syllabi, and published as a fast static web portal with client-side full-text search — with **zero paid servers, databases, or local daemons**.

### Key Capabilities

- **Full-Text Searchable OCR PDFs:** Converts image-only exam scans into `Ctrl+F`-searchable PDFs while preserving digital-native papers untouched, hosted across sharded GitHub Releases (`1,000`-asset overflow safe).
- **Client-Side Instant Search (Pagefind):** Searches question text, course codes, syllabus topics, and paper excerpts directly in the browser without backend search hosting.
- **Syllabus Unit Weightage Analytics:** Maps extracted questions against **53 official RBU/RCOEM syllabus PDFs** (`1,570` parsed course definitions, `1,237` unique codes) using `BAAI/bge-small-en-v1.5` embeddings + `BM25` scoring to rank units as **High / Medium / Standard** weightage.
- **Repeated Question Clustering:** Groups recurring past exam questions across years (`2011–2026`) so students can prioritize high-frequency concepts before exams.
- **Consistent Semantic Naming & Taxonomy:** Normalizes noisy FTP folder trees (`MAKE - UP`, `SUMMER-15`, numeric exam serials like `2187.pdf` → `Nanoelectronics`) into clean department groups and deterministic download filenames.
- **Rate-Limited FTP Watcher:** Monitors the campus FTP every **10 days** (`17 3 1,11,21 * *`) and supports on-demand checks via a Cloudflare Worker with a global GitHub Actions lock (**90-minute** manual cooldown / **10-day** background cooldown) plus zero-password GitHub Issue notifications on new uploads.

---

## Programs & Department Coverage

| Metric | Current Archive Value |
|---|---|
| Total Archived Question Papers | **12,742** (`2011–2026`) |
| Total Extracted Exam Questions | **216,563** |
| Degree Programs Covered | **9** (`B.E / B.Tech`, `M.Tech`, `MBA Integrated`, `MBA`, `MCA`, `RBU MBA`, `BCA`, `RBU MCA`, `BBA`) |
| Official Syllabus Handbooks Parsed | **53 PDFs** → **1,570 parsed course syllabi** (`1,237` unique codes) |
| Release Buckets | **76** paginated GitHub Releases (`<= 1,000` assets per release) |

### Programs Breakdown

| Program | Archived Papers | Department Structure |
|---|---:|---|
| **B.E. / B.Tech** | **8,758** | Active depts: **`CSE`** *(CS, AIML, AIDS, Cyber Security, Data Science, DSA & CS OE)*, **`ECS`**, **`ECE`**, **`EE`** *(incl. Electrical AI & Applications)*, **`CE`** *(incl. Civil & Infrastructure)*, **`ME`** *(incl. Automation & Smart Mfg)*, **`RAI`**, separated **`First Year`** *(Sem 1 & 2)*, **`Legacy`** *(`IT`, `EN`, `EDT`, `IND`, `Biomedical`)*, and **`Common`** |
| **M.Tech** | **1,448** | `CSE`, `AIML`, `VLSI Design`, `Structural`, `Geotechnical`, `Power Electronics`, `Robotics & Automation`, `Industrial`, `Heat Power`, `Environmental`, `Civil`, `Construction Mgmt`, `Electrical`, `Electric Vehicle Tech` |
| **MBA (Integrated)** | **931** | `General` |
| **MBA** | **911** | `General` |
| **MCA** | **387** | `General` |
| **RBU MBA** | **128** | `General` |
| **BCA** | **66** | `General` |
| **RBU MCA** | **65** | `General` |
| **BBA** | **48** | `General` |

### Standardized PDF Filename Convention

Every PDF across GitHub Releases follows an 8-part URL-safe structure:

```text
<program>_<dept>_<course>_<coursecode>_sem<n>_<examtype>_<year-session>_<counter>.pdf
```

Examples:
- `be_cse_data-structure-and-program-design_cst201_sem3_makeup_2013-summer_1.pdf`
- `be_ee_electric-vehicle-fundamentals_24ee07ht0301_sem3_makeup_2025-winter_1.pdf`
- `be_fy_engineering-physics_pht101_sem2_regular_2023-summer_1.pdf`
- `mtech_vlsi_nanoelectronics_ent602_sem3_makeup_2017-winter_1.pdf`

---

## Architecture

```mermaid
flowchart LR
    FTP["Campus FTP Server<br/>(103.220.82.76)"] -->|"10-day cron or<br/>manual worker trigger"| GHA["GitHub Actions<br/>Check & Ingest Shards"]
    GHA -->|"OCRmyPDF + Tesseract"| REL["GitHub Releases<br/>(12,742 PDFs across 76 tags)"]
    GHA -->|"Sharded manifests + texts"| GIT["Git Repository<br/>state/manifest/ + state/texts/"]
    SYL["syllabi/raw & parsed<br/>(53 PDFs / 1,570 courses)"] --> CAT["pyq build-web<br/>BGE + BM25 Analytics"]
    GIT --> CAT
    CAT -->|"Static JSON + Pagefind"| WEB["GitHub Pages Portal<br/>deveshbaderiya.github.io/projects/1249"]
    WEB -->|"POST {manual: true}"| CFW["Cloudflare Worker<br/>(90m manual / 10d auto lock)"]
    CFW -->|"workflow_dispatch"| GHA
```

### Repository Structure

- **[`pipeline/`](pipeline/)** *(Python 3.11+)*:
  - [`ftp_crawler.py`](pipeline/src/pyq_pipeline/ftp_crawler.py): Resilient Microsoft IIS / Unix FTP crawler (`cp1252` fallback for en-dash filenames), atomic sharded manifest store (`state/manifest/<program>-<year>.json`), and diff engine.
  - [`ocr_worker.py`](pipeline/src/pyq_pipeline/ocr_worker.py): `OCRmyPDF` + `Tesseract` runner with `PyMuPDF` embedded-text fast path and local `rapidocr-onnxruntime` fallback.
  - [`metadata.py`](pipeline/src/pyq_pipeline/metadata.py) & [`naming.py`](pipeline/src/pyq_pipeline/naming.py): Merges FTP cues with Page-1 exam headers (resolving numeric filenames like `2187.pdf` → `Nanoelectronics` and correcting `First Year` `sem1`/`sem2` labels), maps active/legacy/OE departments, and prevents asset collisions on parallel uploads.
  - [`syllabus_parser.py`](pipeline/src/pyq_pipeline/syllabus_parser.py): Parses handbooks and single-course syllabi under `syllabi/raw/<program>/<dept>/` into department-scoped JSONs in `syllabi/parsed/`.
  - [`question_ai.py`](pipeline/src/pyq_pipeline/question_ai.py): Segments extracted exam papers into numbered questions + marks, maps topics with `BAAI/bge-small-en-v1.5` + `BM25`, and computes unit weightage & repeated clusters.
  - [`release_sync.py`](pipeline/src/pyq_pipeline/release_sync.py) & [`rename_releases.py`](pipeline/src/pyq_pipeline/rename_releases.py): Uploads PDFs with automatic `-p2`..`-p12` overflow handling past GitHub’s `1,000`-asset release cap and performs resumable rate-limit-aware in-place `PATCH` asset renames.
  - [`build_catalog.py`](pipeline/src/pyq_pipeline/build_catalog.py): Generates course JSON bundles (`web/public/data/`) and Pagefind full-text HTML stubs (`web/public/search-docs/`), keeping `First Year` courses separated from overlapping upper-year syllabi.
- **[`web/`](web/)**: React 19 + TypeScript 5 + Vite 6 + Pagefind static frontend synced to `https://deveshbaderiya.github.io/projects/1249/`.
- **[`worker/`](worker/)**: Cloudflare Worker v4 (`wrangler`) proxy that checks live GitHub Actions run history to block duplicate `check-ftp.yml` triggers before dispatching workflows.
- **[`.github/workflows/`](.github/workflows/)**: `check-ftp.yml` (10-day off-peak schedule + concurrency lock), `ingest-new.yml` (4-shard incremental ingest), `backfill-ocr.yml` (12-shard parallel backfill), `build-site.yml` (catalog + Vite + Pagefind deploy), and `probe-ftp.yml`.

---

## Local Development & CLI Usage

### Pipeline Setup (Python 3.11+)

```bash
python -m venv pipeline/.venv
# Windows PowerShell: .\pipeline\.venv\Scripts\Activate.ps1
# Linux/macOS:        source pipeline/.venv/bin/activate
pip install -e ./pipeline[dev]
```

Common CLI commands:

```bash
# Test connectivity & list FTP roots
pyq probe

# Diff live FTP tree against state/manifest/
pyq check-ftp --status-out state/ftp-diff.json

# Re-parse raw syllabi (syllabi/raw/<program>/<dept>/) into syllabi/parsed/
pyq ingest-syllabi

# Build static web JSON catalog & Pagefind search stubs
pyq build-web

# Dry-run standardized GitHub Release filenames
pyq rename-releases --offline
```

Run tests cleanly:

```bash
pytest pipeline/tests -v
```

### Frontend (`web/`)

```bash
cd web
npm ci
npm run build   # runs tsc -b, vite build, and pagefind --site dist
```

### Cloudflare Worker (`worker/`)

```bash
cd worker
npm ci
npx wrangler deploy --dry-run
```

### Adding New Syllabi

Drop `.pdf`, `.txt`, or `.md` syllabus files into `syllabi/raw/<program>/<dept>/` (for example `syllabi/raw/be/cse/`) and push to `main`. [`build-site.yml`](.github/workflows/build-site.yml) automatically runs `pyq ingest-syllabi`, remaps cached OCR questions without re-downloading FTP PDFs, and redeploys the site.

---

## Frequently Asked Questions

**What university papers are indexed in Campus PYQ Archive?**
The archive covers previous year question papers from **Ramdeobaba University (RBU), Nagpur** and its predecessor autonomous institute **RCOEM (Shri Ramdeobaba College of Engineering and Management)** spanning **2011 to 2026** across 9 undergraduate and postgraduate programs (`12,742` PDFs total).

**Are scanned image PDFs searchable?**
Yes. Every scanned PDF without an embedded text layer is processed in parallel on GitHub Actions using `OCRmyPDF` and `Tesseract`, embedding an invisible selectable `Ctrl+F` text layer directly inside the downloadable PDF as well as indexing every question in Pagefind.

**How are `First Year` and CS specialization papers organized?**
In `B.E / B.Tech`, `AIML`, `AIDS`, `Cyber Security`, `Data Science`, `DSA`, and CS Open Electives are organized under **`CSE`**, department-specific Open Electives are grouped under their owning department (`CSE`, `ECS`, `ECE`, `EE`, `CE`, `ME`, `RAI`), discontinued branches live under **`Legacy`**, and **`First Year`** courses remain strictly separated even where subjects share a syllabus.

**Does the archive require any paid backend servers or databases?**
No. PDFs are stored on public GitHub Releases, manifests and OCR caches live in Git (`state/manifest/` and `state/texts/`), search runs client-side with Pagefind on GitHub Pages, and on-demand FTP checks run through Cloudflare Workers’ free tier.

---

## License & Attribution

- **Codebase & Portal:** Licensed under the standard [`MIT License`](LICENSE) — free to use, fork, and adapt. Please credit **[Devesh Baderiya](https://github.com/DeveshBaderiya)** and link back to [`DeveshBaderiya/rbu-rcoem-pyq-archive`](https://github.com/DeveshBaderiya/rbu-rcoem-pyq-archive) (see [`DISCLAIMER.md`](DISCLAIMER.md)).
- **University PDFs & Syllabi Disclaimer:** All previous year question papers and syllabus documents belong to their respective institution (**Ramdeobaba University (RBU) / RCOEM, Nagpur**), not the repository author, and are indexed strictly for educational student access. See [`DISCLAIMER.md`](DISCLAIMER.md) for takedown contact details.

---

## Star History

<a href="https://www.star-history.com/#DeveshBaderiya/rbu-rcoem-pyq-archive&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=DeveshBaderiya/rbu-rcoem-pyq-archive&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=DeveshBaderiya/rbu-rcoem-pyq-archive&type=Date" />
   <img alt="Star History Chart for DeveshBaderiya/rbu-rcoem-pyq-archive" src="https://api.star-history.com/svg?repos=DeveshBaderiya/rbu-rcoem-pyq-archive&type=Date" />
 </picture>
</a>

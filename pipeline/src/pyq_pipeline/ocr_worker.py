"""PDF OCR and text-extraction worker with OCRmyPDF primary and PyMuPDF text fallback."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class OcrResult:
    """Result of running OCR + text extraction on a single PDF."""

    input_path: Path
    output_pdf_path: Path
    pages: int
    page_texts: list[str]
    full_text: str
    chars_per_page: float
    ocr_engine: str
    sha256: str
    low_confidence: bool


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_pdf_text_pages(pdf_path: Path) -> tuple[list[str], bool]:
    """Extract embedded text for every page using PyMuPDF; returns (pages, locked)."""
    import pymupdf

    pages: list[str] = []
    with pymupdf.open(pdf_path) as doc:
        if doc.needs_pass and not doc.authenticate(""):
            return [], True
        for page in doc:
            pages.append(page.get_text("text") or "")
    return pages, False


def _run_rapidocr_pages(pdf_path: Path) -> list[str]:
    """Local pure-Python OCR fallback via rapidocr_onnxruntime when ocrmypdf isn't installed."""
    import pymupdf
    from rapidocr_onnxruntime import RapidOCR  # type: ignore

    ocr = RapidOCR()
    texts: list[str] = []
    with pymupdf.open(pdf_path) as doc:
        if doc.needs_pass and not doc.authenticate(""):
            return []
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            res, _ = ocr(pix.tobytes("png"))
            if res:
                texts.append("\n".join(item[1] for item in res if len(item) >= 2))
            else:
                texts.append("")
    return texts


def process_pdf(
    input_pdf: Path,
    output_pdf: Path,
    min_chars_for_digital_pdf: int = 120,
    jobs: int = 2,
) -> OcrResult:
    """Produce a searchable OCR PDF and extracted text pages."""
    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    try:
        initial_pages, locked = extract_pdf_text_pages(input_pdf)
    except Exception:
        if input_pdf.resolve() != output_pdf.resolve():
            shutil.copy2(input_pdf, output_pdf)
        return OcrResult(
            input_path=input_pdf,
            output_pdf_path=output_pdf,
            pages=0,
            page_texts=[],
            full_text="",
            chars_per_page=0.0,
            ocr_engine="unreadable-pdf",
            sha256=sha256_file(output_pdf),
            low_confidence=True,
        )

    if locked:
        if input_pdf.resolve() != output_pdf.resolve():
            shutil.copy2(input_pdf, output_pdf)
        return OcrResult(
            input_path=input_pdf,
            output_pdf_path=output_pdf,
            pages=0,
            page_texts=[],
            full_text="",
            chars_per_page=0.0,
            ocr_engine="encrypted-locked",
            sha256=sha256_file(output_pdf),
            low_confidence=True,
        )

    initial_chars = sum(len(t.strip()) for t in initial_pages)
    page_count = max(len(initial_pages), 1)

    ocr_engine = "existing-text"
    page_texts = initial_pages

    if initial_chars / page_count >= min_chars_for_digital_pdf:
        if input_pdf.resolve() != output_pdf.resolve():
            shutil.copy2(input_pdf, output_pdf)
    elif shutil.which("ocrmypdf"):
        cmd = [
            "ocrmypdf",
            "--skip-text",
            "--deskew",
            "--rotate-pages",
            "--optimize",
            "1",
            "--jobs",
            str(jobs),
            "-l",
            "eng",
            str(input_pdf),
            str(output_pdf),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode == 0 and output_pdf.exists():
            ocr_engine = "ocrmypdf"
            page_texts, _ = extract_pdf_text_pages(output_pdf)
        else:
            # Fallback copy + inspect any embedded text if ocrmypdf hits a rare malformed PDF
            shutil.copy2(input_pdf, output_pdf)
            ocr_engine = f"ocrmypdf-fallback(rc={proc.returncode})"
    else:
        try:
            page_texts = _run_rapidocr_pages(input_pdf)
            ocr_engine = "rapidocr-text-only"
        except Exception:
            ocr_engine = "no-ocr-engine"
        if input_pdf.resolve() != output_pdf.resolve():
            shutil.copy2(input_pdf, output_pdf)

    full_text = "\n\n".join(t.strip() for t in page_texts if t.strip())
    chars_per_page = len(full_text) / page_count
    low_confidence = chars_per_page < 80

    return OcrResult(
        input_path=input_pdf,
        output_pdf_path=output_pdf,
        pages=len(initial_pages),
        page_texts=page_texts,
        full_text=full_text,
        chars_per_page=round(chars_per_page, 1),
        ocr_engine=ocr_engine,
        sha256=sha256_file(output_pdf),
        low_confidence=low_confidence,
    )

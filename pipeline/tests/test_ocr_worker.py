import pymupdf

from pyq_pipeline.ocr_worker import process_pdf


def test_process_pdf_handles_user_password_encrypted_pdf_gracefully(tmp_path):
    src = tmp_path / "locked.pdf"
    out = tmp_path / "out.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Secret question text")
    doc.save(
        str(src),
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner123",
        user_pw="user123",
    )
    doc.close()

    res = process_pdf(src, out)
    assert res.ocr_engine == "encrypted-locked"
    assert res.low_confidence is True
    assert out.exists()

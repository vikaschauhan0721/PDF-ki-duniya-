"""Tests for PDF optimization: compression, OCR searchable text layer, and PDF/A archival."""
from __future__ import annotations

from pathlib import Path

import fitz
import pikepdf

from tests.conftest import make_scanned_pdf, make_text_pdf


def test_compress_single_and_batch(client, tmp_path: Path):
    p1 = make_text_pdf(tmp_path / "img.pdf", ["Compression test"], embed_image=True)
    with open(p1, "rb") as fh:
        res = client.post(
            "/api/tools/compress",
            files={"files": ("img.pdf", fh, "application/pdf")},
            data={"level": "extreme"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["page_count"] == 1
    assert body["output_bytes"] <= body["input_bytes"]


def test_ocr_adds_searchable_text_to_scan(client, tmp_path: Path):
    scanned = make_scanned_pdf(tmp_path / "scan.pdf", "INVOICE 98765")
    with open(scanned, "rb") as fh:
        res = client.post(
            "/api/tools/ocr",
            files={"files": ("scan.pdf", fh, "application/pdf")},
            data={"mode": "force", "include_txt": "false"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["details"]["words_recognized"] >= 1
    out_bytes = client.get(body["download_url"]).content
    doc = fitz.open(stream=out_bytes, filetype="pdf")
    extracted = doc[0].get_text("text")
    doc.close()
    assert "98765" in extracted or "INVOICE" in extracted.upper()


def test_pdfa_conversion_embeds_output_intent_and_xmp(client, tmp_path: Path):
    src = make_text_pdf(tmp_path / "arch.pdf", ["Archival record"])
    with open(src, "rb") as fh:
        res = client.post(
            "/api/tools/pdfa",
            files={"files": ("arch.pdf", fh, "application/pdf")},
            data={"conformance": "2b"},
        )
    assert res.status_code == 200
    out_pdf = tmp_path / "arch_pdfa.pdf"
    out_pdf.write_bytes(client.get(res.json()["download_url"]).content)

    with pikepdf.open(str(out_pdf)) as pdf:
        assert "/OutputIntents" in pdf.Root
        meta_xml = pdf.Root.Metadata.read_bytes().decode("utf-8", errors="replace")
        assert "pdfaid:part" in meta_xml
        assert "pdfaid:conformance" in meta_xml

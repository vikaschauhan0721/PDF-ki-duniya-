"""Tests for all PDF conversions: to-PDF and from-PDF."""
from __future__ import annotations

import zipfile
from io import BytesIO
from pathlib import Path

import fitz
import openpyxl
from docx import Document as DocxDocument
from pptx import Presentation

from tests.conftest import (
    make_sample_docx,
    make_sample_png,
    make_sample_pptx,
    make_sample_xlsx,
    make_table_pdf,
    make_text_pdf,
)


def test_images_and_office_and_html_to_pdf(client, tmp_path: Path):
    png1 = make_sample_png(tmp_path / "one.png", (220, 30, 30))
    png2 = make_sample_png(tmp_path / "two.png", (30, 120, 220))
    with open(png1, "rb") as f1, open(png2, "rb") as f2:
        res = client.post(
            "/api/tools/images-to-pdf",
            files=[("files", ("one.png", f1, "image/png")), ("files", ("two.png", f2, "image/png"))],
            data={"page_size": "A4", "orientation": "auto", "margin": "small", "merge_all": "true"},
        )
    assert res.status_code == 200
    assert res.json()["page_count"] == 2

    docx = make_sample_docx(tmp_path / "doc.docx")
    with open(docx, "rb") as fh:
        wres = client.post("/api/tools/word-to-pdf", files={"files": ("doc.docx", fh, "application/octet-stream")})
    assert wres.status_code == 200
    assert wres.json()["page_count"] >= 1

    xlsx = make_sample_xlsx(tmp_path / "sheet.xlsx")
    with open(xlsx, "rb") as fh:
        xres = client.post("/api/tools/excel-to-pdf", files={"files": ("sheet.xlsx", fh, "application/octet-stream")})
    assert xres.status_code == 200
    assert xres.json()["page_count"] >= 1

    pptx = make_sample_pptx(tmp_path / "deck.pptx")
    with open(pptx, "rb") as fh:
        pres = client.post("/api/tools/powerpoint-to-pdf", files={"files": ("deck.pptx", fh, "application/octet-stream")})
    assert pres.status_code == 200
    assert pres.json()["page_count"] == 1

    hres = client.post(
        "/api/tools/html-to-pdf",
        data={"html_content": "<html><body><h1>PDF Ki Duniya</h1><p>Self-hosted HTML PDF.</p></body></html>"},
    )
    assert hres.status_code == 200
    hdoc = fitz.open(stream=client.get(hres.json()["download_url"]).content, filetype="pdf")
    assert len(hdoc) >= 1
    assert "PDF Ki Duniya" in hdoc[0].get_text("text")
    hdoc.close()


def test_pdf_to_images_word_pptx_excel_markdown(client, tmp_path: Path):
    pdf = make_text_pdf(tmp_path / "rich.pdf", ["# Title\nHello world paragraph", "Second page text"], embed_image=True)
    tbl_pdf = make_table_pdf(tmp_path / "table.pdf")

    # PDF to JPG pages (2 pages -> ZIP)
    with open(pdf, "rb") as fh:
        img_res = client.post(
            "/api/tools/pdf-to-images",
            files={"file": ("rich.pdf", fh, "application/pdf")},
            data={"mode": "pages", "image_format": "jpg", "dpi": "100"},
        )
    assert img_res.status_code == 200
    with zipfile.ZipFile(BytesIO(client.get(img_res.json()["download_url"]).content)) as zf:
        assert len(zf.namelist()) == 2

    # Extract embedded image
    with open(pdf, "rb") as fh:
        ext_res = client.post(
            "/api/tools/pdf-to-images",
            files={"file": ("rich.pdf", fh, "application/pdf")},
            data={"mode": "extract"},
        )
    assert ext_res.status_code == 200
    assert ext_res.json()["details"]["images_created"] == 1

    # PDF to Word
    with open(pdf, "rb") as fh:
        wres = client.post("/api/tools/pdf-to-word", files={"files": ("rich.pdf", fh, "application/pdf")})
    assert wres.status_code == 200
    docx_bytes = client.get(wres.json()["download_url"]).content
    doc_out = DocxDocument(BytesIO(docx_bytes))
    assert any("Hello world" in p.text for p in doc_out.paragraphs)

    # PDF to PowerPoint
    with open(pdf, "rb") as fh:
        pres = client.post("/api/tools/pdf-to-powerpoint", files={"files": ("rich.pdf", fh, "application/pdf")})
    assert pres.status_code == 200
    prs_out = Presentation(BytesIO(client.get(pres.json()["download_url"]).content))
    assert len(prs_out.slides) == 2

    # PDF to Excel
    with open(tbl_pdf, "rb") as fh:
        xres = client.post("/api/tools/pdf-to-excel", files={"files": ("table.pdf", fh, "application/pdf")})
    assert xres.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(client.get(xres.json()["download_url"]).content))
    assert wb.active["A1"].value == "Item"
    assert wb.active["B2"].value == "10"

    # PDF to Markdown
    with open(pdf, "rb") as fh:
        mres = client.post("/api/tools/pdf-to-markdown", files={"files": ("rich.pdf", fh, "application/pdf")})
    assert mres.status_code == 200
    md_text = client.get(mres.json()["download_url"]).content.decode("utf-8")
    assert "Hello world" in md_text

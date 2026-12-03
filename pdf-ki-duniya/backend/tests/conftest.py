"""Shared test fixtures generating real PDF, Office, HTML, and image inputs."""
from __future__ import annotations

import io
import os
from pathlib import Path

import fitz
import openpyxl
import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    data_dir = tmp_path / "pkd_data"
    monkeypatch.setenv("PKD_DATA_DIR", str(data_dir))
    import app.config as cfg

    monkeypatch.setattr(cfg, "DATA_DIR", data_dir)
    monkeypatch.setattr(cfg, "JOBS_DIR", data_dir / "jobs")
    monkeypatch.setattr(cfg, "SETTINGS_FILE", data_dir / "settings.json")
    monkeypatch.setattr(cfg, "WORKFLOWS_FILE", data_dir / "workflows.json")
    monkeypatch.setattr(cfg, "HISTORY_FILE", data_dir / "history.json")
    cfg.ensure_data_dirs()

    from app.main import app

    with TestClient(app) as c:
        yield c


def make_text_pdf(path: Path, pages: list[str], *, embed_image: bool = False) -> Path:
    doc = fitz.open()
    for idx, text in enumerate(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_textbox(fitz.Rect(48, 48, 547, 450), text, fontsize=12, fontname="helv")
        if embed_image and idx == 0:
            im = Image.new("RGB", (200, 120), (37, 99, 235))
            draw = ImageDraw.Draw(im)
            draw.rectangle([20, 20, 180, 100], fill=(229, 50, 45))
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            page.insert_image(fitz.Rect(48, 480, 248, 600), stream=buf.getvalue())
    doc.save(str(path))
    doc.close()
    return path


def make_table_pdf(path: Path) -> Path:
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    tbl = Table(
        [
            ["Item", "Qty", "Price"],
            ["Widget A", "10", "$25.00"],
            ["Widget B", "4", "$90.00"],
        ]
    )
    tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)]))
    doc.build([tbl])
    return path


def make_scanned_pdf(path: Path, text: str = "INVOICE NUMBER 98765") -> Path:
    img = Image.new("RGB", (900, 300), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = None
    for fp in (r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if Path(fp).is_file():
            font = ImageFont.truetype(fp, size=48)
            break
    draw.text((40, 110), text, fill=(10, 10, 10), font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    doc = fitz.open()
    page = doc.new_page(width=595, height=220)
    page.insert_image(fitz.Rect(10, 10, 585, 210), stream=buf.getvalue())
    doc.save(str(path))
    doc.close()
    return path


def make_sample_png(path: Path, color: tuple[int, int, int] = (200, 40, 40)) -> Path:
    im = Image.new("RGB", (400, 300), color)
    draw = ImageDraw.Draw(im)
    draw.rectangle([40, 40, 360, 260], outline=(255, 255, 255), width=6)
    im.save(path, format="PNG")
    return path


def make_sample_docx(path: Path) -> Path:
    doc = DocxDocument()
    doc.add_heading("Project Proposal", level=1)
    doc.add_paragraph("PDF Ki Duniya converts Word documents cleanly into PDF.")
    doc.save(str(path))
    return path


def make_sample_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(["Category", "Amount"])
    ws.append(["Hosting", 15])
    ws.append(["Domain", 12])
    wb.save(str(path))
    return path


def make_sample_pptx(path: Path) -> Path:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Quarterly Update"
    slide.placeholders[1].text = "All milestones completed on time."
    prs.save(str(path))
    return path

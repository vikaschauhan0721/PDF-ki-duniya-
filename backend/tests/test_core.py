"""Tests for core PDF operations: inspect, merge, split, remove, extract, organize, rotate, crop, repair."""
from __future__ import annotations

import json
import zipfile
from io import BytesIO
from pathlib import Path

import fitz

from tests.conftest import make_text_pdf


def test_inspect_and_render_page(client, tmp_path: Path):
    pdf = make_text_pdf(tmp_path / "sample.pdf", ["Page one hello", "Page two world"])
    with open(pdf, "rb") as fh:
        res = client.post("/api/inspect", files={"file": ("sample.pdf", fh, "application/pdf")})
    assert res.status_code == 200
    body = res.json()
    assert body["page_count"] == 2
    assert body["has_text"] is True
    assert body["pages"][0]["thumbnail"].startswith("data:image/png;base64,")

    with open(pdf, "rb") as fh:
        ren = client.post(
            "/api/render-page",
            files={"file": ("sample.pdf", fh, "application/pdf")},
            data={"page": "2", "dpi": "100"},
        )
    assert ren.status_code == 200
    assert ren.headers["content-type"] == "image/png"
    assert ren.content[:4] == b"\x89PNG"


def test_merge_split_remove_extract_organize_rotate_crop_repair(client, tmp_path: Path):
    p1 = make_text_pdf(tmp_path / "a.pdf", ["A1", "A2"])
    p2 = make_text_pdf(tmp_path / "b.pdf", ["B1", "B2", "B3"])

    # Merge
    with open(p1, "rb") as f1, open(p2, "rb") as f2:
        res = client.post(
            "/api/tools/merge",
            files=[("files", ("a.pdf", f1, "application/pdf")), ("files", ("b.pdf", f2, "application/pdf"))],
        )
    assert res.status_code == 200
    merged_bytes = client.get(res.json()["download_url"]).content
    merged_path = tmp_path / "merged.pdf"
    merged_path.write_bytes(merged_bytes)
    assert res.json()["page_count"] == 5

    # Split into fixed 2-page chunks (3 files in ZIP)
    with open(merged_path, "rb") as fh:
        sp = client.post(
            "/api/tools/split",
            files={"file": ("merged.pdf", fh, "application/pdf")},
            data={"mode": "fixed", "every_n": "2"},
        )
    assert sp.status_code == 200
    zip_bytes = client.get(sp.json()["download_url"]).content
    with zipfile.ZipFile(BytesIO(zip_bytes)) as zf:
        assert len(zf.namelist()) == 3

    # Remove pages 2 and 4
    with open(merged_path, "rb") as fh:
        rm = client.post(
            "/api/tools/remove-pages",
            files={"file": ("merged.pdf", fh, "application/pdf")},
            data={"pages": "2,4"},
        )
    assert rm.status_code == 200
    assert rm.json()["page_count"] == 3

    # Extract pages 1,3,5 into single PDF
    with open(merged_path, "rb") as fh:
        ex = client.post(
            "/api/tools/extract-pages",
            files={"file": ("merged.pdf", fh, "application/pdf")},
            data={"pages": "1,3,5", "separate": "false"},
        )
    assert ex.status_code == 200
    ex_doc = fitz.open(stream=client.get(ex.json()["download_url"]).content, filetype="pdf")
    assert len(ex_doc) == 3
    assert "B1" in ex_doc[1].get_text("text")
    ex_doc.close()

    # Organize (reverse pages across two files + rotate)
    items = [
        {"file_index": 1, "page_index": 2, "rotation": 90},
        {"file_index": 0, "page_index": 0, "rotation": 0},
    ]
    with open(p1, "rb") as f1, open(p2, "rb") as f2:
        org = client.post(
            "/api/tools/organize",
            files=[("files", ("a.pdf", f1, "application/pdf")), ("files", ("b.pdf", f2, "application/pdf"))],
            data={"items_json": json.dumps(items)},
        )
    assert org.status_code == 200
    org_doc = fitz.open(stream=client.get(org.json()["download_url"]).content, filetype="pdf")
    assert len(org_doc) == 2
    assert org_doc[0].rotation == 90
    org_doc.close()

    # Rotate
    with open(p1, "rb") as fh:
        rot = client.post(
            "/api/tools/rotate",
            files={"files": ("a.pdf", fh, "application/pdf")},
            data={"angle": "180", "pages": "1"},
        )
    assert rot.status_code == 200
    rot_doc = fitz.open(stream=client.get(rot.json()["download_url"]).content, filetype="pdf")
    assert rot_doc[0].rotation == 180
    assert rot_doc[1].rotation == 0
    rot_doc.close()

    # Crop
    with open(p1, "rb") as fh:
        crop = client.post(
            "/api/tools/crop",
            files={"file": ("a.pdf", fh, "application/pdf")},
            data={"box_json": json.dumps({"x": 0.1, "y": 0.1, "width": 0.8, "height": 0.8})},
        )
    assert crop.status_code == 200
    crop_doc = fitz.open(stream=client.get(crop.json()["download_url"]).content, filetype="pdf")
    assert crop_doc[0].rect.width < 595
    crop_doc.close()

    # Repair (valid & slightly truncated xref tail)
    broken = tmp_path / "broken.pdf"
    raw = p1.read_bytes()
    broken.write_bytes(raw[:-25])
    with open(broken, "rb") as fh:
        rep = client.post("/api/tools/repair", files={"files": ("broken.pdf", fh, "application/pdf")})
    assert rep.status_code == 200
    assert rep.json()["details"]["pages_recovered"] == 2

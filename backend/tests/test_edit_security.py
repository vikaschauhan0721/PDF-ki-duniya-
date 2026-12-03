"""Tests for edit, watermark, page numbers, forms, scan, protect/unlock, redact, sign, compare."""
from __future__ import annotations

import base64
import json
from io import BytesIO
from pathlib import Path

import fitz
import pikepdf
from PIL import Image

from tests.conftest import make_sample_png, make_text_pdf


def test_edit_watermark_page_numbers_forms_scan(client, tmp_path: Path):
    pdf = make_text_pdf(tmp_path / "base.pdf", ["Page 1 body", "Page 2 body"])
    png = make_sample_png(tmp_path / "stamp.png")
    b64_png = "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode("ascii")

    # Edit PDF (text + highlight + rect + draw + image)
    ops = [
        {"type": "text", "page": 1, "x": 0.1, "y": 0.2, "text": "Added Note", "fontSize": 14, "color": "#111827"},
        {"type": "highlight", "page": 1, "x": 0.1, "y": 0.1, "width": 0.3, "height": 0.05},
        {"type": "draw", "page": 1, "points": [[0.1, 0.5], [0.4, 0.55]], "color": "#E5322D", "strokeWidth": 3},
        {"type": "image", "page": 2, "x": 0.2, "y": 0.2, "width": 0.2, "height": 0.15, "dataUrl": b64_png},
    ]
    with open(pdf, "rb") as fh:
        ed = client.post(
            "/api/tools/edit",
            files={"file": ("base.pdf", fh, "application/pdf")},
            data={"operations_json": json.dumps(ops)},
        )
    assert ed.status_code == 200
    assert ed.json()["details"]["elements_applied"] == 4

    # Watermark
    with open(pdf, "rb") as fh:
        wm = client.post(
            "/api/tools/watermark",
            files={"files": ("base.pdf", fh, "application/pdf")},
            data={"kind": "text", "text": "CONFIDENTIAL", "position": "tile", "opacity": "0.3"},
        )
    assert wm.status_code == 200
    assert wm.json()["details"]["pages_watermarked"] == 2

    # Page numbers
    with open(pdf, "rb") as fh:
        pn = client.post(
            "/api/tools/page-numbers",
            files={"files": ("base.pdf", fh, "application/pdf")},
            data={"fmt": "page_n_of_total", "position": "bottom-center"},
        )
    assert pn.status_code == 200
    pn_doc = fitz.open(stream=client.get(pn.json()["download_url"]).content, filetype="pdf")
    assert "Page 2 of 2" in pn_doc[1].get_text("text")
    pn_doc.close()

    # Forms: create fillable fields, then inspect and fill them
    new_fields = [
        {"page": 1, "kind": "text", "name": "full_name", "x": 0.1, "y": 0.3, "width": 0.3, "height": 0.04, "defaultValue": ""},
        {"page": 1, "kind": "checkbox", "name": "agree", "x": 0.1, "y": 0.38, "width": 0.04, "height": 0.04, "defaultValue": False},
    ]
    with open(pdf, "rb") as fh:
        f_create = client.post(
            "/api/tools/forms",
            files={"file": ("base.pdf", fh, "application/pdf")},
            data={"new_fields_json": json.dumps(new_fields)},
        )
    assert f_create.status_code == 200
    form_pdf = tmp_path / "with_form.pdf"
    form_pdf.write_bytes(client.get(f_create.json()["download_url"]).content)

    with open(form_pdf, "rb") as fh:
        insp = client.post("/api/inspect", files={"file": ("with_form.pdf", fh, "application/pdf")})
    assert insp.status_code == 200
    names = {f["name"] for f in insp.json()["form_fields"]}
    assert {"full_name", "agree"} <= names

    with open(form_pdf, "rb") as fh:
        f_fill = client.post(
            "/api/tools/forms",
            files={"file": ("with_form.pdf", fh, "application/pdf")},
            data={"field_values_json": json.dumps({"full_name": "Vikas Kumar", "agree": True})},
        )
    assert f_fill.status_code == 200
    assert f_fill.json()["details"]["fields_updated"] == 2

    # Scan to PDF
    with open(png, "rb") as fh:
        sc = client.post(
            "/api/tools/scan-to-pdf",
            files={"files": ("scan1.png", fh, "image/png")},
            data={"filter_mode": "bw"},
        )
    assert sc.status_code == 200
    assert sc.json()["details"]["pages_scanned"] == 1


def test_protect_unlock_redact_sign_compare(client, tmp_path: Path):
    pdf = make_text_pdf(
        tmp_path / "secret.pdf",
        ["Contact alice@example.com or 9876543210. SecretCodeXYZ stays hidden."],
    )
    pdf_v2 = make_text_pdf(
        tmp_path / "secret_v2.pdf",
        ["Contact bob@example.com or 9876543210. Updated line here."],
    )

    # Protect with AES-256
    with open(pdf, "rb") as fh:
        prot = client.post(
            "/api/tools/protect",
            files={"files": ("secret.pdf", fh, "application/pdf")},
            data={"user_password": "mypassword123", "allow_print": "true", "allow_copy": "false"},
        )
    assert prot.status_code == 200
    locked_path = tmp_path / "locked.pdf"
    locked_path.write_bytes(client.get(prot.json()["download_url"]).content)

    with pikepdf.open(str(locked_path), password="mypassword123") as p:
        assert p.is_encrypted

    # Unlock with wrong password fails cleanly (400)
    with open(locked_path, "rb") as fh:
        bad = client.post(
            "/api/tools/unlock",
            files={"files": ("locked.pdf", fh, "application/pdf")},
            data={"password": "wrong"},
        )
    assert bad.status_code == 400

    # Unlock with right password succeeds
    with open(locked_path, "rb") as fh:
        unl = client.post(
            "/api/tools/unlock",
            files={"files": ("locked.pdf", fh, "application/pdf")},
            data={"password": "mypassword123"},
        )
    assert unl.status_code == 200
    unlocked_bytes = client.get(unl.json()["download_url"]).content
    with pikepdf.open(BytesIO(unlocked_bytes)) as p:
        assert not p.is_encrypted

    # Redact (permanent removal of email + keyword)
    with open(pdf, "rb") as fh:
        red = client.post(
            "/api/tools/redact",
            files={"file": ("secret.pdf", fh, "application/pdf")},
            data={
                "keywords_json": json.dumps(["SecretCodeXYZ"]),
                "patterns_json": json.dumps(["email"]),
            },
        )
    assert red.status_code == 200
    red_doc = fitz.open(stream=client.get(red.json()["download_url"]).content, filetype="pdf")
    red_text = red_doc[0].get_text("text")
    red_doc.close()
    assert "alice@example.com" not in red_text
    assert "SecretCodeXYZ" not in red_text

    # Sign PDF (typed signature + X.509 cryptographic signature)
    placements = [{"page": 1, "x": 0.6, "y": 0.75, "width": 0.25, "height": 0.08, "typedText": "Vikas", "includeDate": True}]
    with open(pdf, "rb") as fh:
        sig = client.post(
            "/api/tools/sign",
            files={"file": ("secret.pdf", fh, "application/pdf")},
            data={
                "placements_json": json.dumps(placements),
                "signer_name": "Vikas",
                "digital_cert": "true",
            },
        )
    assert sig.status_code == 200
    assert sig.json()["details"]["cryptographic_signature"] is True

    # Compare PDF
    with open(pdf, "rb") as f1, open(pdf_v2, "rb") as f2:
        cmp_res = client.post(
            "/api/tools/compare",
            files=[("file_a", ("secret.pdf", f1, "application/pdf")), ("file_b", ("secret_v2.pdf", f2, "application/pdf"))],
        )
    assert cmp_res.status_code == 200
    details = cmp_res.json()["details"]
    assert details["pages_with_changes"] == 1
    assert details["page_results"][0]["visual_diff_percent"] > 0

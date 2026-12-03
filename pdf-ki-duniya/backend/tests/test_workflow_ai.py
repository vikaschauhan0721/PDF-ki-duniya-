"""Tests for AI Summarizer, Translate guardrails, Custom Workflows, Settings, and History."""
from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import pikepdf

from tests.conftest import make_text_pdf


def test_summarizer_qa_translate_and_settings(client, tmp_path: Path):
    pdf = make_text_pdf(
        tmp_path / "article.pdf",
        [
            "Solar panels convert sunlight directly into electricity using photovoltaic cells. "
            "Modern rooftop solar systems reduce household electricity bills significantly. "
            "Battery storage allows homeowners to use solar energy during evening peak hours."
        ],
    )

    with open(pdf, "rb") as fh:
        sres = client.post(
            "/api/tools/summarize",
            files={"file": ("article.pdf", fh, "application/pdf")},
            data={"length": "short"},
        )
    assert sres.status_code == 200
    assert sres.json()["details"]["mode"] == "local-extractive"
    assert "solar" in sres.json()["details"]["summary"].lower()

    with open(pdf, "rb") as fh:
        qres = client.post(
            "/api/tools/summarize",
            files={"file": ("article.pdf", fh, "application/pdf")},
            data={"question": "What do battery storage systems allow?"},
        )
    assert qres.status_code == 200
    assert "evening" in qres.json()["details"]["answer"].lower()

    # Translate without an AI provider configured returns clean 400 guidance
    with open(pdf, "rb") as fh:
        tres = client.post(
            "/api/tools/translate",
            files={"file": ("article.pdf", fh, "application/pdf")},
            data={"target_language": "Hindi"},
        )
    assert tres.status_code == 400
    assert "Settings" in tres.json()["detail"]

    # Settings API masks API keys on read
    put_res = client.put(
        "/api/settings",
        json={"ai_provider": "gemini", "ai_api_key": "secret-test-key-1234"},
    )
    assert put_res.status_code == 200
    assert put_res.json()["ai_api_key"] == "****1234"
    assert put_res.json()["has_api_key"] is True


def test_workflow_execution_and_presets_and_history(client, tmp_path: Path):
    p1 = make_text_pdf(tmp_path / "w1.pdf", ["Document one"])
    p2 = make_text_pdf(tmp_path / "w2.pdf", ["Document two"])

    steps = [
        {"tool": "merge", "params": {}},
        {"tool": "compress", "params": {"level": "recommended"}},
        {"tool": "page_numbers", "params": {"position": "bottom-center", "format": "n_of_total"}},
        {"tool": "watermark", "params": {"text": "INTERNAL", "opacity": 0.2}},
        {"tool": "protect", "params": {"user_password": "wfpass"}},
    ]
    with open(p1, "rb") as f1, open(p2, "rb") as f2:
        wres = client.post(
            "/api/tools/workflow",
            files=[("files", ("w1.pdf", f1, "application/pdf")), ("files", ("w2.pdf", f2, "application/pdf"))],
            data={"steps_json": json.dumps(steps)},
        )
    assert wres.status_code == 200
    assert wres.json()["details"]["steps_executed"] == 5

    out_bytes = client.get(wres.json()["download_url"]).content
    with pikepdf.open(BytesIO(out_bytes), password="wfpass") as p:
        assert len(p.pages) == 2

    # Save & delete custom workflow preset
    save_res = client.post(
        "/api/workflows",
        json={
            "id": "my-preset",
            "name": "My Preset",
            "description": "Compress and protect",
            "steps": [{"tool": "compress", "params": {"level": "extreme"}}],
        },
    )
    assert save_res.status_code == 200
    assert any(w["id"] == "my-preset" for w in save_res.json())

    del_res = client.delete("/api/workflows/my-preset")
    assert del_res.status_code == 200
    assert all(w["id"] != "my-preset" for w in del_res.json())

    # History recorded and clearable
    hist = client.get("/api/history")
    assert hist.status_code == 200
    assert len(hist.json()) >= 1
    clr = client.delete("/api/history")
    assert clr.status_code == 200
    assert client.get("/api/history").json() == []

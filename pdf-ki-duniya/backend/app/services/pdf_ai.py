"""PDF Intelligence services: local extractive & BYOK LLM Summarizer, Q&A, and Translator."""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import fitz
import httpx

from ..config import load_settings
from .common import PdfProcessingError, open_fitz_doc, stem_of

_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "else", "when", "at", "by",
    "for", "with", "about", "against", "between", "into", "through", "during", "before",
    "after", "above", "below", "to", "from", "up", "down", "in", "out", "on", "off",
    "over", "under", "again", "further", "once", "here", "there", "all", "any", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor", "not", "only",
    "own", "same", "so", "than", "too", "very", "can", "will", "just", "should", "now",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had", "do",
    "does", "did", "this", "that", "these", "those", "it", "its", "of", "as", "we",
    "you", "they", "he", "she", "their", "our", "your",
}


def _extract_pages_text(src_path: Path, password: str | None = None) -> list[dict[str, Any]]:
    doc = open_fitz_doc(src_path, password)
    pages: list[dict[str, Any]] = []
    try:
        for i, page in enumerate(doc):
            pages.append({"page": i + 1, "text": page.get_text("text").strip()})
        return pages
    finally:
        doc.close()


def _tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-zA-Z0-9\u0900-\u097F]{2,}", text.lower()) if w not in _STOPWORDS]


def _split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?।])\s+", cleaned)
    return [s.strip() for s in parts if len(s.strip()) >= 25]


def _extractive_summary(pages: list[dict[str, Any]], length: str = "medium") -> dict[str, Any]:
    full_text = "\n".join(p["text"] for p in pages if p["text"])
    if not full_text.strip():
        raise PdfProcessingError("No selectable text found in this PDF. Run 'OCR PDF' first on scanned documents.")

    words = _tokenize(full_text)
    freq = Counter(words)
    max_f = max(freq.values(), default=1)
    weights = {w: c / max_f for w, c in freq.items()}

    sentence_records: list[tuple[int, int, float, str]] = []
    idx = 0
    for p in pages:
        for s in _split_sentences(p["text"]):
            toks = _tokenize(s)
            if len(toks) < 4:
                continue
            score = sum(weights.get(t, 0.0) for t in toks) / math.sqrt(len(toks))
            if p["page"] == 1:
                score *= 1.1
            sentence_records.append((idx, p["page"], score, s))
            idx += 1

    target_count = {"short": 4, "medium": 7, "detailed": 12}.get(length, 7)
    top = sorted(sentence_records, key=lambda x: x[2], reverse=True)[:target_count]
    top_ordered = sorted(top, key=lambda x: x[0])

    if not top_ordered:
        snippet = full_text[:1000].strip()
        return {
            "summary": snippet,
            "key_points": [snippet[:240]],
            "top_keywords": [w for w, _ in freq.most_common(10)],
        }

    key_points = [f"[Page {pg}] {sent}" for _, pg, _, sent in top_ordered]
    summary = " ".join(sent for _, _, _, sent in top_ordered[: min(4, len(top_ordered))])
    return {
        "summary": summary,
        "key_points": key_points,
        "top_keywords": [w for w, _ in freq.most_common(10)],
    }


def _extractive_answer(pages: list[dict[str, Any]], question: str) -> str:
    q_tokens = set(_tokenize(question))
    if not q_tokens:
        raise PdfProcessingError("Ask a specific question with keywords from the document.")

    scored: list[tuple[float, int, str]] = []
    for p in pages:
        for s in _split_sentences(p["text"]):
            s_tokens = set(_tokenize(s))
            overlap = len(q_tokens & s_tokens)
            if overlap > 0:
                score = overlap / math.sqrt(max(1, len(s_tokens)))
                scored.append((score, p["page"], s))

    if not scored:
        return "No matching passages were found in the document text for that question. Try rephrasing with key terms or configuring an AI provider in Settings."

    top = sorted(scored, key=lambda x: x[0], reverse=True)[:4]
    lines = ["Best matching passages from the document (local search):"]
    for _, pg, sent in top:
        lines.append(f"- (Page {pg}) {sent}")
    return "\n".join(lines)


def _call_configured_llm(prompt: str, system_prompt: str = "You are a concise document assistant.") -> tuple[str, str] | None:
    """Call user-configured Gemini, OpenAI, or local Ollama endpoint; returns (text, provider) or None."""
    settings = load_settings()
    provider = str(settings.get("ai_provider") or "none").lower()
    if provider == "none":
        return None

    api_key = str(settings.get("ai_api_key") or "").strip()
    model = str(settings.get("ai_model") or "").strip()
    base_url = str(settings.get("ai_base_url") or "").strip().rstrip("/")

    if provider == "gemini":
        if not api_key:
            raise PdfProcessingError("Gemini is selected in Settings, but no API key is configured.")
        mdl = model or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": prompt}]}],
        }
        resp = httpx.post(url, params={"key": api_key}, json=payload, timeout=90.0)
        if resp.status_code >= 400:
            raise PdfProcessingError(f"Gemini API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return text, f"gemini ({mdl})"

    if provider == "openai":
        if not api_key:
            raise PdfProcessingError("OpenAI-compatible provider is selected in Settings, but no API key is configured.")
        mdl = model or "gpt-4o-mini"
        endpoint = (base_url or "https://api.openai.com/v1") + "/chat/completions"
        resp = httpx.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": mdl,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
            },
            timeout=90.0,
        )
        if resp.status_code >= 400:
            raise PdfProcessingError(f"OpenAI API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        return data["choices"][0]["message"]["content"], f"openai ({mdl})"

    if provider == "ollama":
        mdl = model or "llama3.2"
        endpoint = (base_url or "http://localhost:11434") + "/api/chat"
        resp = httpx.post(
            endpoint,
            json={
                "model": mdl,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=120.0,
        )
        if resp.status_code >= 400:
            raise PdfProcessingError(f"Ollama API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        return data["message"]["content"], f"ollama ({mdl})"

    return None


def summarize_pdf(
    src_path: Path,
    out_path: Path,
    *,
    length: str = "medium",
    question: str | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    """Summarize or answer questions about a PDF using local extraction or BYOK LLM."""
    pages = _extract_pages_text(src_path, password)
    full_text = "\n\n".join(f"[Page {p['page']}]\n{p['text']}" for p in pages if p["text"])
    if not full_text.strip():
        raise PdfProcessingError("No selectable text found in this PDF. Run 'OCR PDF' first.")

    word_count = len(full_text.split())
    char_count = len(full_text)
    reading_mins = max(1, round(word_count / 220))

    llm_out = None
    excerpt = full_text[:32000]
    if question and question.strip():
        prompt = f"Answer the user's question concisely using only the PDF text below. Cite page numbers.\n\nQuestion: {question.strip()}\n\nDocument:\n{excerpt}"
        llm_out = _call_configured_llm(prompt)
        if llm_out:
            answer_txt, provider_label = llm_out
            report_md = f"# Question & Answer: {src_path.name}\n\n**Question:** {question.strip()}\n\n**Answer ({provider_label}):**\n\n{answer_txt}\n"
            out_path.write_text(report_md, encoding="utf-8")
            return {
                "mode": provider_label,
                "pages": len(pages),
                "word_count": word_count,
                "reading_minutes": reading_mins,
                "answer": answer_txt,
                "markdown_report": report_md,
            }
        answer_txt = _extractive_answer(pages, question.strip())
        report_md = f"# Question & Answer: {src_path.name}\n\n**Question:** {question.strip()}\n\n{answer_txt}\n"
        out_path.write_text(report_md, encoding="utf-8")
        return {
            "mode": "local-extractive",
            "pages": len(pages),
            "word_count": word_count,
            "reading_minutes": reading_mins,
            "answer": answer_txt,
            "markdown_report": report_md,
        }

    prompt = (
        f"Provide a {length} structured summary of the PDF below with:\n"
        "1. Executive Summary (1 short paragraph)\n"
        "2. Key Takeaways (bullet points with page numbers)\n"
        "3. Main Topics / Sections\n\n"
        f"Document:\n{excerpt}"
    )
    llm_out = _call_configured_llm(prompt)
    if llm_out:
        summary_md, provider_label = llm_out
        report_md = f"# Summary: {src_path.name}\n\n_Generated via {provider_label}_\n\n{summary_md}\n"
        out_path.write_text(report_md, encoding="utf-8")
        return {
            "mode": provider_label,
            "pages": len(pages),
            "word_count": word_count,
            "char_count": char_count,
            "reading_minutes": reading_mins,
            "summary": summary_md,
            "key_points": [],
            "top_keywords": [],
            "markdown_report": report_md,
        }

    ext = _extractive_summary(pages, length=length)
    bullets = "\n".join(f"- {pt}" for pt in ext["key_points"])
    kw = ", ".join(ext["top_keywords"])
    report_md = (
        f"# Summary: {src_path.name}\n\n"
        f"**Pages:** {len(pages)} | **Words:** {word_count} | **Est. reading time:** {reading_mins} min\n\n"
        f"## Executive Summary\n\n{ext['summary']}\n\n"
        f"## Key Sentences\n\n{bullets}\n\n"
        f"## Top Terms\n\n{kw}\n"
    )
    out_path.write_text(report_md, encoding="utf-8")
    return {
        "mode": "local-extractive",
        "pages": len(pages),
        "word_count": word_count,
        "char_count": char_count,
        "reading_minutes": reading_mins,
        "summary": ext["summary"],
        "key_points": ext["key_points"],
        "top_keywords": ext["top_keywords"],
        "markdown_report": report_md,
    }


def translate_pdf(
    src_path: Path,
    out_dir: Path,
    *,
    target_language: str = "English",
    password: str | None = None,
) -> tuple[list[Path], dict[str, Any]]:
    """Translate PDF text block-by-block using the configured AI provider and rebuild a clean PDF."""
    settings = load_settings()
    if str(settings.get("ai_provider") or "none").lower() == "none":
        raise PdfProcessingError(
            "Translate PDF requires an AI provider (Gemini, OpenAI, or local Ollama) configured in Settings."
        )

    doc = open_fitz_doc(src_path, password)
    base = stem_of(src_path.name)
    out_pdf = out_dir / f"{base}_{target_language.lower()}.pdf"
    out_md = out_dir / f"{base}_{target_language.lower()}.md"
    translated_md_parts: list[str] = []
    provider_label = ""
    blocks_translated = 0

    try:
        total_pages = len(doc)
        for pno, page in enumerate(doc):
            blocks = [b for b in page.get_text("blocks") if len(b) >= 5 and str(b[4]).strip() and b[6] == 0]
            if not blocks:
                continue

            numbered = [f"[{i}] {str(b[4]).strip()}" for i, b in enumerate(blocks)]
            prompt = (
                f"Translate every numbered block below into {target_language}. "
                "Keep the exact [N] prefix on each block and preserve meaning cleanly. Output ONLY the translated [N] blocks.\n\n"
                + "\n\n".join(numbered)
            )
            res = _call_configured_llm(prompt, system_prompt="You are an accurate document translator.")
            if not res:
                raise PdfProcessingError("No AI provider configured in Settings.")
            translated_raw, provider_label = res

            # Parse [N] translated blocks
            parsed: dict[int, str] = {}
            matches = list(re.finditer(r"\[(\d+)\]\s*", translated_raw))
            for idx, m in enumerate(matches):
                block_id = int(m.group(1))
                start = m.end()
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(translated_raw)
                parsed[block_id] = translated_raw[start:end].strip()

            # Redact original text regions cleanly and insert translated text in same layout boxes
            for i, b in enumerate(blocks):
                rect = fitz.Rect(b[0], b[1], b[2], b[3])
                page.add_redact_annot(rect, fill=(1, 1, 1))
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)

            page_md_lines = [f"## Page {pno + 1}"]
            for i, b in enumerate(blocks):
                new_txt = parsed.get(i) or str(b[4]).strip()
                rect = fitz.Rect(b[0], b[1], b[2], b[3])
                page.insert_textbox(rect, new_txt, fontsize=10, fontname="helv", color=(0.1, 0.1, 0.1))
                page_md_lines.append(new_txt)
                blocks_translated += 1
            translated_md_parts.append("\n\n".join(page_md_lines))

        doc.save(str(out_pdf), garbage=3, deflate=True)
    finally:
        doc.close()

    out_md.write_text("\n\n".join(translated_md_parts), encoding="utf-8")
    return [out_pdf, out_md], {
        "pages": total_pages,
        "blocks_translated": blocks_translated,
        "target_language": target_language,
        "provider": provider_label,
    }

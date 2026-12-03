"""Tool execution endpoints for all 34 PDF Ki Duniya tools + batch ZIP support."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import fitz
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from ..models import JobResult
from ..services.common import (
    PdfProcessingError,
    _guess_mime,
    create_job_dir,
    package_batch_outputs,
    record_history,
    safe_filename,
    stem_of,
)
from ..services.pdf_ai import summarize_pdf, translate_pdf
from ..services.pdf_convert import (
    html_to_pdf,
    images_to_pdf,
    office_to_pdf,
    pdf_to_excel,
    pdf_to_images,
    pdf_to_markdown,
    pdf_to_pptx,
    pdf_to_word,
)
from ..services.pdf_core import (
    crop_pdf,
    extract_pages,
    merge_pdfs,
    organize_pdf,
    remove_pages,
    repair_pdf,
    rotate_pdf,
    split_pdf,
)
from ..services.pdf_edit import (
    add_page_numbers,
    add_watermark,
    apply_pdf_forms,
    edit_pdf,
    scan_to_pdf,
)
from ..services.pdf_optimize import compress_pdf, convert_to_pdfa, ocr_pdf
from ..services.pdf_security import compare_pdfs, protect_pdf, redact_pdf, sign_pdf, unlock_pdf
from ..services.workflow import run_workflow

router = APIRouter(prefix="/api/tools", tags=["tools"])


async def _save_uploads(files: list[UploadFile], job_dir: Path, prefix: str = "in") -> tuple[list[Path], int]:
    """Persist uploaded files inside job_dir and return (paths, total_bytes)."""
    if not files:
        raise PdfProcessingError("No input file uploaded.")
    paths: list[Path] = []
    total_bytes = 0
    for idx, uf in enumerate(files):
        fname = safe_filename(uf.filename, f"file_{idx + 1}.pdf")
        dest = job_dir / f"{prefix}_{idx}_{fname}"
        data = await uf.read()
        if not data:
            raise PdfProcessingError(f"Uploaded file '{fname}' is empty.")
        dest.write_bytes(data)
        total_bytes += len(data)
        paths.append(dest)
    return paths, total_bytes


def _parse_json_field(raw: str | None, default: Any) -> Any:
    if not raw or not raw.strip():
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PdfProcessingError(f"Invalid JSON parameter: {exc}") from exc


def _build_result(
    job_id: str,
    tool: str,
    out_file: Path,
    input_bytes: int,
    summary: str,
    details: dict[str, Any] | None = None,
    page_count: int | None = None,
) -> JobResult:
    if page_count is None and out_file.suffix.lower() == ".pdf":
        try:
            doc = fitz.open(str(out_file))
            page_count = len(doc)
            doc.close()
        except Exception:
            page_count = None

    out_bytes = out_file.stat().st_size
    download_url = f"/api/jobs/{job_id}/file/{out_file.name}"
    result = JobResult(
        job_id=job_id,
        tool=tool,
        filename=out_file.name,
        download_url=download_url,
        mime_type=_guess_mime(out_file),
        input_bytes=input_bytes,
        output_bytes=out_bytes,
        page_count=page_count,
        summary=summary,
        details=details or {},
    )
    record_history(
        {
            "job_id": job_id,
            "tool": tool,
            "filename": out_file.name,
            "download_url": download_url,
            "input_bytes": input_bytes,
            "output_bytes": out_bytes,
            "summary": summary,
        }
    )
    return result


async def _run_batch(
    tool_id: str,
    files: list[UploadFile],
    zip_name: str,
    worker: Callable[[Path, Path, int], tuple[list[Path], dict[str, Any]]],
    summary_builder: Callable[[list[dict[str, Any]]], str],
    *,
    force_zip: bool = False,
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads(files, job_dir)
        all_outputs: list[Path] = []
        per_file_details: list[dict[str, Any]] = []
        for idx, src in enumerate(saved):
            outs, info = worker(src, job_dir, idx)
            all_outputs.extend(outs)
            per_file_details.append({"file": src.name.split("_", 2)[-1], **info})

        final_file, _ = package_batch_outputs(all_outputs, job_dir, zip_name, force_zip=force_zip)
        details: dict[str, Any] = (
            per_file_details[0]
            if len(per_file_details) == 1
            else {"batch_count": len(saved), "files": per_file_details}
        )
        return _build_result(job_id, tool_id, final_file, input_bytes, summary_builder(per_file_details), details)
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{tool_id} failed: {exc}") from exc


# --- Organize ---


@router.post("/merge", response_model=JobResult)
async def api_merge(
    files: list[UploadFile] = File(...),
    page_ranges_json: str = Form("[]"),
    passwords_json: str = Form("[]"),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads(files, job_dir)
        page_ranges = _parse_json_field(page_ranges_json, [])
        passwords = _parse_json_field(passwords_json, [])
        out_path = job_dir / f"{stem_of(files[0].filename)}_merged.pdf"
        info = merge_pdfs(saved, out_path, page_ranges=page_ranges, passwords=passwords)
        return _build_result(
            job_id,
            "merge",
            out_path,
            input_bytes,
            f"Merged {info['files_merged']} PDFs into {info['output_pages']} pages.",
            info,
            info["output_pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/split", response_model=JobResult)
async def api_split(
    file: UploadFile = File(...),
    mode: str = Form("ranges"),
    ranges: str = Form(""),
    every_n: int = Form(1),
    merge_ranges: bool = Form(False),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        outs, info = split_pdf(
            saved[0],
            job_dir,
            mode=mode,
            ranges=ranges,
            every_n=every_n,
            merge_ranges=merge_ranges,
            password=password or None,
        )
        final_file, _ = package_batch_outputs(outs, job_dir, f"{stem_of(file.filename)}_split.zip")
        return _build_result(
            job_id,
            "split",
            final_file,
            input_bytes,
            f"Created {info['parts_created']} file(s) from {info['source_pages']} pages.",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/remove-pages", response_model=JobResult)
async def api_remove_pages(
    file: UploadFile = File(...),
    pages: str = Form(...),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        out_path = job_dir / f"{stem_of(file.filename)}_removed.pdf"
        info = remove_pages(saved[0], out_path, pages_spec=pages, password=password or None)
        return _build_result(
            job_id,
            "remove-pages",
            out_path,
            input_bytes,
            f"Removed {info['removed_pages']} page(s); {info['output_pages']} pages remaining.",
            info,
            info["output_pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/extract-pages", response_model=JobResult)
async def api_extract_pages(
    file: UploadFile = File(...),
    pages: str = Form(...),
    separate: bool = Form(False),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        outs, info = extract_pages(
            saved[0], job_dir, pages_spec=pages, separate=separate, password=password or None
        )
        final_file, _ = package_batch_outputs(outs, job_dir, f"{stem_of(file.filename)}_extracted.zip")
        return _build_result(
            job_id,
            "extract-pages",
            final_file,
            input_bytes,
            f"Extracted {info['extracted_pages']} page(s).",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/organize", response_model=JobResult)
async def api_organize(
    files: list[UploadFile] = File(...),
    items_json: str = Form(...),
    passwords_json: str = Form("[]"),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads(files, job_dir)
        items = _parse_json_field(items_json, [])
        passwords = _parse_json_field(passwords_json, [])
        out_path = job_dir / f"{stem_of(files[0].filename)}_organized.pdf"
        info = organize_pdf(saved, out_path, items=items, passwords=passwords)
        return _build_result(
            job_id,
            "organize",
            out_path,
            input_bytes,
            f"Organized PDF with {info['output_pages']} pages.",
            info,
            info["output_pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/scan-to-pdf", response_model=JobResult)
async def api_scan_to_pdf(
    files: list[UploadFile] = File(...),
    filter_mode: str = Form("magic"),
    rotations_json: str = Form("[]"),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads(files, job_dir)
        rotations = _parse_json_field(rotations_json, [])
        out_path = job_dir / f"scan_{stem_of(files[0].filename)}.pdf"
        info = scan_to_pdf(saved, out_path, filter_mode=filter_mode, rotations=rotations)
        return _build_result(
            job_id,
            "scan-to-pdf",
            out_path,
            input_bytes,
            f"Enhanced and combined {info['pages_scanned']} scanned page(s) ({filter_mode}).",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Optimize ---


@router.post("/compress", response_model=JobResult)
async def api_compress(
    files: list[UploadFile] = File(...),
    level: str = Form("recommended"),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_compressed.pdf"
        info = compress_pdf(src, out_path, level=level, password=password or None)
        return [out_path], info

    return await _run_batch(
        "compress",
        files,
        "compressed_pdfs.zip",
        worker,
        lambda d: (
            f"Reduced by {d[0]['saved_percent']}% ({d[0]['original_bytes']} -> {d[0]['compressed_bytes']} bytes)."
            if len(d) == 1
            else f"Compressed {len(d)} PDFs into ZIP."
        ),
    )


@router.post("/repair", response_model=JobResult)
async def api_repair(files: list[UploadFile] = File(...)) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_repaired.pdf"
        info = repair_pdf(src, out_path)
        return [out_path], info

    return await _run_batch(
        "repair",
        files,
        "repaired_pdfs.zip",
        worker,
        lambda d: (
            f"Recovered {d[0]['pages_recovered']} page(s) via {d[0]['method']}."
            if len(d) == 1
            else f"Repaired {len(d)} PDFs."
        ),
    )


@router.post("/ocr", response_model=JobResult)
async def api_ocr(
    files: list[UploadFile] = File(...),
    mode: str = Form("auto"),
    include_txt: bool = Form(False),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        sub_dir = job_dir / f"ocr_{idx}"
        sub_dir.mkdir(exist_ok=True)
        outs, info = ocr_pdf(
            src,
            sub_dir,
            mode=mode,
            include_txt=include_txt,
            password=password or None,
        )
        renamed: list[Path] = []
        for o in outs:
            target = job_dir / f"{stem_of(orig)}_ocr{o.suffix}"
            o.replace(target)
            renamed.append(target)
        return renamed, info

    return await _run_batch(
        "ocr",
        files,
        "ocr_pdfs.zip",
        worker,
        lambda d: (
            f"OCR processed {d[0]['pages_ocred']}/{d[0]['total_pages']} page(s), {d[0]['words_recognized']} words indexed."
            if len(d) == 1
            else f"OCR completed on {len(d)} PDFs."
        ),
    )


@router.post("/pdfa", response_model=JobResult)
async def api_pdfa(
    files: list[UploadFile] = File(...),
    conformance: str = Form("2b"),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_pdfa.pdf"
        info = convert_to_pdfa(src, out_path, conformance=conformance, password=password or None)
        return [out_path], info

    return await _run_batch(
        "pdfa",
        files,
        "pdfa_files.zip",
        worker,
        lambda d: (
            f"Converted to {d[0]['standard']} ({d[0]['engine']})."
            if len(d) == 1
            else f"Converted {len(d)} PDFs to PDF/A."
        ),
    )


# --- Convert TO PDF ---


@router.post("/images-to-pdf", response_model=JobResult)
async def api_images_to_pdf(
    files: list[UploadFile] = File(...),
    page_size: str = Form("A4"),
    orientation: str = Form("auto"),
    margin: str = Form("small"),
    merge_all: bool = Form(True),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads(files, job_dir)
        outs, info = images_to_pdf(
            saved,
            job_dir,
            page_size=page_size,
            orientation=orientation,
            margin=margin,
            merge_all=merge_all,
        )
        final_file, _ = package_batch_outputs(outs, job_dir, "images_to_pdf.zip")
        return _build_result(
            job_id,
            "images-to-pdf",
            final_file,
            input_bytes,
            f"Converted {info['images_converted']} image(s) into {info['output_pdfs']} PDF(s).",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _office_handler(tool_id: str, expected_kind: str):
    async def endpoint(files: list[UploadFile] = File(...)) -> JobResult:
        def worker(src: Path, job_dir: Path, idx: int):
            orig = src.name.split("_", 2)[-1]
            out_path = job_dir / f"{stem_of(orig)}.pdf"
            info = office_to_pdf(src, out_path, expected_kind)
            return [out_path], info

        return await _run_batch(
            tool_id,
            files,
            f"{expected_kind}_pdfs.zip",
            worker,
            lambda d: (
                f"Converted to PDF ({d[0]['pages']} pages via {d[0]['engine']})."
                if len(d) == 1
                else f"Converted {len(d)} {expected_kind} files to PDF."
            ),
        )

    return endpoint


router.add_api_route("/word-to-pdf", _office_handler("word-to-pdf", "word"), methods=["POST"], response_model=JobResult)
router.add_api_route("/excel-to-pdf", _office_handler("excel-to-pdf", "excel"), methods=["POST"], response_model=JobResult)
router.add_api_route("/powerpoint-to-pdf", _office_handler("powerpoint-to-pdf", "powerpoint"), methods=["POST"], response_model=JobResult)


@router.post("/html-to-pdf", response_model=JobResult)
async def api_html_to_pdf(
    url: str = Form(""),
    html_content: str = Form(""),
    file: UploadFile | None = File(None),
    page_size: str = Form("A4"),
    landscape: bool = Form(False),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        raw_html = html_content
        input_bytes = len((url or html_content).encode("utf-8"))
        out_stem = "webpage"
        if file is not None and file.filename:
            content = await file.read()
            input_bytes = len(content)
            raw_html = content.decode("utf-8", errors="replace")
            out_stem = stem_of(file.filename)
        out_path = job_dir / f"{out_stem}.pdf"
        info = html_to_pdf(
            out_path,
            url=url or None,
            html_content=raw_html or None,
            page_size=page_size,
            landscape=landscape,
        )
        return _build_result(
            job_id,
            "html-to-pdf",
            out_path,
            input_bytes,
            f"Rendered HTML to {info['pages']} PDF page(s) using {info['engine']}.",
            info,
            info["pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Convert FROM PDF ---


@router.post("/pdf-to-images", response_model=JobResult)
async def api_pdf_to_images(
    file: UploadFile = File(...),
    mode: str = Form("pages"),
    image_format: str = Form("jpg"),
    dpi: int = Form(150),
    pages: str = Form("all"),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        outs, info = pdf_to_images(
            saved[0],
            job_dir,
            mode=mode,
            image_format=image_format,
            dpi=dpi,
            pages_spec=pages,
            password=password or None,
        )
        final_file, _ = package_batch_outputs(outs, job_dir, f"{stem_of(file.filename)}_images.zip")
        return _build_result(
            job_id,
            "pdf-to-images",
            final_file,
            input_bytes,
            f"Exported {info['images_created']} {info['format'].upper()} image(s).",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/pdf-to-word", response_model=JobResult)
async def api_pdf_to_word(
    files: list[UploadFile] = File(...),
    pages: str = Form("all"),
    ocr_if_scanned: bool = Form(False),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}.docx"
        info = pdf_to_word(
            src,
            out_path,
            pages_spec=pages,
            ocr_if_scanned=ocr_if_scanned,
            password=password or None,
        )
        return [out_path], info

    return await _run_batch(
        "pdf-to-word",
        files,
        "word_documents.zip",
        worker,
        lambda d: (
            f"Converted {d[0]['pages_converted']} page(s) to DOCX."
            if len(d) == 1
            else f"Converted {len(d)} PDFs to Word."
        ),
    )


@router.post("/pdf-to-powerpoint", response_model=JobResult)
async def api_pdf_to_powerpoint(
    files: list[UploadFile] = File(...),
    mode: str = Form("editable"),
    pages: str = Form("all"),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}.pptx"
        info = pdf_to_pptx(src, out_path, mode=mode, pages_spec=pages, password=password or None)
        return [out_path], info

    return await _run_batch(
        "pdf-to-powerpoint",
        files,
        "presentations.zip",
        worker,
        lambda d: (
            f"Created {d[0]['slides_created']} PowerPoint slide(s)."
            if len(d) == 1
            else f"Converted {len(d)} PDFs to PowerPoint."
        ),
    )


@router.post("/pdf-to-excel", response_model=JobResult)
async def api_pdf_to_excel(
    files: list[UploadFile] = File(...),
    one_sheet: bool = Form(False),
    pages: str = Form("all"),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}.xlsx"
        info = pdf_to_excel(src, out_path, one_sheet=one_sheet, pages_spec=pages, password=password or None)
        return [out_path], info

    return await _run_batch(
        "pdf-to-excel",
        files,
        "spreadsheets.zip",
        worker,
        lambda d: (
            f"Extracted {d[0]['tables_extracted']} table(s) ({d[0]['rows_written']} rows) to XLSX."
            if len(d) == 1
            else f"Converted {len(d)} PDFs to Excel."
        ),
    )


@router.post("/pdf-to-markdown", response_model=JobResult)
async def api_pdf_to_markdown(
    files: list[UploadFile] = File(...),
    pages: str = Form("all"),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}.md"
        info = pdf_to_markdown(src, out_path, pages_spec=pages, password=password or None)
        return [out_path], info

    return await _run_batch(
        "pdf-to-markdown",
        files,
        "markdown_files.zip",
        worker,
        lambda d: (
            f"Converted {d[0]['pages_converted']} page(s) ({d[0]['characters']} chars) to Markdown."
            if len(d) == 1
            else f"Converted {len(d)} PDFs to Markdown."
        ),
    )


# --- Edit ---


@router.post("/edit", response_model=JobResult)
async def api_edit(
    file: UploadFile = File(...),
    operations_json: str = Form(...),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        ops = _parse_json_field(operations_json, [])
        out_path = job_dir / f"{stem_of(file.filename)}_edited.pdf"
        info = edit_pdf(saved[0], out_path, operations=ops, password=password or None)
        return _build_result(
            job_id,
            "edit",
            out_path,
            input_bytes,
            f"Applied {info['elements_applied']} edit element(s) to PDF.",
            info,
            info["pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/watermark", response_model=JobResult)
async def api_watermark(
    files: list[UploadFile] = File(...),
    kind: str = Form("text"),
    text: str = Form("CONFIDENTIAL"),
    image_file: UploadFile | None = File(None),
    font_size: int = Form(44),
    color: str = Form("#DC2626"),
    opacity: float = Form(0.25),
    rotation: float = Form(45.0),
    position: str = Form("center"),
    layer: str = Form("over"),
    pages: str = Form("all"),
    password: str = Form(""),
) -> JobResult:
    img_bytes = await image_file.read() if (image_file and image_file.filename) else None

    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_watermarked.pdf"
        info = add_watermark(
            src,
            out_path,
            kind=kind,
            text=text,
            image_bytes=img_bytes,
            font_size=font_size,
            color=color,
            opacity=opacity,
            rotation=rotation,
            position=position,
            layer=layer,
            pages_spec=pages,
            password=password or None,
        )
        return [out_path], info

    return await _run_batch(
        "watermark",
        files,
        "watermarked_pdfs.zip",
        worker,
        lambda d: (
            f"Watermarked {d[0]['pages_watermarked']} page(s)."
            if len(d) == 1
            else f"Watermarked {len(d)} PDFs."
        ),
    )


@router.post("/rotate", response_model=JobResult)
async def api_rotate(
    files: list[UploadFile] = File(...),
    angle: int = Form(90),
    pages: str = Form("all"),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_rotated.pdf"
        info = rotate_pdf(src, out_path, angle=angle, pages_spec=pages, password=password or None)
        return [out_path], info

    return await _run_batch(
        "rotate",
        files,
        "rotated_pdfs.zip",
        worker,
        lambda d: (
            f"Rotated {d[0]['rotated_pages']} page(s) by {d[0]['angle']}°."
            if len(d) == 1
            else f"Rotated {len(d)} PDFs."
        ),
    )


@router.post("/page-numbers", response_model=JobResult)
async def api_page_numbers(
    files: list[UploadFile] = File(...),
    position: str = Form("bottom-center"),
    fmt: str = Form("n_of_total"),
    start_number: int = Form(1),
    first_page: int = Form(1),
    font_size: float = Form(11.0),
    margin: float = Form(24.0),
    color: str = Form("#374151"),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_numbered.pdf"
        info = add_page_numbers(
            src,
            out_path,
            position=position,
            fmt=fmt,
            start_number=start_number,
            first_page=first_page,
            font_size=font_size,
            margin=margin,
            color=color,
            password=password or None,
        )
        return [out_path], info

    return await _run_batch(
        "page-numbers",
        files,
        "numbered_pdfs.zip",
        worker,
        lambda d: (
            f"Added page numbers to {d[0]['pages_numbered']} page(s)."
            if len(d) == 1
            else f"Numbered {len(d)} PDFs."
        ),
    )


@router.post("/crop", response_model=JobResult)
async def api_crop(
    file: UploadFile = File(...),
    box_json: str = Form(""),
    margins_json: str = Form(""),
    pages: str = Form("all"),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        box_norm = _parse_json_field(box_json, None)
        margins_pt = _parse_json_field(margins_json, None)
        out_path = job_dir / f"{stem_of(file.filename)}_cropped.pdf"
        info = crop_pdf(
            saved[0],
            out_path,
            box_norm=box_norm,
            margins_pt=margins_pt,
            pages_spec=pages,
            password=password or None,
        )
        return _build_result(
            job_id,
            "crop",
            out_path,
            input_bytes,
            f"Cropped {info['cropped_pages']} page(s).",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/forms", response_model=JobResult)
async def api_forms(
    file: UploadFile = File(...),
    field_values_json: str = Form("{}"),
    new_fields_json: str = Form("[]"),
    flatten: bool = Form(False),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        field_values = _parse_json_field(field_values_json, {})
        new_fields = _parse_json_field(new_fields_json, [])
        out_path = job_dir / f"{stem_of(file.filename)}_form.pdf"
        info = apply_pdf_forms(
            saved[0],
            out_path,
            field_values=field_values,
            new_fields=new_fields,
            flatten=flatten,
            password=password or None,
        )
        return _build_result(
            job_id,
            "forms",
            out_path,
            input_bytes,
            f"Updated {info['fields_updated']} and created {info['fields_created']} form field(s).",
            info,
            info["pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Security ---


@router.post("/sign", response_model=JobResult)
async def api_sign(
    file: UploadFile = File(...),
    placements_json: str = Form(...),
    signer_name: str = Form("Document Owner"),
    digital_cert: bool = Form(False),
    reason: str = Form("Approved"),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        placements = _parse_json_field(placements_json, [])
        out_path = job_dir / f"{stem_of(file.filename)}_signed.pdf"
        info = await run_in_threadpool(
            sign_pdf,
            saved[0],
            out_path,
            placements=placements,
            signer_name=signer_name,
            digital_cert=digital_cert,
            reason=reason,
            password=password or None,
        )
        return _build_result(
            job_id,
            "sign",
            out_path,
            input_bytes,
            f"Applied {info['signatures_placed']} signature(s)"
            + (" with PKCS#7 certificate." if info["cryptographic_signature"] else "."),
            info,
            info["pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/protect", response_model=JobResult)
async def api_protect(
    files: list[UploadFile] = File(...),
    user_password: str = Form(...),
    owner_password: str = Form(""),
    allow_print: bool = Form(True),
    allow_copy: bool = Form(False),
    allow_modify: bool = Form(False),
    source_password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_protected.pdf"
        info = protect_pdf(
            src,
            out_path,
            user_password=user_password,
            owner_password=owner_password or None,
            allow_print=allow_print,
            allow_copy=allow_copy,
            allow_modify=allow_modify,
            source_password=source_password or None,
        )
        return [out_path], info

    return await _run_batch(
        "protect",
        files,
        "protected_pdfs.zip",
        worker,
        lambda d: (
            f"Protected {d[0]['pages']} page(s) with AES-256 encryption."
            if len(d) == 1
            else f"Protected {len(d)} PDFs with AES-256."
        ),
    )


@router.post("/unlock", response_model=JobResult)
async def api_unlock(
    files: list[UploadFile] = File(...),
    password: str = Form(""),
) -> JobResult:
    def worker(src: Path, job_dir: Path, idx: int):
        orig = src.name.split("_", 2)[-1]
        out_path = job_dir / f"{stem_of(orig)}_unlocked.pdf"
        info = unlock_pdf(src, out_path, password=password or None)
        return [out_path], info

    return await _run_batch(
        "unlock",
        files,
        "unlocked_pdfs.zip",
        worker,
        lambda d: (
            f"Unlocked {d[0]['pages']} page(s)."
            if len(d) == 1
            else f"Unlocked {len(d)} PDFs."
        ),
    )


@router.post("/redact", response_model=JobResult)
async def api_redact(
    file: UploadFile = File(...),
    boxes_json: str = Form("[]"),
    keywords_json: str = Form("[]"),
    patterns_json: str = Form("[]"),
    regex_pattern: str = Form(""),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        boxes = _parse_json_field(boxes_json, [])
        keywords = _parse_json_field(keywords_json, [])
        patterns = _parse_json_field(patterns_json, [])
        out_path = job_dir / f"{stem_of(file.filename)}_redacted.pdf"
        info = redact_pdf(
            saved[0],
            out_path,
            boxes=boxes,
            keywords=keywords,
            pattern_keys=patterns,
            regex_pattern=regex_pattern or None,
            password=password or None,
        )
        return _build_result(
            job_id,
            "redact",
            out_path,
            input_bytes,
            f"Permanently applied {info['redactions_applied']} redaction(s).",
            info,
            info["pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/compare", response_model=JobResult)
async def api_compare(
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    password_a: str = Form(""),
    password_b: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file_a, file_b], job_dir)
        report_pdf, info = compare_pdfs(
            saved[0],
            saved[1],
            job_dir,
            password_a=password_a or None,
            password_b=password_b or None,
        )
        return _build_result(
            job_id,
            "compare",
            report_pdf,
            input_bytes,
            f"Compared {info['pages_compared']} page(s); {info['pages_with_changes']} page(s) have differences.",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Intelligence & Workflows ---


@router.post("/summarize", response_model=JobResult)
async def api_summarize(
    file: UploadFile = File(...),
    length: str = Form("medium"),
    question: str = Form(""),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        out_path = job_dir / f"{stem_of(file.filename)}_summary.md"
        info = summarize_pdf(
            saved[0],
            out_path,
            length=length,
            question=question or None,
            password=password or None,
        )
        return _build_result(
            job_id,
            "summarize",
            out_path,
            input_bytes,
            f"Generated via {info['mode']} ({info['pages']} pages, {info['word_count']} words).",
            info,
            info["pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/translate", response_model=JobResult)
async def api_translate(
    file: UploadFile = File(...),
    target_language: str = Form("English"),
    password: str = Form(""),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads([file], job_dir)
        outs, info = translate_pdf(
            saved[0],
            job_dir,
            target_language=target_language,
            password=password or None,
        )
        # Return PDF directly as primary download, and expose Markdown URL in details
        pdf_out, md_out = outs[0], outs[1]
        info["markdown_url"] = f"/api/jobs/{job_id}/file/{md_out.name}"
        return _build_result(
            job_id,
            "translate",
            pdf_out,
            input_bytes,
            f"Translated {info['blocks_translated']} text block(s) to {target_language} ({info['provider']}).",
            info,
            info["pages"],
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/workflow", response_model=JobResult)
async def api_workflow(
    files: list[UploadFile] = File(...),
    steps_json: str = Form(...),
) -> JobResult:
    job_id, job_dir = create_job_dir()
    try:
        saved, input_bytes = await _save_uploads(files, job_dir)
        steps = _parse_json_field(steps_json, [])
        out_path, info = run_workflow(saved, job_dir, steps)
        return _build_result(
            job_id,
            "workflow",
            out_path,
            input_bytes,
            f"Completed {info['steps_executed']}-step workflow.",
            info,
        )
    except PdfProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

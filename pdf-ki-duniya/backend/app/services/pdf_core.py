"""Core PDF manipulation services: merge, split, remove, extract, organize, rotate, crop, repair."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz
import pikepdf

from .common import (
    PdfProcessingError,
    open_fitz_doc,
    parse_page_spec,
    parse_split_ranges,
    stem_of,
)


def merge_pdfs(
    files: list[Path],
    out_path: Path,
    page_ranges: list[str] | None = None,
    passwords: list[str | None] | None = None,
) -> dict[str, Any]:
    """Merge multiple PDFs in order, optionally selecting page subsets per input."""
    if len(files) < 2:
        raise PdfProcessingError("Upload at least 2 PDF files to merge.")

    merged = fitz.open()
    total_source_pages = 0
    try:
        for idx, file_path in enumerate(files):
            pwd = passwords[idx] if passwords and idx < len(passwords) else None
            spec = page_ranges[idx] if page_ranges and idx < len(page_ranges) else "all"
            src = open_fitz_doc(file_path, pwd)
            try:
                total_source_pages += len(src)
                pages = parse_page_spec(spec, len(src), deduplicate=False, preserve_order=True)
                for pno in pages:
                    merged.insert_pdf(src, from_page=pno, to_page=pno)
            finally:
                src.close()

        merged.save(str(out_path), garbage=3, deflate=True)
        out_pages = len(merged)
    finally:
        merged.close()

    return {
        "files_merged": len(files),
        "source_pages": total_source_pages,
        "output_pages": out_pages,
    }


def split_pdf(
    src_path: Path,
    out_dir: Path,
    *,
    mode: str = "ranges",
    ranges: str = "",
    every_n: int = 1,
    merge_ranges: bool = False,
    password: str | None = None,
) -> tuple[list[Path], dict[str, Any]]:
    """Split a PDF by custom ranges, fixed intervals, or single pages."""
    src = open_fitz_doc(src_path, password)
    base = stem_of(src_path.name)
    outputs: list[Path] = []
    try:
        total = len(src)
        if total == 0:
            raise PdfProcessingError("The PDF has 0 pages.")

        if mode == "all":
            groups = [[i] for i in range(total)]
        elif mode == "fixed":
            if every_n < 1:
                raise PdfProcessingError("Pages per split must be at least 1.")
            groups = [list(range(i, min(i + every_n, total))) for i in range(0, total, every_n)]
        elif mode == "ranges":
            groups = parse_split_ranges(ranges or f"1-{total}", total)
        else:
            raise PdfProcessingError(f"Unsupported split mode '{mode}'.")

        if merge_ranges and mode == "ranges":
            merged = fitz.open()
            try:
                for grp in groups:
                    for idx in grp:
                        merged.insert_pdf(src, from_page=idx, to_page=idx)
                dest = out_dir / f"{base}_split_merged.pdf"
                merged.save(str(dest), garbage=3, deflate=True)
                outputs.append(dest)
            finally:
                merged.close()
        else:
            for part_idx, grp in enumerate(groups, start=1):
                part_doc = fitz.open()
                try:
                    for idx in grp:
                        part_doc.insert_pdf(src, from_page=idx, to_page=idx)
                    label = f"{grp[0] + 1}-{grp[-1] + 1}" if len(grp) > 1 else f"p{grp[0] + 1}"
                    dest = out_dir / f"{base}_part{part_idx}_{label}.pdf"
                    part_doc.save(str(dest), garbage=3, deflate=True)
                    outputs.append(dest)
                finally:
                    part_doc.close()

        return outputs, {"source_pages": total, "parts_created": len(outputs), "mode": mode}
    finally:
        src.close()


def remove_pages(
    src_path: Path,
    out_path: Path,
    pages_spec: str,
    password: str | None = None,
) -> dict[str, Any]:
    """Delete specified pages from a PDF and save the remaining pages."""
    src = open_fitz_doc(src_path, password)
    try:
        total = len(src)
        to_remove = set(parse_page_spec(pages_spec, total))
        remaining = [i for i in range(total) if i not in to_remove]
        if not remaining:
            raise PdfProcessingError("Cannot remove every page from the PDF.")

        out_doc = fitz.open()
        try:
            for idx in remaining:
                out_doc.insert_pdf(src, from_page=idx, to_page=idx)
            out_doc.save(str(out_path), garbage=3, deflate=True)
        finally:
            out_doc.close()

        return {
            "source_pages": total,
            "removed_pages": len(to_remove),
            "output_pages": len(remaining),
        }
    finally:
        src.close()


def extract_pages(
    src_path: Path,
    out_dir: Path,
    pages_spec: str,
    *,
    separate: bool = False,
    password: str | None = None,
) -> tuple[list[Path], dict[str, Any]]:
    """Extract selected pages into one PDF or separate per-page PDFs."""
    src = open_fitz_doc(src_path, password)
    base = stem_of(src_path.name)
    outputs: list[Path] = []
    try:
        total = len(src)
        selected = parse_page_spec(pages_spec, total, deduplicate=True, preserve_order=True)
        if separate:
            for idx in selected:
                single = fitz.open()
                try:
                    single.insert_pdf(src, from_page=idx, to_page=idx)
                    dest = out_dir / f"{base}_page_{idx + 1}.pdf"
                    single.save(str(dest), garbage=3, deflate=True)
                    outputs.append(dest)
                finally:
                    single.close()
        else:
            out_doc = fitz.open()
            try:
                for idx in selected:
                    out_doc.insert_pdf(src, from_page=idx, to_page=idx)
                dest = out_dir / f"{base}_extracted.pdf"
                out_doc.save(str(dest), garbage=3, deflate=True)
                outputs.append(dest)
            finally:
                out_doc.close()

        return outputs, {
            "source_pages": total,
            "extracted_pages": len(selected),
            "separate": separate,
        }
    finally:
        src.close()


def organize_pdf(
    sources: list[Path],
    out_path: Path,
    items: list[dict[str, Any]],
    passwords: list[str | None] | None = None,
) -> dict[str, Any]:
    """Build an organized PDF from ordered page instructions across 1+ source PDFs."""
    if not items:
        raise PdfProcessingError("Organized page list cannot be empty.")

    docs: list[fitz.Document] = []
    try:
        for idx, path in enumerate(sources):
            pwd = passwords[idx] if passwords and idx < len(passwords) else None
            docs.append(open_fitz_doc(path, pwd))

        out_doc = fitz.open()
        try:
            for item in items:
                file_idx = int(item.get("file_index", 0))
                page_idx = int(item.get("page_index", 0))
                rot_delta = int(item.get("rotation", 0)) % 360

                if file_idx < 0 or file_idx >= len(docs):
                    raise PdfProcessingError(f"Invalid file index {file_idx}.")
                src_doc = docs[file_idx]
                if page_idx < 0 or page_idx >= len(src_doc):
                    raise PdfProcessingError(
                        f"Page index {page_idx + 1} out of range for file {file_idx + 1}."
                    )

                out_doc.insert_pdf(src_doc, from_page=page_idx, to_page=page_idx)
                if rot_delta:
                    page = out_doc[-1]
                    page.set_rotation((page.rotation + rot_delta) % 360)

            out_doc.save(str(out_path), garbage=3, deflate=True)
            out_pages = len(out_doc)
        finally:
            out_doc.close()

        return {
            "source_files": len(sources),
            "output_pages": out_pages,
        }
    finally:
        for d in docs:
            d.close()


def rotate_pdf(
    src_path: Path,
    out_path: Path,
    *,
    angle: int = 90,
    pages_spec: str = "all",
    password: str | None = None,
) -> dict[str, Any]:
    """Rotate all or selected pages by a multiple of 90 degrees."""
    norm_angle = angle % 360
    if norm_angle not in (0, 90, 180, 270):
        raise PdfProcessingError("Rotation angle must be a multiple of 90 degrees (90, 180, 270).")

    doc = open_fitz_doc(src_path, password)
    try:
        total = len(doc)
        targets = parse_page_spec(pages_spec, total)
        for idx in targets:
            page = doc[idx]
            page.set_rotation((page.rotation + norm_angle) % 360)
        doc.save(str(out_path), garbage=3, deflate=True)
        return {
            "source_pages": total,
            "rotated_pages": len(targets),
            "angle": norm_angle,
        }
    finally:
        doc.close()


def crop_pdf(
    src_path: Path,
    out_path: Path,
    *,
    box_norm: dict[str, float] | None = None,
    margins_pt: dict[str, float] | None = None,
    pages_spec: str = "all",
    password: str | None = None,
) -> dict[str, Any]:
    """Crop visible page area using normalized visual box (0..1) or margins in points."""
    doc = open_fitz_doc(src_path, password)
    try:
        total = len(doc)
        targets = parse_page_spec(pages_spec, total)
        for idx in targets:
            page = doc[idx]
            rect = page.rect  # visible rect taking page rotation into account

            if box_norm:
                x = float(box_norm.get("x", 0.0))
                y = float(box_norm.get("y", 0.0))
                w = float(box_norm.get("width", 1.0))
                h = float(box_norm.get("height", 1.0))
                if w <= 0.01 or h <= 0.01:
                    raise PdfProcessingError("Crop selection area is too small.")
                x0 = rect.x0 + max(0.0, min(1.0, x)) * rect.width
                y0 = rect.y0 + max(0.0, min(1.0, y)) * rect.height
                x1 = rect.x0 + max(0.0, min(1.0, x + w)) * rect.width
                y1 = rect.y0 + max(0.0, min(1.0, y + h)) * rect.height
                new_rect = fitz.Rect(x0, y0, x1, y1)
            else:
                m = margins_pt or {}
                top = max(0.0, float(m.get("top", 0.0)))
                right = max(0.0, float(m.get("right", 0.0)))
                bottom = max(0.0, float(m.get("bottom", 0.0)))
                left = max(0.0, float(m.get("left", 0.0)))
                new_rect = fitz.Rect(
                    rect.x0 + left,
                    rect.y0 + top,
                    rect.x1 - right,
                    rect.y1 - bottom,
                )

            if new_rect.width < 10 or new_rect.height < 10:
                raise PdfProcessingError(
                    f"Crop margins exceed page dimensions on page {idx + 1}."
                )

            # Convert visible rect back to unrotated PDF CropBox coordinate space.
            if page.rotation != 0:
                derot = new_rect * page.derotation_matrix
                page.set_cropbox(derot)
            else:
                page.set_cropbox(new_rect)

        doc.save(str(out_path), garbage=3, deflate=True)
        return {"source_pages": total, "cropped_pages": len(targets)}
    finally:
        doc.close()


def repair_pdf(src_path: Path, out_path: Path) -> dict[str, Any]:
    """Attempt structural repair and object recovery on a damaged or malformed PDF."""
    method = "pymupdf-rebuild"
    warnings: list[str] = []

    try:
        with pikepdf.open(str(src_path), suppress_warnings=True) as pdf:
            warnings = [str(w) for w in pdf.get_warnings()[:10]]
            page_count = len(pdf.pages)
            pdf.save(str(out_path), linearize=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
            method = "pikepdf-qpdf-repair"
            return {
                "method": method,
                "pages_recovered": page_count,
                "warnings_found": len(warnings),
                "warnings": warnings,
            }
    except Exception as pike_exc:
        warnings.append(f"pikepdf pass: {pike_exc}")

    try:
        doc = fitz.open(str(src_path))
        try:
            page_count = len(doc)
            if page_count == 0:
                raise PdfProcessingError("No recoverable pages found in PDF.")
            rebuilt = fitz.open()
            try:
                rebuilt.insert_pdf(doc)
                rebuilt.save(str(out_path), garbage=4, deflate=True, clean=True)
            finally:
                rebuilt.close()
        finally:
            doc.close()
        return {
            "method": method,
            "pages_recovered": page_count,
            "warnings_found": len(warnings),
            "warnings": warnings,
        }
    except Exception as fitz_exc:
        raise PdfProcessingError(
            f"Could not repair '{src_path.name}': file header or page tree is unrecoverable ({fitz_exc})."
        ) from fitz_exc

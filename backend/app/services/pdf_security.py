"""PDF security & comparison services: protect, unlock, permanent redact, sign, compare."""
from __future__ import annotations

import base64
import datetime
import difflib
import io
import re
from pathlib import Path
from typing import Any

import fitz
import numpy as np
import pikepdf
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from PIL import Image, ImageDraw, ImageFont

from .common import PdfProcessingError, open_fitz_doc, stem_of

# Built-in PII regex presets for Smart Auto-Redaction (iLovePDF Premium feature)
REDACT_PATTERNS: dict[str, str] = {
    "email": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    "phone": r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4}",
    "card": r"\b(?:\d[ -]*?){13,16}\b",
    "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
    "pan": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    "aadhaar": r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
}


def protect_pdf(
    src_path: Path,
    out_path: Path,
    *,
    user_password: str,
    owner_password: str | None = None,
    allow_print: bool = True,
    allow_copy: bool = False,
    allow_modify: bool = False,
    source_password: str | None = None,
) -> dict[str, Any]:
    """Encrypt a PDF with AES-256 and permission flags."""
    if not user_password:
        raise PdfProcessingError("Enter a password to protect the PDF.")

    owner = owner_password or user_password
    perms = pikepdf.Permissions(
        print_lowres=allow_print,
        print_highres=allow_print,
        extract=allow_copy,
        modify_annotation=allow_modify,
        modify_assembly=allow_modify,
        modify_form=allow_modify,
        modify_other=allow_modify,
        accessibility=True,
    )
    try:
        with pikepdf.open(str(src_path), password=source_password or "") as pdf:
            pages = len(pdf.pages)
            pdf.save(
                str(out_path),
                encryption=pikepdf.Encryption(
                    user=user_password,
                    owner=owner,
                    R=6,  # AES-256
                    allow=perms,
                ),
            )
    except pikepdf.PasswordError as exc:
        raise PdfProcessingError("Source PDF is already encrypted; provide its current password.") from exc
    except Exception as exc:
        raise PdfProcessingError(f"Could not encrypt '{src_path.name}': {exc}") from exc

    return {
        "pages": pages,
        "encryption": "AES-256",
        "allow_print": allow_print,
        "allow_copy": allow_copy,
        "allow_modify": allow_modify,
    }


def unlock_pdf(
    src_path: Path,
    out_path: Path,
    *,
    password: str | None = None,
) -> dict[str, Any]:
    """Remove password protection or permission restrictions from a PDF."""
    try:
        with pikepdf.open(str(src_path), password=password or "") as pdf:
            was_encrypted = pdf.is_encrypted
            pages = len(pdf.pages)
            pdf.save(str(out_path))
    except pikepdf.PasswordError as exc:
        raise PdfProcessingError(
            "Incorrect or missing password. Enter the PDF's open password to unlock it."
        ) from exc
    except Exception as exc:
        raise PdfProcessingError(f"Could not unlock '{src_path.name}': {exc}") from exc

    return {"pages": pages, "was_encrypted": was_encrypted}


def redact_pdf(
    src_path: Path,
    out_path: Path,
    *,
    boxes: list[dict[str, Any]] | None = None,
    keywords: list[str] | None = None,
    pattern_keys: list[str] | None = None,
    regex_pattern: str | None = None,
    fill_color: tuple[float, float, float] = (0.0, 0.0, 0.0),
    password: str | None = None,
) -> dict[str, Any]:
    """Permanently scrub selected boxes and/or text/PII pattern matches from a PDF."""
    doc = open_fitz_doc(src_path, password)
    box_list = boxes or []
    terms = [k.strip() for k in (keywords or []) if k and k.strip()]
    compiled_patterns: list[re.Pattern[str]] = []
    for key in pattern_keys or []:
        if key in REDACT_PATTERNS:
            compiled_patterns.append(re.compile(REDACT_PATTERNS[key]))
    if regex_pattern and regex_pattern.strip():
        try:
            compiled_patterns.append(re.compile(regex_pattern.strip()))
        except re.error as exc:
            raise PdfProcessingError(f"Invalid regex pattern: {exc}") from exc

    if not box_list and not terms and not compiled_patterns:
        doc.close()
        raise PdfProcessingError("Select redaction areas, keywords, or PII patterns to redact.")

    redactions_count = 0
    try:
        total = len(doc)
        # 1. Explicit visual boxes (normalized 0..1)
        for item in box_list:
            pno = int(item.get("page", 1)) - 1
            if pno < 0 or pno >= total:
                continue
            page = doc[pno]
            pw, ph = page.rect.width, page.rect.height
            x0 = page.rect.x0 + float(item.get("x", 0)) * pw
            y0 = page.rect.y0 + float(item.get("y", 0)) * ph
            x1 = x0 + max(4.0, float(item.get("width", 0.1)) * pw)
            y1 = y0 + max(4.0, float(item.get("height", 0.03)) * ph)
            page.add_redact_annot(fitz.Rect(x0, y0, x1, y1), fill=fill_color)
            redactions_count += 1

        # 2. Keyword + regex smart redactions per page
        for page in doc:
            for term in terms:
                rects = page.search_for(term)
                for r in rects:
                    page.add_redact_annot(r, fill=fill_color)
                    redactions_count += 1

            if compiled_patterns:
                page_txt = page.get_text("text")
                matched_strings: set[str] = set()
                for pat in compiled_patterns:
                    for m in pat.finditer(page_txt):
                        val = m.group(0).strip()
                        if len(val) >= 3:
                            matched_strings.add(val)
                for val in matched_strings:
                    for r in page.search_for(val):
                        page.add_redact_annot(r, fill=fill_color)
                        redactions_count += 1

            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS)

        doc.save(str(out_path), garbage=4, deflate=True)
        return {"pages": total, "redactions_applied": redactions_count}
    finally:
        doc.close()


def _text_signature_png(name: str, color_hex: str = "#111827") -> bytes:
    """Render a clean handwritten/calligraphic-style signature PNG."""
    font_candidates = [
        r"C:\Windows\Fonts\segoesc.ttf",
        r"C:\Windows\Fonts\georgiai.ttf",
        r"C:\Windows\Fonts\timesi.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
    ]
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont = ImageFont.load_default()
    for fp in font_candidates:
        if Path(fp).is_file():
            try:
                font = ImageFont.truetype(fp, size=64)
                break
            except Exception:
                pass
    dummy = Image.new("RGBA", (10, 10))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), name, font=font)
    w = max(140, bbox[2] - bbox[0] + 40)
    h = max(60, bbox[3] - bbox[1] + 32)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    raw = color_hex.lstrip("#")
    rgb = tuple(int(raw[i : i + 2], 16) for i in (0, 2, 4)) if len(raw) == 6 else (17, 24, 39)
    draw.text((20 - bbox[0], 16 - bbox[1]), name, font=font, fill=(*rgb, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _apply_cryptographic_signature(pdf_path: Path, signed_path: Path, signer_name: str, reason: str) -> bool:
    """Apply an incremental X.509 PKCS#7 digital signature via pyHanko."""
    from pyhanko.sign import signers
    from pyhanko.sign.fields import SigFieldSpec, append_signature_field
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.datetime.now(datetime.timezone.utc)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, signer_name or "PDF Ki Duniya Self-Signed"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PDF Ki Duniya Personal"),
        ]
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )

    p12_bytes = serialization.pkcs12.serialize_key_and_certificates(
        name=b"pkd-signer",
        key=key,
        cert=cert,
        cas=None,
        encryption_algorithm=serialization.NoEncryption(),
    )
    p12_file = pdf_path.parent / "_signer.p12"
    p12_file.write_bytes(p12_bytes)
    try:
        cms_signer = signers.SimpleSigner.load_pkcs12(pfx_file=str(p12_file), passphrase=None)
        def _do_sign() -> None:
            with open(pdf_path, "rb") as inf:
                w = IncrementalPdfFileWriter(inf)
                append_signature_field(w, SigFieldSpec(sig_field_name="Signature1", on_page=0))
                with open(signed_path, "wb") as outf:
                    signers.sign_pdf(
                        w,
                        signers.PdfSignatureMetadata(
                            field_name="Signature1",
                            reason=reason or "Digitally signed via PDF Ki Duniya",
                            location="Self-Hosted",
                        ),
                        signer=cms_signer,
                        output=outf,
                    )

        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(_do_sign).result()
        return True
    finally:
        p12_file.unlink(missing_ok=True)


def sign_pdf(
    src_path: Path,
    out_path: Path,
    *,
    placements: list[dict[str, Any]],
    signer_name: str = "Document Owner",
    digital_cert: bool = False,
    reason: str = "Approved",
    password: str | None = None,
) -> dict[str, Any]:
    """Place drawn/typed/uploaded signature stamps onto a PDF and optionally add a digital signature."""
    if not placements:
        raise PdfProcessingError("Place at least one signature onto a PDF page.")

    doc = open_fitz_doc(src_path, password)
    placed = 0
    visual_path = out_path.parent / f"_visual_signed_{stem_of(src_path.name)}.pdf"
    try:
        total = len(doc)
        for item in placements:
            pno = int(item.get("page", 1)) - 1
            if pno < 0 or pno >= total:
                continue
            page = doc[pno]
            pw, ph = page.rect.width, page.rect.height
            x = page.rect.x0 + float(item.get("x", 0.6)) * pw
            y = page.rect.y0 + float(item.get("y", 0.78)) * ph
            w = max(40.0, float(item.get("width", 0.25)) * pw)
            h = max(20.0, float(item.get("height", 0.09)) * ph)

            data_url = str(item.get("dataUrl") or "")
            typed = str(item.get("typedText") or "").strip()
            color = str(item.get("color") or "#111827")
            if data_url:
                _, b64 = data_url.split(",", 1) if "," in data_url else ("", data_url)
                img_bytes = base64.b64decode(b64)
            elif typed:
                img_bytes = _text_signature_png(typed, color)
            else:
                continue

            page.insert_image(fitz.Rect(x, y, x + w, y + h), stream=img_bytes, keep_proportion=True)
            if item.get("includeDate"):
                date_str = datetime.date.today().isoformat()
                page.insert_text(
                    fitz.Point(x, y + h + 11),
                    f"Signed by {signer_name} on {date_str}",
                    fontsize=8.5,
                    fontname="helv",
                    color=(0.3, 0.32, 0.38),
                )
            placed += 1

        if placed == 0:
            raise PdfProcessingError("No valid signature graphic or typed text was provided.")
        doc.save(str(visual_path), garbage=3, deflate=True)
    finally:
        doc.close()

    cert_applied = False
    if digital_cert:
        cert_applied = _apply_cryptographic_signature(visual_path, out_path, signer_name, reason)
        visual_path.unlink(missing_ok=True)
    else:
        visual_path.replace(out_path)

    return {
        "pages": total,
        "signatures_placed": placed,
        "cryptographic_signature": cert_applied,
    }


def compare_pdfs(
    file_a: Path,
    file_b: Path,
    out_dir: Path,
    *,
    password_a: str | None = None,
    password_b: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Compare two PDFs visually (pixel diff highlights) and textually page-by-page."""
    doc_a = open_fitz_doc(file_a, password_a)
    doc_b = open_fitz_doc(file_b, password_b)
    diff_report_pdf = out_dir / "comparison_diff_report.pdf"
    report_doc = fitz.open()
    temp_files: list[Path] = []

    try:
        max_pages = max(len(doc_a), len(doc_b))
        page_results: list[dict[str, Any]] = []
        dpi = 120
        mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)

        for pno in range(max_pages):
            has_a = pno < len(doc_a)
            has_b = pno < len(doc_b)
            txt_a = doc_a[pno].get_text("text") if has_a else ""
            txt_b = doc_b[pno].get_text("text") if has_b else ""

            text_diff = list(
                difflib.unified_diff(
                    txt_a.splitlines(),
                    txt_b.splitlines(),
                    fromfile=f"Old (p{pno + 1})",
                    tofile=f"New (p{pno + 1})",
                    lineterm="",
                )
            )

            img_a_name = f"cmp_a_{pno + 1}.png"
            img_b_name = f"cmp_b_{pno + 1}.png"
            img_diff_name = f"cmp_diff_{pno + 1}.png"

            if has_a:
                pix_a = doc_a[pno].get_pixmap(matrix=mat, alpha=False)
                pil_a = Image.frombytes("RGB", [pix_a.width, pix_a.height], pix_a.samples)
            else:
                pil_a = Image.new("RGB", (600, 800), (245, 245, 245))

            if has_b:
                pix_b = doc_b[pno].get_pixmap(matrix=mat, alpha=False)
                pil_b = Image.frombytes("RGB", [pix_b.width, pix_b.height], pix_b.samples)
            else:
                pil_b = Image.new("RGB", pil_a.size, (245, 245, 245))

            if pil_b.size != pil_a.size:
                pil_b = pil_b.resize(pil_a.size, Image.Resampling.BILINEAR)

            arr_a = np.asarray(pil_a, dtype=np.int16)
            arr_b = np.asarray(pil_b, dtype=np.int16)
            delta = np.abs(arr_a - arr_b).max(axis=2)
            changed_mask = delta > 20
            changed_pct = round(float(changed_mask.mean() * 100.0), 2)

            # Highlight changed pixels in vivid red over dimmed page B
            overlay = (arr_b * 0.55 + 255 * 0.45).astype(np.uint8)
            overlay[changed_mask] = [229, 50, 45]
            pil_diff = Image.fromarray(overlay)

            pil_a.save(out_dir / img_a_name)
            pil_b.save(out_dir / img_b_name)
            diff_path = out_dir / img_diff_name
            pil_diff.save(diff_path)
            temp_files.append(diff_path)

            # Add side-by-side comparison page to downloadable PDF report
            rep_page = report_doc.new_page(width=842, height=595)
            rep_page.insert_text(
                fitz.Point(24, 24),
                f"Page {pno + 1} Comparison — Visual Difference: {changed_pct}%",
                fontsize=12,
                fontname="helv",
            )
            rep_page.insert_image(fitz.Rect(24, 40, 278, 430), filename=str(out_dir / img_a_name))
            rep_page.insert_image(fitz.Rect(294, 40, 548, 430), filename=str(out_dir / img_b_name))
            rep_page.insert_image(fitz.Rect(564, 40, 818, 430), filename=str(diff_path))
            rep_page.insert_text(fitz.Point(24, 445), "Original", fontsize=9)
            rep_page.insert_text(fitz.Point(294, 445), "Modified", fontsize=9)
            rep_page.insert_text(fitz.Point(564, 445), "Visual Diff (Red = Changed)", fontsize=9)
            diff_preview = "\n".join(text_diff[:10]) if text_diff else "No text differences detected."
            rep_page.insert_textbox(fitz.Rect(24, 458, 818, 578), diff_preview, fontsize=8, fontname="cour")

            page_results.append(
                {
                    "page": pno + 1,
                    "visual_diff_percent": changed_pct,
                    "has_changes": changed_pct > 0.05 or len(text_diff) > 0,
                    "text_diff": text_diff[:120],
                    "image_a": img_a_name,
                    "image_b": img_b_name,
                    "image_diff": img_diff_name,
                }
            )

        report_doc.save(str(diff_report_pdf), garbage=3, deflate=True)
        pages_changed = sum(1 for p in page_results if p["has_changes"])
        return diff_report_pdf, {
            "pages_a": len(doc_a),
            "pages_b": len(doc_b),
            "pages_compared": max_pages,
            "pages_with_changes": pages_changed,
            "page_results": page_results,
        }
    finally:
        report_doc.close()
        doc_a.close()
        doc_b.close()

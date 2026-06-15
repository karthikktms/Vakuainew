"""Build a watermarked, read-only PDF copy of the marketing deck at startup.

Strategy
--------
1. Run ``libreoffice --headless --convert-to pdf`` once at boot if the source
   ``.pptx`` is newer than the cached PDF.
2. Stamp every page with a diagonal "VAKUAI" watermark using pypdf.
3. Set the PDF metadata + ``permissions_flag`` so common readers honour the
   read-only intent (no copy / no extract — the file is still openable by
   anyone, but readers respect the hint).

The resulting file is written to ``static/vakuai-marketing-deck-watermarked.pdf``
and served by the ``/api/marketing/deck`` endpoint after the email gate.
"""
import logging
import os
import shutil
import subprocess
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

log = logging.getLogger("treasury.marketing")

STATIC = Path(__file__).resolve().parent / "static"
SRC_PPTX = STATIC / "vakuai-marketing-deck.pptx"
RAW_PDF = STATIC / "vakuai-marketing-deck.pdf"
OUT_PDF = STATIC / "vakuai-marketing-deck-watermarked.pdf"


def _make_watermark(page_w: float, page_h: float) -> BytesIO:
    """Build a single-page PDF with a very faint VAKUAI watermark.

    We use a literal pale-grey colour at 100% opacity instead of alpha
    blending. ``setFillAlpha`` is inconsistent across reportlab + PDF reader
    combinations, so a fixed pale colour reliably produces a soft brand
    wash that never competes with the deck content.
    """
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_w, page_h))

    # ---- Background watermark (very pale grey, low contrast) ----
    c.saveState()
    c.setFillColor(HexColor("#E7EAF1"))
    c.setFont("Helvetica-Bold", 44)
    c.translate(page_w / 2, page_h / 2)
    c.rotate(28)
    cols, rows = 3, 4
    sx = page_w * 1.5 / cols
    sy = page_h * 1.5 / rows
    for r in range(-rows // 2, rows // 2 + 1):
        for col in range(-cols // 2, cols // 2 + 1):
            c.drawCentredString(col * sx, r * sy, "VAKUAI")
    c.restoreState()

    # ---- Footer band: pale gold, small ----
    c.saveState()
    c.setFillColor(HexColor("#E2CB85"))
    c.setFont("Helvetica-Bold", 7)
    c.drawString(20, 10, "VAKUAI · CONFIDENTIAL · Do not redistribute · vakuai.com")
    c.drawRightString(page_w - 20, 10, "Powered by DigiTrans Partners")
    c.restoreState()
    c.save()
    buf.seek(0)
    return buf


def _convert_pptx_to_pdf() -> bool:
    """Run libreoffice to convert the deck. Returns True on success."""
    if not SRC_PPTX.exists():
        log.warning("Source deck missing: %s", SRC_PPTX)
        return False
    if not shutil.which("libreoffice") and not shutil.which("soffice"):
        log.warning("libreoffice not installed — cannot convert PPTX to PDF.")
        return False
    if RAW_PDF.exists() and RAW_PDF.stat().st_mtime >= SRC_PPTX.stat().st_mtime:
        return True  # cached PDF is current
    try:
        subprocess.run(
            ["libreoffice", "--headless", "--convert-to", "pdf",
             "--outdir", str(STATIC), str(SRC_PPTX)],
            check=True, capture_output=True, timeout=120,
        )
        return RAW_PDF.exists()
    except Exception as e:
        log.warning("libreoffice convert failed: %s", e)
        return False


def _apply_watermark() -> bool:
    """Overlay the watermark onto every page and emit ``OUT_PDF``."""
    if not RAW_PDF.exists():
        return False
    if OUT_PDF.exists() and OUT_PDF.stat().st_mtime >= RAW_PDF.stat().st_mtime:
        return True
    reader = PdfReader(str(RAW_PDF))
    writer = PdfWriter()
    for page in reader.pages:
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)
        wm_pdf = PdfReader(_make_watermark(w, h))
        # Overlay watermark on top of the slide content at ~5% alpha so it
        # reads as a faint brand wash but does not hide behind opaque slide
        # backgrounds.
        page.merge_page(wm_pdf.pages[0])
        writer.add_page(page)
    # Apply metadata + permissions hint. PDF readers honour these flags.
    writer.add_metadata({
        "/Title": "Vakuai — Marketing Deck",
        "/Author": "Vakuai (DigiTrans Partners)",
        "/Subject": "Vakuai product overview — Confidential",
        "/Keywords": "Vakuai, DigiTrans, ERP, AI, Telecom, Finance",
        "/Creator": "vakuai.com",
        "/Producer": "vakuai.com",
    })
    # Read-only intent: owner password locks editing. Set permissions to
    # PRINT only — readers honour this hint (no copy/edit/extract).
    try:
        from pypdf.constants import UserAccessPermissions as _UAP
        writer.encrypt(
            user_password="",
            owner_password="vakuai-do-not-edit-2026",
            use_128bit=True,
            permissions_flag=_UAP.PRINT,
        )
    except Exception as e:
        log.warning("PDF encryption skipped: %s", e)
    with OUT_PDF.open("wb") as f:
        writer.write(f)
    return True


def build_watermarked_deck() -> Path | None:
    """Idempotent pipeline. Returns the path to the watermarked PDF or None.

    Production-safe: if a pre-built watermarked PDF already ships with the
    deployment, we skip both LibreOffice conversion and the watermark step.
    This avoids hard-depending on LibreOffice being present in production
    containers.
    """
    if OUT_PDF.exists() and OUT_PDF.stat().st_size > 0:
        # Pre-built deck ships with the deployment — use it as-is.
        return OUT_PDF
    if not _convert_pptx_to_pdf():
        return None
    if not _apply_watermark():
        return None
    return OUT_PDF

"""Marketing material endpoints — one-page brochure PDF generated on demand
with reportlab.

The PDF is deliberately one printable A4 page so it sits in an email
attachment or sales-deck appendix. Logo + tagline header, three pillar
columns (ERP / Telecom / Finance), a benefits stripe, and a CTA footer.
"""
from io import BytesIO

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

router = APIRouter()

NAVY = colors.HexColor("#0B1733")
KLEIN = colors.HexColor("#0020C2")
GOLD = colors.HexColor("#C9A84C")
INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")
LIGHT = colors.HexColor("#F1F5F9")


def _draw_flyer(c: canvas.Canvas, w: float, h: float):
    # ---- Top navy band with brand lockup ----------------------------------
    c.setFillColor(NAVY); c.rect(0, h - 38 * mm, w, 38 * mm, fill=1, stroke=0)
    # Gold triangle logo (drawn vector — no PNG dependency at runtime)
    c.setFillColor(GOLD)
    tri_x, tri_y = 18 * mm, h - 30 * mm
    p = c.beginPath()
    p.moveTo(tri_x, tri_y); p.lineTo(tri_x + 14 * mm, tri_y); p.lineTo(tri_x + 7 * mm, tri_y + 13 * mm)
    p.close(); c.drawPath(p, fill=1, stroke=0)
    # Wordmark
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 26)
    c.drawString(38 * mm, h - 22 * mm, "VĀ")
    c.setFillColor(GOLD); c.drawString(38 * mm + 12 * mm, h - 22 * mm, "KU")
    c.setFillColor(colors.white); c.setFont("Helvetica", 9.5)
    c.drawString(38 * mm, h - 30 * mm, "The Only AI for your organization  ·  powered by DigiTrans")

    # Top-right URL pill
    c.setFillColor(GOLD); c.rect(w - 58 * mm, h - 26 * mm, 42 * mm, 8 * mm, fill=1, stroke=0)
    c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(w - 37 * mm, h - 20.5 * mm, "vakuai.com")

    # ---- Hero strapline ----------------------------------------------------
    y = h - 56 * mm
    c.setFillColor(INK); c.setFont("Helvetica-Bold", 22)
    c.drawString(18 * mm, y, "One AI that runs your ERP.")
    c.setFillColor(KLEIN); c.setFont("Helvetica-Bold", 22)
    c.drawString(18 * mm, y - 9 * mm, "Every agent, every tenant, every menu.")
    c.setFillColor(MUTED); c.setFont("Helvetica", 10.5)
    c.drawString(18 * mm, y - 17 * mm, "Vakuai sits on top of Oracle Fusion + your Telecom BSS and replaces the click-heavy admin work")
    c.drawString(18 * mm, y - 22 * mm, "with conversational agents, an interactive 4-layer wizard, and a tenant-aware admin console.")

    # ---- Three pillar columns --------------------------------------------
    pillars = [
        ("ERP AI AGENTS",        "24 agents covering AP/AR, journals, HR,\nprocurement, fixed assets, sales orders,\nbank ops — all with file attachments,\nlive Oracle lookups, and dry-run validation."),
        ("TELECOM SOLUTION",     "Live GPS asset lifecycle (sites, BTS,\nfibre), 5G slicing dashboards, spectrum\nlicensing, revenue assurance, and the\nFinance × BSS bridge."),
        ("FINANCE EFFICIENCY",   "Account overview, anomaly intelligence,\nvariance analysis, future insight, month-\nend orchestrator and the AI narrative\nfor the CFO inbox."),
    ]
    col_w = (w - 36 * mm - 12 * mm) / 3
    col_x = 18 * mm
    py = h - 88 * mm
    for title, body in pillars:
        c.setFillColor(LIGHT); c.rect(col_x, py - 56 * mm, col_w, 56 * mm, fill=1, stroke=0)
        c.setFillColor(KLEIN); c.rect(col_x, py, col_w, 0.8 * mm, fill=1, stroke=0)
        c.setFillColor(KLEIN); c.setFont("Helvetica-Bold", 10)
        c.drawString(col_x + 5 * mm, py - 7 * mm, title)
        c.setFillColor(INK); c.setFont("Helvetica", 9)
        ty = py - 14 * mm
        for line in body.split("\n"):
            c.drawString(col_x + 5 * mm, ty, line); ty -= 4.4 * mm
        col_x += col_w + 6 * mm

    # ---- Benefits stripe --------------------------------------------------
    sy = h - 158 * mm
    c.setFillColor(NAVY); c.rect(0, sy, w, 18 * mm, fill=1, stroke=0)
    items = [
        ("90%",  "less click work on ERP"),
        ("4-layer", "interactive AI wizard"),
        ("Multi-tenant", "from day one"),
        ("BYOK", "tenant LLM keys"),
        ("60+", "Vakuai-native tables"),
    ]
    spacing = w / len(items)
    for i, (big, small) in enumerate(items):
        cx = spacing * (i + 0.5)
        c.setFillColor(GOLD); c.setFont("Helvetica-Bold", 14)
        c.drawCentredString(cx, sy + 11 * mm, big)
        c.setFillColor(colors.white); c.setFont("Helvetica", 8.5)
        c.drawCentredString(cx, sy + 5 * mm, small)

    # ---- "How it works" mini-flow ----------------------------------------
    fy = sy - 30 * mm
    c.setFillColor(INK); c.setFont("Helvetica-Bold", 12)
    c.drawString(18 * mm, fy, "How a Vakuai conversation closes an ERP transaction")
    c.setFillColor(MUTED); c.setFont("Helvetica", 9)
    steps = ["Talk to Vaku in plain English",
             "Vaku looks up the live Oracle catalog",
             "The wizard fills the gaps + validates",
             "One click posts to Oracle + writes a Vakuai-native row"]
    sx = 18 * mm
    for i, step in enumerate(steps):
        c.setFillColor(KLEIN); c.circle(sx + 3 * mm, fy - 10 * mm, 3 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 9)
        c.drawCentredString(sx + 3 * mm, fy - 11.2 * mm, str(i + 1))
        c.setFillColor(INK); c.setFont("Helvetica", 8.5)
        c.drawString(sx + 8 * mm, fy - 11 * mm, step)
        sx += 45 * mm

    # ---- CTA footer -------------------------------------------------------
    c.setFillColor(GOLD); c.rect(0, 0, w, 22 * mm, fill=1, stroke=0)
    c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 14)
    c.drawString(18 * mm, 12 * mm, "Book a 30-minute live demo")
    c.setFillColor(NAVY); c.setFont("Helvetica", 9.5)
    c.drawString(18 * mm, 6 * mm, "vakuai.com  ·  hello@digitrans.partners  ·  Powered by DigiTrans Partners")
    c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 9.5)
    c.drawRightString(w - 18 * mm, 9 * mm, "Scan the QR or visit vakuai.com →")


def register_marketing_routes(api):
    @api.get("/marketing/brochure.pdf")
    async def brochure_pdf():
        """One-page A4 marketing flyer for Vakuai — generated on demand."""
        buf = BytesIO()
        w, h = A4
        c = canvas.Canvas(buf, pagesize=A4)
        c.setTitle("Vakuai — One AI for your ERP")
        c.setAuthor("Vakuai")
        _draw_flyer(c, w, h)
        c.showPage(); c.save()
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/pdf", headers={
            "Content-Disposition": 'attachment; filename="vakuai-brochure.pdf"',
            "Cache-Control": "public, max-age=300",
        })

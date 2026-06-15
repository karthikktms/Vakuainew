"""Marketing material endpoints — one-page brochure PDF generated on demand
with reportlab + an email-gated download for the full marketing deck.

The deck (``vakuai-marketing-deck.pptx``) sits in ``/app/backend/static`` and
is only served after the visitor submits a *work* email. Free providers
(gmail, hotmail, yahoo, outlook, etc.) are rejected. Every successful
download is recorded in the ``leads`` collection for follow-up.
"""
import os
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

NAVY = colors.HexColor("#0B1733")
KLEIN = colors.HexColor("#0020C2")
GOLD = colors.HexColor("#C9A84C")
INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")
LIGHT = colors.HexColor("#F1F5F9")

# Free / personal email domains we refuse for the gated download. Maintaining
# this list inline keeps the rule auditable. It is intentionally generous —
# better to block one legitimate user once than to fill the lead pipeline
# with throwaway sign-ups.
FREE_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com",
    "yahoo.com", "yahoo.co.in", "yahoo.co.uk", "yahoo.fr", "ymail.com", "rocketmail.com",
    "hotmail.com", "hotmail.co.uk", "hotmail.fr", "live.com", "live.in", "msn.com", "outlook.com", "outlook.in",
    "icloud.com", "me.com", "mac.com",
    "aol.com",
    "proton.me", "protonmail.com",
    "gmx.com", "gmx.de", "gmx.net",
    "mail.com", "zoho.com", "yandex.com", "yandex.ru",
    "fastmail.com", "tutanota.com",
    "qq.com", "163.com", "126.com",
    "rediffmail.com",
    # Throwaway / temporary mailbox providers
    "mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com",
    "trashmail.com", "throwawaymail.com", "yopmail.com",
}

EMAIL_RX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DECK_PATH = Path(__file__).resolve().parent.parent / "static" / "vakuai-marketing-deck.pptx"


def _is_work_email(email: str) -> tuple[bool, str]:
    """Return (ok, reason). ``reason`` is empty when ``ok``."""
    e = (email or "").strip().lower()
    if not EMAIL_RX.match(e):
        return False, "Please enter a valid email address."
    domain = e.split("@", 1)[1]
    if domain in FREE_EMAIL_DOMAINS:
        return False, "Please use your work email (we don't accept personal addresses like Gmail, Yahoo or Hotmail)."
    return True, ""


class LeadCaptureIn(BaseModel):
    email: str
    name: str | None = ""
    company: str | None = ""
    role: str | None = ""


def _draw_flyer(c: canvas.Canvas, w: float, h: float):
    # ---- Top navy band with brand lockup ----------------------------------
    c.setFillColor(NAVY); c.rect(0, h - 38 * mm, w, 38 * mm, fill=1, stroke=0)
    c.setFillColor(GOLD)
    tri_x, tri_y = 18 * mm, h - 30 * mm
    p = c.beginPath()
    p.moveTo(tri_x, tri_y); p.lineTo(tri_x + 14 * mm, tri_y); p.lineTo(tri_x + 7 * mm, tri_y + 13 * mm)
    p.close(); c.drawPath(p, fill=1, stroke=0)
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 26)
    c.drawString(38 * mm, h - 22 * mm, "VĀ")
    c.setFillColor(GOLD); c.drawString(38 * mm + 12 * mm, h - 22 * mm, "KU")
    c.setFillColor(colors.white); c.setFont("Helvetica", 9.5)
    c.drawString(38 * mm, h - 30 * mm, "The Only AI for your organization  ·  powered by DigiTrans")

    c.setFillColor(GOLD); c.rect(w - 58 * mm, h - 26 * mm, 42 * mm, 8 * mm, fill=1, stroke=0)
    c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(w - 37 * mm, h - 20.5 * mm, "vakuai.com")

    y = h - 56 * mm
    c.setFillColor(INK); c.setFont("Helvetica-Bold", 22)
    c.drawString(18 * mm, y, "One AI that runs your ERP.")
    c.setFillColor(KLEIN); c.setFont("Helvetica-Bold", 22)
    c.drawString(18 * mm, y - 9 * mm, "Every agent, every tenant, every menu.")
    c.setFillColor(MUTED); c.setFont("Helvetica", 10.5)
    c.drawString(18 * mm, y - 17 * mm, "Vakuai sits on top of Oracle Fusion + your Telecom BSS and replaces the click-heavy admin work")
    c.drawString(18 * mm, y - 22 * mm, "with conversational agents, an interactive 4-layer wizard, and a tenant-aware admin console.")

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

    fy = sy - 30 * mm
    c.setFillColor(INK); c.setFont("Helvetica-Bold", 12)
    c.drawString(18 * mm, fy, "How a Vakuai conversation closes an ERP transaction")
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

    c.setFillColor(GOLD); c.rect(0, 0, w, 22 * mm, fill=1, stroke=0)
    c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 14)
    c.drawString(18 * mm, 12 * mm, "Book a 30-minute live demo")
    c.setFillColor(NAVY); c.setFont("Helvetica", 9.5)
    c.drawString(18 * mm, 6 * mm, "vakuai.com  ·  hello@digitrans.partners  ·  Powered by DigiTrans Partners")
    c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 9.5)
    c.drawRightString(w - 18 * mm, 9 * mm, "Visit vakuai.com →")


def register_marketing_routes(api):

    # ---------------- Public PDF (1-pager, no gate) ----------------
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

    # ---------------- Email-gated full deck ----------------
    # NOTE: ``db`` is bound at register-time below.
    from server import db  # noqa: E402

    @api.post("/marketing/request-deck")
    async def request_deck(body: LeadCaptureIn, request: Request):
        """Capture a lead and return a one-time download token for the deck.

        Validates that the email is a work email (not Gmail / Yahoo / etc.).
        Persists the lead in ``leads`` so sales can follow up.
        """
        ok, reason = _is_work_email(body.email)
        if not ok:
            raise HTTPException(400, reason)

        token = uuid.uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        await db.leads.insert_one({
            "id": token,
            "tenant_id": "co:vakuai",
            "email": body.email.strip().lower(),
            "name": (body.name or "").strip(),
            "company": (body.company or "").strip(),
            "role": (body.role or "").strip(),
            "source": "marketing_deck_download",
            "ip": request.client.host if request.client else "",
            "user_agent": request.headers.get("user-agent", ""),
            "downloaded": False,
            "created_at": now,
            "download_token": token,
        })
        return {"ok": True, "download_token": token}

    @api.get("/marketing/deck")
    async def download_deck(token: str):
        """Serve the marketing deck. Requires the one-time token from
        ``/request-deck``. Token is single-use but we keep it valid for 24h."""
        if not token:
            raise HTTPException(400, "Missing token")
        lead = await db.leads.find_one({"download_token": token})
        if not lead:
            raise HTTPException(403, "Invalid or expired token")
        # Token TTL: 24h. Cheap server-side check using the ISO timestamp.
        try:
            created = datetime.fromisoformat(lead["created_at"].replace("Z", "+00:00"))
            age_h = (datetime.now(timezone.utc) - created).total_seconds() / 3600
            if age_h > 24:
                raise HTTPException(403, "Token expired — please request again")
        except (KeyError, ValueError):
            pass

        if not DECK_PATH.exists():
            raise HTTPException(500, "Marketing deck file is missing")

        # Mark downloaded for sales follow-up tracking.
        await db.leads.update_one(
            {"download_token": token},
            {"$set": {"downloaded": True, "downloaded_at": datetime.now(timezone.utc).isoformat()},
             "$inc": {"download_count": 1}},
        )
        return FileResponse(
            str(DECK_PATH),
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            filename="Vakuai - Marketing Deck.pptx",
            headers={"Cache-Control": "no-store"},
        )


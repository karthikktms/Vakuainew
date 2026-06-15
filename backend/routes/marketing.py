"""Marketing material endpoints — email-gated watermarked PDF deck.

Flow
----
1. Visitor enters a *work* email (Gmail/Yahoo/etc. rejected) via
   ``POST /api/marketing/request-deck`` → returns a one-time token.
2. Visitor downloads ``GET /api/marketing/deck?token=...`` which serves the
   watermarked, read-only PDF copy of the source ``.pptx``.

The deck is converted from PPTX → PDF and watermarked with "VAKUAI" diagonal
tiles + CONFIDENTIAL footer at module import. See ``marketing_deck.py``.
"""
import asyncio
import os
import re
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from email_helper import render_lead_email, send_email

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
    "mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com",
    "trashmail.com", "throwawaymail.com", "yopmail.com",
}
EMAIL_RX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_work_email(email: str) -> tuple[bool, str]:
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


def register_marketing_routes(api):
    # Lazy import to avoid circulars with server.py.
    from server import db  # noqa: E402
    from marketing_deck import build_watermarked_deck  # noqa: E402

    # Build the watermarked PDF once at startup. If conversion fails (e.g.,
    # libreoffice missing in a stripped container) the request handler will
    # surface a 500 with a clear message instead of crashing the app.
    DECK_PDF = build_watermarked_deck()

    @api.post("/marketing/request-deck")
    async def request_deck(body: LeadCaptureIn, request: Request):
        """Capture a lead and issue a one-time download token for the deck."""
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
        # Notify sales inbox in the background — never block the download.
        notify_to = os.environ.get("LEAD_NOTIFY_EMAIL", "Karthikk@digitrans.partners")
        lead = {
            "name": body.name, "email": body.email, "company": body.company,
            "role": body.role, "source": "marketing_deck_download",
            "created_at": now, "ip": request.client.host if request.client else "",
        }
        subject, html = render_lead_email(lead)
        asyncio.get_event_loop().run_in_executor(
            None, lambda: send_email(notify_to, subject, html, reply_to=body.email),
        )
        return {"ok": True, "download_token": token}

    @api.get("/marketing/deck")
    async def download_deck(token: str):
        """Serve the watermarked read-only PDF deck. 24h token TTL."""
        if not token:
            raise HTTPException(400, "Missing token")
        lead = await db.leads.find_one({"download_token": token})
        if not lead:
            raise HTTPException(403, "Invalid or expired token")
        try:
            created = datetime.fromisoformat(lead["created_at"].replace("Z", "+00:00"))
            if (datetime.now(timezone.utc) - created).total_seconds() / 3600 > 24:
                raise HTTPException(403, "Token expired — please request again")
        except (KeyError, ValueError):
            pass
        if not DECK_PDF or not DECK_PDF.exists():
            raise HTTPException(500, "Marketing deck is not available right now")
        await db.leads.update_one(
            {"download_token": token},
            {"$set": {"downloaded": True, "downloaded_at": datetime.now(timezone.utc).isoformat()},
             "$inc": {"download_count": 1}},
        )
        return FileResponse(
            str(DECK_PDF),
            media_type="application/pdf",
            filename="Vakuai - Marketing Deck.pdf",
            headers={"Cache-Control": "no-store"},
        )

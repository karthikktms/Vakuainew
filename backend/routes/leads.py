"""Marketing leads (public Book-a-Demo + admin list).

Endpoints:
- POST /api/leads   (public, no auth)
- GET  /api/leads   (auth)

Wired in via ``register(api, db, get_current_user, *, new_id, iso, now_utc)``.
"""
import asyncio
import logging
import os
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from email_helper import render_lead_email, send_email

log = logging.getLogger("treasury.leads")

_EMAIL_RX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LeadIn(BaseModel):
    name: str = ""
    email: str = ""
    message: Optional[str] = ""
    source: Optional[str] = "book-a-demo"
    company: Optional[str] = ""
    role: Optional[str] = ""
    industry: Optional[str] = ""


def register(api: APIRouter, db, get_current_user, *,
             new_id, iso, now_utc) -> None:

    @api.post("/leads")
    async def create_lead(body: LeadIn, request: Request):
        # Lightweight validation that returns a friendly string error instead
        # of Pydantic's structured list — the form just displays this as-is.
        name = (body.name or "").strip()
        email = (body.email or "").strip()
        if not name:
            raise HTTPException(400, "Please enter your name.")
        if not _EMAIL_RX.match(email):
            raise HTTPException(400, "Please enter a valid email address.")
        doc = {
            "id": new_id(),
            "tenant_id": "co:vakuai",
            "name": name,
            "email": email,
            "message": (body.message or "").strip(),
            "company": (body.company or "").strip(),
            "role": (body.role or "").strip(),
            "industry": (body.industry or "").strip(),
            "source": body.source or "book-a-demo",
            "status": "new",
            "ip": request.client.host if request.client else "",
            "user_agent": request.headers.get("user-agent", ""),
            "created_at": iso(now_utc()),
        }
        await db.leads.insert_one(doc)

        # Fire-and-forget notification to the sales inbox.
        notify_to = os.environ.get("LEAD_NOTIFY_EMAIL", "Karthikk@digitrans.partners")
        subject, html = render_lead_email(doc)
        asyncio.get_event_loop().run_in_executor(
            None, lambda: send_email(notify_to, subject, html, reply_to=email),
        )

        return {"ok": True, "message": "Demo requested successfully. Our team will contact you."}

    @api.get("/leads")
    async def list_leads(user: dict = Depends(get_current_user)):
        return await db.leads.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)

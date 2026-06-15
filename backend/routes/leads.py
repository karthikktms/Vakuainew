"""Marketing leads (public Book-a-Demo + admin list).

Endpoints:
- POST /api/leads   (public, no auth)
- GET  /api/leads   (auth)

Wired in via ``register(api, db, get_current_user, *, new_id, iso, now_utc)``.
"""
import asyncio
import logging
import os
from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr

from email_helper import render_lead_email, send_email

log = logging.getLogger("treasury.leads")


class LeadIn(BaseModel):
    name: str
    email: EmailStr
    message: Optional[str] = ""
    source: Optional[str] = "book-a-demo"
    company: Optional[str] = ""
    role: Optional[str] = ""


def register(api: APIRouter, db, get_current_user, *,
             new_id, iso, now_utc) -> None:

    @api.post("/leads")
    async def create_lead(body: LeadIn, request: Request):
        doc = {
            "id": new_id(),
            "tenant_id": "co:vakuai",
            "name": body.name.strip(),
            "email": body.email,
            "message": (body.message or "").strip(),
            "company": (body.company or "").strip(),
            "role": (body.role or "").strip(),
            "source": body.source or "book-a-demo",
            "status": "new",
            "ip": request.client.host if request.client else "",
            "user_agent": request.headers.get("user-agent", ""),
            "created_at": iso(now_utc()),
        }
        await db.leads.insert_one(doc)

        # Fire-and-forget notification to the sales inbox. We don't await the
        # SMTP call on the request thread to keep the endpoint snappy and
        # never let an SMTP hiccup fail the user submission.
        notify_to = os.environ.get("LEAD_NOTIFY_EMAIL", "Karthikk@digitrans.partners")
        subject, html = render_lead_email(doc)

        def _send():
            send_email(notify_to, subject, html, reply_to=body.email)

        asyncio.get_event_loop().run_in_executor(None, _send)

        return {"ok": True, "message": "Demo requested successfully. Our team will contact you."}

    @api.get("/leads")
    async def list_leads(user: dict = Depends(get_current_user)):
        return await db.leads.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)

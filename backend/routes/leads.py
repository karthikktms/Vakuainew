"""Marketing leads (public Book-a-Demo + admin list).

Endpoints:
- POST /api/leads   (public, no auth)
- GET  /api/leads   (auth)

Wired in via ``register(api, db, get_current_user, *, new_id, iso, now_utc)``.
"""
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr


class LeadIn(BaseModel):
    name: str
    email: EmailStr
    message: Optional[str] = ""
    source: Optional[str] = "book-a-demo"


def register(api: APIRouter, db, get_current_user, *,
             new_id, iso, now_utc) -> None:

    @api.post("/leads")
    async def create_lead(body: LeadIn):
        doc = {
            "id": new_id(),
            "name": body.name.strip(),
            "email": body.email,
            "message": (body.message or "").strip(),
            "source": body.source or "book-a-demo",
            "status": "new",
            "created_at": iso(now_utc()),
        }
        await db.leads.insert_one(doc)
        return {"ok": True, "message": "Demo requested successfully. Our team will contact you."}

    @api.get("/leads")
    async def list_leads(user: dict = Depends(get_current_user)):
        return await db.leads.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)

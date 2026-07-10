"""CAM inventory — stock roll-forward, opening balances and executive dashboard."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import helpers as h


def register(api: APIRouter, db, get_current_user, new_id) -> None:

    @api.get("/cam/inventory")
    async def inventory(user: dict = Depends(get_current_user)):
        return {"rows": await h.inventory(db, h.tid_of(user))}

    @api.post("/cam/stocks")
    async def set_opening(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = h.tid_of(user)
        loc, com = body.get("location", ""), body.get("commodity", "")
        if loc not in await h.codes(db, tid, "location") \
                or com not in await h.codes(db, tid, "commodity"):
            raise HTTPException(400, "Unknown location or commodity")
        try:
            opening = float(body.get("opening", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Opening must be a valid number")
        if opening < 0:
            raise HTTPException(400, "Opening stock must be a positive number")
        await db.cam_stocks.update_one(
            {"tenant_id": tid, "location": loc, "commodity": com},
            {"$set": {"tenant_id": tid, "location": loc, "commodity": com,
                      "opening": opening, "updated_at": h.now_iso()}}, upsert=True)
        return {"ok": True}

    @api.get("/cam/dashboard")
    async def dashboard(user: dict = Depends(get_current_user)):
        return await h.dashboard(db, h.tid_of(user))

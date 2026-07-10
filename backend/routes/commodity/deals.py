"""CAM trade capture — physical buy/sell deals."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import helpers as h


def register(api: APIRouter, db, get_current_user, new_id) -> None:

    @api.get("/cam/deals")
    async def list_deals(status: str = "", commodity: str = "",
                         user: dict = Depends(get_current_user)):
        q = {"tenant_id": h.tid_of(user)}
        if status:
            q["status"] = status
        if commodity:
            q["commodity"] = commodity
        return await db.cam_deals.find(q, {"_id": 0}).sort("deal_no", -1).to_list(500)

    @api.post("/cam/deals")
    async def upsert_deal(body: dict = Body(...), user: dict = Depends(get_current_user)):
        return await h.upsert_deal(db, new_id, h.tid_of(user), user, body)

    @api.delete("/cam/deals/{did}")
    async def delete_deal(did: str, user: dict = Depends(get_current_user)):
        tid = h.tid_of(user)
        deal = await db.cam_deals.find_one({"tenant_id": tid, "id": did})
        if deal and await db.cam_movements.count_documents(
                {"tenant_id": tid, "deal_no": deal["deal_no"]}):
            raise HTTPException(400, "Deal has movements — delete or reassign them first")
        await db.cam_deals.delete_one({"tenant_id": tid, "id": did})
        return {"ok": True}

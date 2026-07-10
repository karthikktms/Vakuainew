"""CAM scheduling & logistics — movements against deals."""
from fastapi import APIRouter, Body, Depends

from . import helpers as h


def register(api: APIRouter, db, get_current_user, new_id) -> None:

    @api.get("/cam/movements")
    async def list_movements(status: str = "", deal_no: str = "",
                             user: dict = Depends(get_current_user)):
        q = {"tenant_id": h.tid_of(user)}
        if status:
            q["status"] = status
        if deal_no:
            q["deal_no"] = deal_no
        return await db.cam_movements.find(q, {"_id": 0}).sort("movement_no", -1).to_list(500)

    @api.post("/cam/movements")
    async def upsert_movement(body: dict = Body(...), user: dict = Depends(get_current_user)):
        return await h.upsert_movement(db, new_id, h.tid_of(user), user, body)

    @api.delete("/cam/movements/{mid}")
    async def delete_movement(mid: str, user: dict = Depends(get_current_user)):
        await db.cam_movements.delete_one({"tenant_id": h.tid_of(user), "id": mid})
        return {"ok": True}

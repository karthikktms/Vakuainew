"""CAM masters — commodities, locations, counterparties, transport modes."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import helpers as h


def register(api: APIRouter, db, get_current_user, new_id) -> None:

    @api.get("/cam/masters")
    async def list_masters(kind: str = "", user: dict = Depends(get_current_user)):
        q = {"tenant_id": h.tid_of(user)}
        if kind:
            q["kind"] = kind
        return await db.cam_masters.find(q, {"_id": 0}).sort("code", 1).to_list(1000)

    @api.post("/cam/masters")
    async def upsert_master(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = h.tid_of(user)
        kind = body.get("kind", "")
        if kind not in h.MASTER_KINDS:
            raise HTTPException(400, f"kind must be one of {h.MASTER_KINDS}")
        code = (body.get("code") or "").strip().upper()
        name = (body.get("name") or "").strip()
        if not code:
            raise HTTPException(400, "Code is mandatory")
        if not name:
            raise HTTPException(400, "Name is mandatory")
        existing = await db.cam_masters.find_one({"tenant_id": tid, "kind": kind, "code": code})
        if existing and existing.get("id") != body.get("id"):
            raise HTTPException(400, f"A {kind} with code '{code}' already exists")
        doc = {"id": body.get("id") or new_id(), "tenant_id": tid, "kind": kind,
               "code": code, "name": name, "attrs": body.get("attrs") or {},
               "updated_at": h.now_iso(), "updated_by": user.get("email", "")}
        await db.cam_masters.update_one({"tenant_id": tid, "id": doc["id"]},
                                        {"$set": doc}, upsert=True)
        return {k: v for k, v in doc.items() if k != "_id"}

    @api.delete("/cam/masters/{mid}")
    async def delete_master(mid: str, user: dict = Depends(get_current_user)):
        await db.cam_masters.delete_one({"tenant_id": h.tid_of(user), "id": mid})
        return {"ok": True}

"""CAM back office — terminal/carrier tickets and movement reconciliation."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import helpers as h


def register(api: APIRouter, db, get_current_user, new_id) -> None:

    @api.get("/cam/tickets")
    async def list_tickets(user: dict = Depends(get_current_user)):
        return await db.cam_tickets.find({"tenant_id": h.tid_of(user)}, {"_id": 0}) \
            .sort("ticket_no", -1).to_list(1000)

    @api.post("/cam/tickets")
    async def upsert_ticket(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = h.tid_of(user)
        move = await db.cam_movements.find_one(
            {"tenant_id": tid, "movement_no": body.get("movement_no", "")})
        if not move:
            raise HTTPException(400, f"Unknown movement '{body.get('movement_no')}'")
        try:
            volume = float(body.get("volume", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Volume must be a valid number")
        if volume <= 0:
            raise HTTPException(400, "Volume must be a positive number")
        if not body.get("ticket_date"):
            raise HTTPException(400, "Ticket Date is mandatory")
        tno = body.get("ticket_no") or await h.next_no(db, tid, db.cam_tickets, "T")
        doc = {"id": body.get("id") or new_id(), "tenant_id": tid, "ticket_no": tno,
               "movement_no": move["movement_no"], "volume": volume,
               "ticket_date": body["ticket_date"], "source": body.get("source", "terminal"),
               "updated_at": h.now_iso(), "updated_by": user.get("email", "")}
        await db.cam_tickets.update_one({"tenant_id": tid, "id": doc["id"]},
                                        {"$set": doc}, upsert=True)
        return {k: v for k, v in doc.items() if k != "_id"}

    @api.delete("/cam/tickets/{tid_}")
    async def delete_ticket(tid_: str, user: dict = Depends(get_current_user)):
        await db.cam_tickets.delete_one({"tenant_id": h.tid_of(user), "id": tid_})
        return {"ok": True}

    @api.get("/cam/reconciliation")
    async def reconciliation(user: dict = Depends(get_current_user)):
        return await h.reconciliation(db, h.tid_of(user))

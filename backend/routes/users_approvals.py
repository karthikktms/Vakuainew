"""User & Role Management + Maker/Checker Approvals.

Endpoints:
- GET  /api/users
- POST /api/users/role
- GET  /api/approvals
- POST /api/approvals/{txn_id}/approve
- POST /api/approvals/{txn_id}/reject

Wired in via ``register(api, db, get_current_user, *, iso, now_utc)``.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr


class RoleUpdateIn(BaseModel):
    email: EmailStr
    role: Literal["admin", "maker", "checker", "user", "product_admin"]


def register(api: APIRouter, db, get_current_user, *, iso, now_utc) -> None:

    def require_checker(user: dict):
        if user.get("role") not in ("admin", "checker"):
            raise HTTPException(403, "Only checker or admin can approve")

    @api.get("/users")
    async def list_users(user: dict = Depends(get_current_user)):
        if user.get("role") != "admin":
            raise HTTPException(403, "Admins only")
        return await db.users.find({}, {"_id": 0, "password_hash": 0}).to_list(1000)

    @api.post("/users/role")
    async def update_role(body: RoleUpdateIn, user: dict = Depends(get_current_user)):
        if user.get("role") != "admin":
            raise HTTPException(403, "Admins only")
        res = await db.users.update_one({"email": body.email.lower()}, {"$set": {"role": body.role}})
        if not res.matched_count:
            raise HTTPException(404, "User not found")
        return {"ok": True}

    @api.get("/approvals")
    async def list_pending(user: dict = Depends(get_current_user)):
        rows = await db.transactions.find({"status": "pending"}, {"_id": 0}).sort("created_at", -1).to_list(2000)
        return {"count": len(rows), "transactions": rows}

    @api.post("/approvals/{txn_id}/approve")
    async def approve_txn(txn_id: str, user: dict = Depends(get_current_user)):
        require_checker(user)
        res = await db.transactions.update_one(
            {"id": txn_id, "status": "pending"},
            {"$set": {"status": "approved", "approved_by": user["email"], "approved_at": iso(now_utc())}},
        )
        if not res.matched_count:
            raise HTTPException(404, "Pending transaction not found")
        return {"ok": True}

    @api.post("/approvals/{txn_id}/reject")
    async def reject_txn(txn_id: str, user: dict = Depends(get_current_user)):
        require_checker(user)
        res = await db.transactions.update_one(
            {"id": txn_id, "status": "pending"},
            {"$set": {"status": "rejected", "rejected_by": user["email"], "rejected_at": iso(now_utc())}},
        )
        if not res.matched_count:
            raise HTTPException(404, "Pending transaction not found")
        return {"ok": True}

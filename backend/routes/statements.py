"""Bank Statement import + Reconciliation.

Endpoints:
- POST /api/bank-statements/upload-csv
- POST /api/bank-statements/sync-lean
- GET  /api/bank-statements
- GET  /api/reconciliation/suggestions
- POST /api/reconciliation/match
- POST /api/reconciliation/unmatch

Wired in via ``register(api, db, get_current_user, *, lean_app_token,
lean_customer_id, new_id, iso, now_utc)``.
"""
import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel


class ReconcileMatchIn(BaseModel):
    bank_line_id: str
    transaction_id: str


def register(api: APIRouter, db, get_current_user, *,
             lean_app_token: str, lean_customer_id: str,
             new_id, iso, now_utc) -> None:

    @api.post("/bank-statements/upload-csv")
    async def upload_csv(bank_account_id: str, file: UploadFile = File(...), _: dict = Depends(get_current_user)):
        acct = await db.bank_accounts.find_one({"id": bank_account_id}, {"_id": 0})
        if not acct:
            raise HTTPException(404, "Bank account not found")
        content = (await file.read()).decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(content))
        imported = 0
        for row in reader:
            norm = {k.lower().strip(): (v or "").strip() for k, v in row.items()}
            date_v = norm.get("date") or norm.get("value_date") or norm.get("posting_date") or ""
            desc = norm.get("description") or norm.get("narration") or norm.get("details") or ""
            ref = norm.get("reference") or norm.get("ref") or ""
            debit = float(norm.get("debit") or 0 or 0)
            credit = float(norm.get("credit") or 0 or 0)
            amount = credit - debit
            if not amount and norm.get("amount"):
                try:
                    amount = float(norm["amount"])
                except ValueError:
                    amount = 0
            try:
                iso_date = datetime.fromisoformat(date_v).date().isoformat() if date_v else iso(now_utc())[:10]
            except ValueError:
                iso_date = iso(now_utc())[:10]
            line = {
                "id": new_id(),
                "bank_account_id": bank_account_id,
                "value_date": iso_date,
                "description": desc,
                "reference": ref,
                "amount": round(amount, 2),
                "currency": acct["currency"],
                "matched": False,
                "matched_transaction_id": None,
                "source": "csv",
                "created_at": iso(now_utc()),
            }
            await db.bank_lines.insert_one(line)
            imported += 1
        return {"imported": imported}

    @api.post("/bank-statements/sync-lean")
    async def sync_lean(payload: dict, _: dict = Depends(get_current_user)):
        bank_account_id = payload.get("bank_account_id")
        if not bank_account_id:
            raise HTTPException(400, "bank_account_id required")
        if not lean_app_token or not lean_customer_id:
            return {
                "imported": 0,
                "status": "unconfigured",
                "message": "Lean Tech credentials not configured. Set LEAN_APP_TOKEN and LEAN_CUSTOMER_ID in backend/.env. Until then, use CSV upload.",
            }
        return {"imported": 0, "status": "stub", "message": "Lean Tech integration scaffolded; awaiting customer onboarding."}

    @api.get("/bank-statements")
    async def list_bank_lines(bank_account_id: Optional[str] = None, _: dict = Depends(get_current_user)):
        q = {}
        if bank_account_id:
            q["bank_account_id"] = bank_account_id
        return await db.bank_lines.find(q, {"_id": 0}).sort("value_date", -1).to_list(5000)

    @api.get("/reconciliation/suggestions")
    async def reconcile_suggestions(bank_account_id: str, _: dict = Depends(get_current_user)):
        lines = await db.bank_lines.find(
            {"bank_account_id": bank_account_id, "matched": False}, {"_id": 0}
        ).to_list(5000)
        txns = await db.transactions.find(
            {"bank_account_id": bank_account_id, "reconciled": False}, {"_id": 0}
        ).to_list(5000)
        suggestions = []
        for line in lines:
            line_amt = line["amount"]
            line_date = datetime.fromisoformat(line["value_date"]).date()
            candidates = []
            for t in txns:
                t_amt = t.get("direction_sign", 0)
                if abs(t_amt) < 0.005:
                    continue
                try:
                    t_date = datetime.fromisoformat(t["value_date"][:10]).date()
                except Exception:
                    continue
                days = abs((line_date - t_date).days)
                if days > 5:
                    continue
                if abs(t_amt - line_amt) < 0.01:
                    score = 100 - days * 5
                    candidates.append({"transaction": t, "score": score, "days_diff": days})
            candidates.sort(key=lambda x: -x["score"])
            suggestions.append({"bank_line": line, "candidates": candidates[:3]})
        return {"suggestions": suggestions}

    @api.post("/reconciliation/match")
    async def reconcile_match(body: ReconcileMatchIn, _: dict = Depends(get_current_user)):
        line = await db.bank_lines.find_one({"id": body.bank_line_id})
        txn = await db.transactions.find_one({"id": body.transaction_id})
        if not line or not txn:
            raise HTTPException(404, "Bank line or transaction not found")
        await db.bank_lines.update_one({"id": body.bank_line_id}, {
            "$set": {"matched": True, "matched_transaction_id": body.transaction_id, "matched_at": iso(now_utc())}
        })
        await db.transactions.update_one({"id": body.transaction_id}, {
            "$set": {"reconciled": True, "reconciled_bank_line_id": body.bank_line_id, "reconciled_at": iso(now_utc())}
        })
        return {"ok": True}

    @api.post("/reconciliation/unmatch")
    async def reconcile_unmatch(body: ReconcileMatchIn, _: dict = Depends(get_current_user)):
        await db.bank_lines.update_one({"id": body.bank_line_id}, {
            "$set": {"matched": False, "matched_transaction_id": None}
        })
        await db.transactions.update_one({"id": body.transaction_id}, {
            "$set": {"reconciled": False, "reconciled_bank_line_id": None}
        })
        return {"ok": True}

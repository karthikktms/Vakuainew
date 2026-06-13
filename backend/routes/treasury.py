"""Treasury core: Bank Accounts, Transactions ledger, Fixed Deposits, Loans, Maturity.

Endpoints:
- GET/POST/DELETE  /api/bank-accounts
- GET/POST         /api/transactions
- GET/POST/DELETE  /api/fixed-deposits  (+ /accrue)
- GET/POST/DELETE  /api/loans           (+ /accrue, /repay)
- POST             /api/maturity/run

Wired in via ``register(api, db, get_current_user, *, post_transaction,
compute_accrued_interest, collect_active_collateral, get_latest_rate,
new_id, iso, now_utc)``.
"""
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel


class BankAccountIn(BaseModel):
    name: str
    bank_name: str
    account_number: str
    currency: str
    opening_balance: float = 0.0


class TransactionIn(BaseModel):
    txn_type: Literal[
        "principal_disbursement", "principal_repayment",
        "interest_accrual", "interest_payment",
        "fx_deal", "mtm_revaluation",
        "bank_credit", "bank_debit",
    ]
    amount: float
    currency: str
    value_date: str
    reference: Optional[str] = ""
    description: Optional[str] = ""
    instrument_type: Optional[Literal["fd", "loan", "fx", "bank", "other"]] = "other"
    instrument_id: Optional[str] = None
    bank_account_id: Optional[str] = None
    counter_currency: Optional[str] = None
    counter_amount: Optional[float] = None
    fx_rate: Optional[float] = None


class FixedDepositIn(BaseModel):
    counterparty: str
    principal: float
    currency: str
    interest_rate: float
    start_date: str
    maturity_date: str
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""


class LoanIn(BaseModel):
    counterparty: str
    principal: float
    currency: str
    interest_rate: float
    start_date: str
    maturity_date: str
    direction: Literal["borrowed", "lent"] = "borrowed"
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""


class LoanRepayIn(BaseModel):
    amount: float
    value_date: str
    interest_amount: Optional[float] = 0.0
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""


def register(api: APIRouter, db, get_current_user, *,
             post_transaction, compute_accrued_interest, collect_active_collateral,
             get_latest_rate,
             new_id, iso, now_utc) -> None:

    # ===== Bank Accounts =====
    @api.get("/bank-accounts")
    async def list_bank_accounts(_: dict = Depends(get_current_user)):
        rows = await db.bank_accounts.find({}, {"_id": 0}).to_list(500)
        collateral = await collect_active_collateral()
        account_ids = [r["id"] for r in rows]
        all_txns = await db.transactions.find(
            {"bank_account_id": {"$in": account_ids}}, {"_id": 0}
        ).to_list(100000)
        txns_by_account = {}
        for t in all_txns:
            txns_by_account.setdefault(t["bank_account_id"], []).append(t)

        for r in rows:
            bal = r.get("opening_balance", 0.0)
            for t in txns_by_account.get(r["id"], []):
                if t["txn_type"] in ("bank_credit", "principal_repayment", "interest_payment"):
                    bal += t["amount"] if t.get("direction", "in") == "in" else 0
                bal += t.get("direction_sign", 0)
            r["current_balance"] = round(bal, 2)
            locked = 0.0
            for c in collateral:
                if c["account_id"] != r["id"]:
                    continue
                if c["currency"] == r["currency"]:
                    locked += c["amount"]
                else:
                    rate = await get_latest_rate(c["currency"], r["currency"])
                    if rate is not None:
                        locked += c["amount"] * rate
            r["locked_collateral"] = round(locked, 2)
            r["available_balance"] = round(r["current_balance"] - locked, 2)
        return rows

    @api.post("/bank-accounts")
    async def create_bank_account(body: BankAccountIn, _: dict = Depends(get_current_user)):
        doc = {
            "id": new_id(),
            "name": body.name,
            "bank_name": body.bank_name,
            "account_number": body.account_number,
            "currency": body.currency.upper(),
            "opening_balance": float(body.opening_balance),
            "created_at": iso(now_utc()),
        }
        await db.bank_accounts.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.delete("/bank-accounts/{aid}")
    async def delete_bank_account(aid: str, _: dict = Depends(get_current_user)):
        res = await db.bank_accounts.delete_one({"id": aid})
        if not res.deleted_count:
            raise HTTPException(404, "Not found")
        return {"ok": True}

    # ===== Transactions =====
    @api.get("/transactions")
    async def list_transactions(
        instrument_type: Optional[str] = None,
        instrument_id: Optional[str] = None,
        bank_account_id: Optional[str] = None,
        _: dict = Depends(get_current_user),
    ):
        q = {"status": {"$ne": "rejected"}}
        if instrument_type:
            q["instrument_type"] = instrument_type
        if instrument_id:
            q["instrument_id"] = instrument_id
        if bank_account_id:
            q["bank_account_id"] = bank_account_id
        return await db.transactions.find(q, {"_id": 0}).sort("value_date", -1).to_list(5000)

    @api.post("/transactions")
    async def create_transaction(body: TransactionIn, user: dict = Depends(get_current_user)):
        p = body.model_dump()
        sign_map = {
            "principal_disbursement": -1,
            "principal_repayment": 1,
            "interest_accrual": 0,
            "interest_payment": 1,
            "fx_deal": 0,
            "mtm_revaluation": 0,
            "bank_credit": 1,
            "bank_debit": -1,
        }
        p["direction_sign"] = sign_map.get(p["txn_type"], 0) * float(p["amount"])
        return await post_transaction(p, user)

    # ===== Fixed Deposits =====
    @api.get("/fixed-deposits")
    async def list_fds(_: dict = Depends(get_current_user)):
        rows = await db.fixed_deposits.find({}, {"_id": 0}).to_list(1000)
        for r in rows:
            r["accrued_interest"] = await compute_accrued_interest(r["start_date"], r["principal"], r["interest_rate"])
            r["status"] = "matured" if datetime.fromisoformat(r["maturity_date"]).date() <= now_utc().date() else "active"
        return rows

    @api.post("/fixed-deposits")
    async def create_fd(body: FixedDepositIn, user: dict = Depends(get_current_user)):
        doc = {"id": new_id(), "created_at": iso(now_utc()), "matured_settled": False, **body.model_dump()}
        await db.fixed_deposits.insert_one(doc)
        await post_transaction({
            "txn_type": "principal_disbursement",
            "amount": float(body.principal),
            "currency": body.currency.upper(),
            "value_date": body.start_date,
            "reference": f"FD-{doc['id'][:8]}",
            "description": f"FD principal placed with {body.counterparty}",
            "instrument_type": "fd",
            "instrument_id": doc["id"],
            "bank_account_id": body.bank_account_id,
            "direction_sign": -float(body.principal),
        }, user)
        doc.pop("_id", None)
        return doc

    @api.post("/fixed-deposits/{fid}/accrue")
    async def accrue_fd(fid: str, _: dict = Depends(get_current_user)):
        fd = await db.fixed_deposits.find_one({"id": fid}, {"_id": 0})
        if not fd:
            raise HTTPException(404, "FD not found")
        accrued_total = await compute_accrued_interest(fd["start_date"], fd["principal"], fd["interest_rate"])
        posted = await db.transactions.find({"instrument_id": fid, "txn_type": "interest_accrual"}).to_list(1000)
        already = sum(t["amount"] for t in posted)
        delta = round(accrued_total - already, 2)
        if abs(delta) < 0.005:
            return {"posted": 0, "accrued_total": accrued_total}
        txn = await post_transaction({
            "txn_type": "interest_accrual",
            "amount": delta,
            "currency": fd["currency"],
            "value_date": iso(now_utc())[:10],
            "reference": f"FD-{fid[:8]}-ACC",
            "description": "Interest accrual",
            "instrument_type": "fd",
            "instrument_id": fid,
            "direction_sign": 0,
        })
        return {"posted": delta, "accrued_total": accrued_total, "transaction": txn}

    @api.delete("/fixed-deposits/{fid}")
    async def delete_fd(fid: str, _: dict = Depends(get_current_user)):
        res = await db.fixed_deposits.delete_one({"id": fid})
        await db.transactions.delete_many({"instrument_type": "fd", "instrument_id": fid})
        if not res.deleted_count:
            raise HTTPException(404, "Not found")
        return {"ok": True}

    # ===== Loans =====
    @api.get("/loans")
    async def list_loans(_: dict = Depends(get_current_user)):
        rows = await db.loans.find({}, {"_id": 0}).to_list(1000)
        loan_ids = [r["id"] for r in rows]
        all_repays = await db.transactions.find(
            {"instrument_id": {"$in": loan_ids}, "txn_type": "principal_repayment"}, {"_id": 0}
        ).to_list(50000)
        repaid_by_loan = {}
        for t in all_repays:
            repaid_by_loan[t["instrument_id"]] = repaid_by_loan.get(t["instrument_id"], 0.0) + t["amount"]
        for r in rows:
            r["accrued_interest"] = await compute_accrued_interest(r["start_date"], r["principal"], r["interest_rate"])
            r["outstanding"] = round(r["principal"] - repaid_by_loan.get(r["id"], 0.0), 2)
            r["status"] = "closed" if r["outstanding"] <= 0 else (
                "matured" if datetime.fromisoformat(r["maturity_date"]).date() <= now_utc().date() else "active"
            )
        return rows

    @api.post("/loans")
    async def create_loan(body: LoanIn, user: dict = Depends(get_current_user)):
        doc = {"id": new_id(), "created_at": iso(now_utc()), "matured_settled": False, **body.model_dump()}
        await db.loans.insert_one(doc)
        sign = 1 if body.direction == "borrowed" else -1
        await post_transaction({
            "txn_type": "principal_disbursement",
            "amount": float(body.principal),
            "currency": body.currency.upper(),
            "value_date": body.start_date,
            "reference": f"LN-{doc['id'][:8]}",
            "description": f"Loan {body.direction} with {body.counterparty}",
            "instrument_type": "loan",
            "instrument_id": doc["id"],
            "bank_account_id": body.bank_account_id,
            "direction_sign": sign * float(body.principal),
        }, user)
        doc.pop("_id", None)
        return doc

    @api.post("/loans/{lid}/accrue")
    async def accrue_loan(lid: str, _: dict = Depends(get_current_user)):
        ln = await db.loans.find_one({"id": lid}, {"_id": 0})
        if not ln:
            raise HTTPException(404, "Loan not found")
        accrued_total = await compute_accrued_interest(ln["start_date"], ln["principal"], ln["interest_rate"])
        posted = await db.transactions.find({"instrument_id": lid, "txn_type": "interest_accrual"}).to_list(1000)
        already = sum(t["amount"] for t in posted)
        delta = round(accrued_total - already, 2)
        if abs(delta) < 0.005:
            return {"posted": 0, "accrued_total": accrued_total}
        txn = await post_transaction({
            "txn_type": "interest_accrual",
            "amount": delta,
            "currency": ln["currency"],
            "value_date": iso(now_utc())[:10],
            "reference": f"LN-{lid[:8]}-ACC",
            "description": "Interest accrual",
            "instrument_type": "loan",
            "instrument_id": lid,
            "direction_sign": 0,
        })
        return {"posted": delta, "accrued_total": accrued_total, "transaction": txn}

    @api.delete("/loans/{lid}")
    async def delete_loan(lid: str, _: dict = Depends(get_current_user)):
        res = await db.loans.delete_one({"id": lid})
        await db.transactions.delete_many({"instrument_type": "loan", "instrument_id": lid})
        if not res.deleted_count:
            raise HTTPException(404, "Not found")
        return {"ok": True}

    @api.post("/loans/{lid}/repay")
    async def repay_loan(lid: str, body: LoanRepayIn, user: dict = Depends(get_current_user)):
        ln = await db.loans.find_one({"id": lid}, {"_id": 0})
        if not ln:
            raise HTTPException(404, "Loan not found")
        sign = -1 if ln.get("direction") == "borrowed" else 1
        txns = []
        if body.amount > 0:
            txns.append(await post_transaction({
                "txn_type": "principal_repayment",
                "amount": float(body.amount),
                "currency": ln["currency"],
                "value_date": body.value_date,
                "reference": f"LN-{lid[:8]}-RPY",
                "description": f"Loan principal repayment to {ln['counterparty']}",
                "instrument_type": "loan",
                "instrument_id": lid,
                "bank_account_id": body.bank_account_id or ln.get("bank_account_id"),
                "direction_sign": sign * float(body.amount),
            }, user))
        if body.interest_amount and body.interest_amount > 0:
            txns.append(await post_transaction({
                "txn_type": "interest_payment",
                "amount": float(body.interest_amount),
                "currency": ln["currency"],
                "value_date": body.value_date,
                "reference": f"LN-{lid[:8]}-INT",
                "description": f"Loan interest payment to {ln['counterparty']}",
                "instrument_type": "loan",
                "instrument_id": lid,
                "bank_account_id": body.bank_account_id or ln.get("bank_account_id"),
                "direction_sign": sign * float(body.interest_amount),
            }, user))
        return {"transactions": txns}

    # ===== Maturity =====
    @api.post("/maturity/run")
    async def run_maturity(user: dict = Depends(get_current_user)):
        today = now_utc().date()
        posted = []

        fds = await db.fixed_deposits.find({"matured_settled": {"$ne": True}}, {"_id": 0}).to_list(2000)
        for fd in fds:
            try:
                mat = datetime.fromisoformat(fd["maturity_date"]).date()
            except Exception:
                continue
            if mat > today:
                continue
            posted.append(await post_transaction({
                "txn_type": "principal_repayment",
                "amount": fd["principal"],
                "currency": fd["currency"],
                "value_date": fd["maturity_date"],
                "reference": f"FD-{fd['id'][:8]}-MAT",
                "description": f"FD maturity principal from {fd['counterparty']}",
                "instrument_type": "fd",
                "instrument_id": fd["id"],
                "bank_account_id": fd.get("bank_account_id"),
                "direction_sign": fd["principal"],
            }, user))
            accrued_total = await compute_accrued_interest(fd["start_date"], fd["principal"], fd["interest_rate"], fd["maturity_date"])
            prior = await db.transactions.find({"instrument_id": fd["id"], "txn_type": "interest_accrual"}).to_list(1000)
            already = sum(t["amount"] for t in prior)
            accrual_delta = round(accrued_total - already, 2)
            if accrual_delta > 0.005:
                posted.append(await post_transaction({
                    "txn_type": "interest_accrual",
                    "amount": accrual_delta,
                    "currency": fd["currency"],
                    "value_date": fd["maturity_date"],
                    "reference": f"FD-{fd['id'][:8]}-ACC-MAT",
                    "description": "Final accrual to maturity",
                    "instrument_type": "fd",
                    "instrument_id": fd["id"],
                    "direction_sign": 0,
                }, user))
            if accrued_total > 0.005:
                posted.append(await post_transaction({
                    "txn_type": "interest_payment",
                    "amount": accrued_total,
                    "currency": fd["currency"],
                    "value_date": fd["maturity_date"],
                    "reference": f"FD-{fd['id'][:8]}-INT",
                    "description": f"FD interest received from {fd['counterparty']}",
                    "instrument_type": "fd",
                    "instrument_id": fd["id"],
                    "bank_account_id": fd.get("bank_account_id"),
                    "direction_sign": accrued_total,
                }, user))
            await db.fixed_deposits.update_one({"id": fd["id"]}, {"$set": {"matured_settled": True, "matured_at": iso(now_utc())}})

        loans = await db.loans.find({"matured_settled": {"$ne": True}}, {"_id": 0}).to_list(2000)
        for ln in loans:
            try:
                mat = datetime.fromisoformat(ln["maturity_date"]).date()
            except Exception:
                continue
            if mat > today:
                continue
            repays = await db.transactions.find({"instrument_id": ln["id"], "txn_type": "principal_repayment"}).to_list(1000)
            outstanding = ln["principal"] - sum(t["amount"] for t in repays)
            sign = -1 if ln.get("direction") == "borrowed" else 1
            if outstanding > 0.005:
                posted.append(await post_transaction({
                    "txn_type": "principal_repayment",
                    "amount": outstanding,
                    "currency": ln["currency"],
                    "value_date": ln["maturity_date"],
                    "reference": f"LN-{ln['id'][:8]}-MAT",
                    "description": f"Loan maturity settlement with {ln['counterparty']}",
                    "instrument_type": "loan",
                    "instrument_id": ln["id"],
                    "bank_account_id": ln.get("bank_account_id"),
                    "direction_sign": sign * outstanding,
                }, user))
            await db.loans.update_one({"id": ln["id"]}, {"$set": {"matured_settled": True, "matured_at": iso(now_utc())}})

        return {"posted": len(posted), "transactions": posted}

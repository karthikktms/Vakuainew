"""Treasury Dashboard — single aggregated KPI endpoint.

Endpoint:
- GET /api/dashboard?base_currency=USD

Wired in via ``register(api, db, get_current_user, *, get_latest_rate,
compute_accrued_interest, collect_active_collateral)``.
"""
from typing import Optional

from fastapi import APIRouter, Depends


def register(api: APIRouter, db, get_current_user, *,
             get_latest_rate, compute_accrued_interest,
             collect_active_collateral) -> None:

    @api.get("/dashboard")
    async def dashboard(base_currency: str = "USD", _: dict = Depends(get_current_user)):
        base = base_currency.upper()

        fds = await db.fixed_deposits.find({}, {"_id": 0}).to_list(2000)
        loans = await db.loans.find({}, {"_id": 0}).to_list(2000)
        accts = await db.bank_accounts.find({}, {"_id": 0}).to_list(500)

        async def to_base(amount: float, ccy: str) -> Optional[float]:
            r = await get_latest_rate(ccy, base)
            return amount * r if r is not None else None

        total_fd = 0.0
        total_fd_known = True
        total_accrued = 0.0
        for fd in fds:
            v = await to_base(fd["principal"], fd["currency"])
            if v is None:
                total_fd_known = False
            else:
                total_fd += v
            acc = await compute_accrued_interest(fd["start_date"], fd["principal"], fd["interest_rate"])
            vb = await to_base(acc, fd["currency"])
            if vb is not None:
                total_accrued += vb

        total_loan = 0.0
        total_loan_known = True
        loan_ids = [ln["id"] for ln in loans]
        all_loan_repays = await db.transactions.find(
            {"instrument_id": {"$in": loan_ids}, "txn_type": "principal_repayment"}, {"_id": 0}
        ).to_list(50000)
        repaid_by_loan = {}
        for t in all_loan_repays:
            repaid_by_loan[t["instrument_id"]] = repaid_by_loan.get(t["instrument_id"], 0.0) + t["amount"]
        for ln in loans:
            outstanding = ln["principal"] - repaid_by_loan.get(ln["id"], 0.0)
            v = await to_base(outstanding, ln["currency"])
            if v is None:
                total_loan_known = False
            else:
                total_loan += v

        cash_by_ccy: dict[str, float] = {}
        total_cash = 0.0
        total_cash_known = True
        acct_ids = [a["id"] for a in accts]
        all_acct_txns = await db.transactions.find(
            {"bank_account_id": {"$in": acct_ids}}, {"_id": 0}
        ).to_list(100000)
        sign_by_account = {}
        for t in all_acct_txns:
            sign_by_account[t["bank_account_id"]] = sign_by_account.get(t["bank_account_id"], 0.0) + t.get("direction_sign", 0)
        for a in accts:
            bal = a.get("opening_balance", 0.0) + sign_by_account.get(a["id"], 0.0)
            cash_by_ccy[a["currency"]] = cash_by_ccy.get(a["currency"], 0) + bal
            v = await to_base(bal, a["currency"])
            if v is None:
                total_cash_known = False
            else:
                total_cash += v

        last_revals = await db.revaluations.find({"base_currency": base}, {"_id": 0}).sort("as_of", -1).limit(50).to_list(50)
        mtm_pnl = sum(r["pnl"] for r in last_revals[:20]) if last_revals else 0.0

        collateral = await collect_active_collateral()
        collateral_locked = 0.0
        collateral_locked_known = True
        for c in collateral:
            v = await to_base(c["amount"], c["currency"])
            if v is None:
                collateral_locked_known = False
            else:
                collateral_locked += v

        recent_txns = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)

        return {
            "base_currency": base,
            "kpis": {
                "total_fd": round(total_fd, 2) if total_fd_known else None,
                "total_loan": round(total_loan, 2) if total_loan_known else None,
                "total_cash": round(total_cash, 2) if total_cash_known else None,
                "accrued_interest": round(total_accrued, 2),
                "mtm_pnl": round(mtm_pnl, 2),
                "collateral_locked": round(collateral_locked, 2) if collateral_locked_known else None,
            },
            "cash_by_currency": [{"currency": k, "amount": round(v, 2)} for k, v in cash_by_ccy.items()],
            "recent_transactions": recent_txns,
        }

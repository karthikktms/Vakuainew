"""MTM (Mark-to-Market) Revaluation routes.

Endpoints:
- POST /api/revaluation/run
- GET  /api/revaluation/history

Wired in via ``register(api, db, get_current_user, *, get_latest_rate,
post_transaction, new_id, iso, now_utc)``.
"""
from fastapi import APIRouter, Depends


def register(api: APIRouter, db, get_current_user, *,
             get_latest_rate, post_transaction,
             new_id, iso, now_utc) -> None:

    @api.post("/revaluation/run")
    async def run_revaluation(payload: dict, _: dict = Depends(get_current_user)):
        base_ccy = (payload.get("base_currency") or "USD").upper()
        as_of = payload.get("as_of") or iso(now_utc())[:10]

        exposures: dict[str, float] = {}

        fds = await db.fixed_deposits.find({}, {"_id": 0}).to_list(2000)
        for fd in fds:
            exposures[fd["currency"]] = exposures.get(fd["currency"], 0) + fd["principal"]

        loans = await db.loans.find({}, {"_id": 0}).to_list(2000)
        loan_ids = [ln["id"] for ln in loans]
        all_loan_repays = await db.transactions.find(
            {"instrument_id": {"$in": loan_ids}, "txn_type": "principal_repayment"}, {"_id": 0}
        ).to_list(50000)
        repaid_by_loan = {}
        for t in all_loan_repays:
            repaid_by_loan[t["instrument_id"]] = repaid_by_loan.get(t["instrument_id"], 0.0) + t["amount"]
        for ln in loans:
            sign = 1 if ln.get("direction") == "lent" else -1
            outstanding = ln["principal"] - repaid_by_loan.get(ln["id"], 0.0)
            exposures[ln["currency"]] = exposures.get(ln["currency"], 0) + sign * outstanding

        accts = await db.bank_accounts.find({}, {"_id": 0}).to_list(500)
        acct_ids = [a["id"] for a in accts]
        all_acct_txns = await db.transactions.find(
            {"bank_account_id": {"$in": acct_ids}}, {"_id": 0}
        ).to_list(100000)
        sign_by_account = {}
        for t in all_acct_txns:
            sign_by_account[t["bank_account_id"]] = sign_by_account.get(t["bank_account_id"], 0.0) + t.get("direction_sign", 0)
        for a in accts:
            bal = a.get("opening_balance", 0.0) + sign_by_account.get(a["id"], 0.0)
            exposures[a["currency"]] = exposures.get(a["currency"], 0) + bal

        rows = []
        total_pnl = 0.0
        for ccy, amt in exposures.items():
            rate = await get_latest_rate(ccy, base_ccy)
            if rate is None:
                rows.append({"currency": ccy, "amount": round(amt, 2), "rate": None,
                             "base_value": None, "pnl": 0, "note": "No FX rate"})
                continue
            base_value = amt * rate
            prev = await db.revaluations.find_one(
                {"base_currency": base_ccy, "currency": ccy}, sort=[("as_of", -1)]
            )
            prev_base = prev["base_value"] if prev else amt * rate
            pnl = round(base_value - prev_base, 2)
            total_pnl += pnl
            rows.append({"currency": ccy, "amount": round(amt, 2), "rate": rate,
                         "base_value": round(base_value, 2), "pnl": pnl})
            await db.revaluations.insert_one({
                "id": new_id(), "base_currency": base_ccy, "currency": ccy,
                "amount": amt, "rate": rate, "base_value": base_value,
                "pnl": pnl, "as_of": as_of, "created_at": iso(now_utc()),
            })
            if abs(pnl) > 0.005:
                await post_transaction({
                    "txn_type": "mtm_revaluation",
                    "amount": pnl,
                    "currency": base_ccy,
                    "value_date": as_of,
                    "reference": f"MTM-{as_of}-{ccy}",
                    "description": f"MTM revaluation of {ccy} exposure to {base_ccy}",
                    "instrument_type": "other",
                    "instrument_id": None,
                    "direction_sign": 0,
                })
        return {"base_currency": base_ccy, "as_of": as_of, "rows": rows, "total_pnl": round(total_pnl, 2)}

    @api.get("/revaluation/history")
    async def revaluation_history(_: dict = Depends(get_current_user)):
        return await db.revaluations.find({}, {"_id": 0}).sort("as_of", -1).limit(500).to_list(500)

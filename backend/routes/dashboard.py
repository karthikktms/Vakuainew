"""Treasury Dashboard — single aggregated KPI endpoint.

Endpoint:
- GET /api/dashboard?base_currency=USD

Wired in via ``register(api, db, get_current_user, *, get_latest_rate,
compute_accrued_interest, collect_active_collateral)``.

The endpoint sums four cross-currency aggregations (fixed deposits, loan
balances, cash, collateral) into a single base currency. The shared shape —
*"convert each row, keep a running total, track whether every conversion
succeeded"* — is factored into ``_sum_to_base`` so the route handler reads
as a flat narrative instead of four nested-branch loops.
"""
from typing import Any, Awaitable, Callable, Iterable, Optional

from fastapi import APIRouter, Depends


# Type alias kept short so signatures don't wrap.
ToBaseFn = Callable[[float, str], Awaitable[Optional[float]]]


async def _sum_to_base(
    rows: Iterable[Any],
    amount_of: Callable[[Any], float],
    ccy_of: Callable[[Any], str],
    to_base: ToBaseFn,
) -> tuple[float, bool]:
    """Sum ``rows`` after converting each to the base currency.

    Returns ``(total, all_known)``. ``all_known`` is ``False`` as soon as one
    row has no FX rate — callers surface that as a ``null`` KPI so the UI can
    show "—" instead of a misleading partial total.
    """
    total = 0.0
    all_known = True
    for r in rows:
        v = await to_base(amount_of(r), ccy_of(r))
        if v is None:
            all_known = False
        else:
            total += v
    return total, all_known


def _round_or_none(value: float, known: bool) -> Optional[float]:
    return round(value, 2) if known else None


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

        # ── Fixed deposits ─────────────────────────────────────────────────
        total_fd, total_fd_known = await _sum_to_base(
            fds, lambda fd: fd["principal"], lambda fd: fd["currency"], to_base)
        # Accrued interest is best-effort: we don't blank the KPI when a rate
        # is missing because the value is informational rather than positional.
        total_accrued = 0.0
        for fd in fds:
            acc = await compute_accrued_interest(fd["start_date"], fd["principal"], fd["interest_rate"])
            vb = await to_base(acc, fd["currency"])
            if vb is not None:
                total_accrued += vb

        # ── Loan outstanding balances ──────────────────────────────────────
        loan_ids = [ln["id"] for ln in loans]
        all_loan_repays = await db.transactions.find(
            {"instrument_id": {"$in": loan_ids}, "txn_type": "principal_repayment"}, {"_id": 0}
        ).to_list(50000)
        repaid_by_loan: dict[str, float] = {}
        for t in all_loan_repays:
            repaid_by_loan[t["instrument_id"]] = repaid_by_loan.get(t["instrument_id"], 0.0) + t["amount"]

        def _loan_outstanding(ln: dict) -> float:
            return ln["principal"] - repaid_by_loan.get(ln["id"], 0.0)

        total_loan, total_loan_known = await _sum_to_base(
            loans, _loan_outstanding, lambda ln: ln["currency"], to_base)

        # ── Cash positions ─────────────────────────────────────────────────
        acct_ids = [a["id"] for a in accts]
        all_acct_txns = await db.transactions.find(
            {"bank_account_id": {"$in": acct_ids}}, {"_id": 0}
        ).to_list(100000)
        sign_by_account: dict[str, float] = {}
        for t in all_acct_txns:
            sign_by_account[t["bank_account_id"]] = sign_by_account.get(t["bank_account_id"], 0.0) + t.get("direction_sign", 0)

        cash_by_ccy: dict[str, float] = {}

        def _account_balance(a: dict) -> float:
            bal = a.get("opening_balance", 0.0) + sign_by_account.get(a["id"], 0.0)
            cash_by_ccy[a["currency"]] = cash_by_ccy.get(a["currency"], 0) + bal
            return bal

        total_cash, total_cash_known = await _sum_to_base(
            accts, _account_balance, lambda a: a["currency"], to_base)

        # ── MTM P&L (last 20 revaluations) ─────────────────────────────────
        last_revals = await db.revaluations.find(
            {"base_currency": base}, {"_id": 0}
        ).sort("as_of", -1).limit(50).to_list(50)
        mtm_pnl = sum(r["pnl"] for r in last_revals[:20]) if last_revals else 0.0

        # ── Active collateral ──────────────────────────────────────────────
        collateral = await collect_active_collateral()
        collateral_locked, collateral_locked_known = await _sum_to_base(
            collateral, lambda c: c["amount"], lambda c: c["currency"], to_base)

        recent_txns = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)

        return {
            "base_currency": base,
            "kpis": {
                "total_fd":           _round_or_none(total_fd, total_fd_known),
                "total_loan":         _round_or_none(total_loan, total_loan_known),
                "total_cash":         _round_or_none(total_cash, total_cash_known),
                "accrued_interest":   round(total_accrued, 2),
                "mtm_pnl":            round(mtm_pnl, 2),
                "collateral_locked":  _round_or_none(collateral_locked, collateral_locked_known),
            },
            "cash_by_currency": [{"currency": k, "amount": round(v, 2)} for k, v in cash_by_ccy.items()],
            "recent_transactions": recent_txns,
        }

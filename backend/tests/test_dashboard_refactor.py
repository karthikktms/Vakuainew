"""Unit + smoke tests for the dashboard refactor.

The route's per-KPI summation logic is factored into ``_sum_to_base``. These
tests exercise it directly (no FastAPI, no Mongo) plus a single live smoke
test against the running endpoint to confirm the response shape didn't
regress.
"""
import asyncio
import os

import requests

from routes.dashboard import _sum_to_base, _round_or_none


# ---------------------------- pure helpers ----------------------------------

def test_round_or_none_known():
    assert _round_or_none(1.2345, True) == 1.23


def test_round_or_none_unknown_returns_none():
    """Missing-FX-rate KPIs surface as ``null`` so the UI shows '—' instead
    of a misleading partial total."""
    assert _round_or_none(999.0, False) is None


# ---------------------------- _sum_to_base ----------------------------------

def _run(coro):
    return asyncio.run(coro)


def test_sum_to_base_all_known():
    rows = [
        {"amount": 100, "ccy": "USD"},
        {"amount": 200, "ccy": "USD"},
        {"amount": 50,  "ccy": "EUR"},
    ]
    async def to_base(amt, ccy):
        return amt * (1.0 if ccy == "USD" else 1.1)
    total, known = _run(_sum_to_base(
        rows, lambda r: r["amount"], lambda r: r["ccy"], to_base))
    assert total == 100 + 200 + 50 * 1.1
    assert known is True


def test_sum_to_base_one_missing_rate_marks_unknown():
    """A single ``None`` from ``to_base`` flips ``all_known`` to False, but
    the running total still accumulates the rows that did have rates."""
    rows = [
        {"amount": 100, "ccy": "USD"},
        {"amount": 50,  "ccy": "ZZZ"},   # no rate
        {"amount": 200, "ccy": "USD"},
    ]
    async def to_base(amt, ccy):
        return None if ccy == "ZZZ" else amt
    total, known = _run(_sum_to_base(
        rows, lambda r: r["amount"], lambda r: r["ccy"], to_base))
    assert total == 300
    assert known is False


def test_sum_to_base_empty_rows_is_known_zero():
    async def to_base(_a, _c):  # pragma: no cover — never called
        return 1.0
    total, known = _run(_sum_to_base([], lambda r: r["a"], lambda r: r["c"], to_base))
    assert total == 0.0
    assert known is True


def test_sum_to_base_supports_callable_amount_of():
    """The route uses lambdas like ``ln.principal - repaid`` as ``amount_of``;
    confirm that any callable shape works."""
    repaid = {"L1": 30}
    rows = [{"id": "L1", "principal": 100, "ccy": "USD"}]
    async def to_base(amt, ccy):
        return amt
    total, _ = _run(_sum_to_base(
        rows,
        lambda r: r["principal"] - repaid.get(r["id"], 0),
        lambda r: r["ccy"], to_base))
    assert total == 70


# ---------------------------- live smoke test -------------------------------

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"


def test_dashboard_endpoint_shape_preserved():
    """One end-to-end call against the running backend confirms the refactor
    didn't change the response contract the frontend depends on."""
    token = requests.post(f"{BASE}/auth/login",
                           json={"email": "admin@digitrans.partners",
                                  "password": "admin123"}).json()["token"]
    r = requests.get(f"{BASE}/dashboard?base_currency=USD",
                      headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["base_currency"] == "USD"
    assert set(body.keys()) >= {"base_currency", "kpis", "cash_by_currency", "recent_transactions"}
    assert set(body["kpis"].keys()) == {
        "total_fd", "total_loan", "total_cash",
        "accrued_interest", "mtm_pnl", "collateral_locked",
    }
    # Each KPI is either a number or None (the contract _round_or_none enforces).
    for k, v in body["kpis"].items():
        assert v is None or isinstance(v, (int, float)), f"{k} has unexpected type {type(v)}"

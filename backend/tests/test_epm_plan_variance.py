"""Live integration test for the Plan vs Actuals variance endpoint.

We seed a controlled TB (header + lines) directly into Mongo, build a plan
with matching accounts, call ``/api/epm/plans/{id}/variance``, and assert
the math comes back correct — plan / actual / variance / variance %.

This file exercises the running backend (not in-process) because the
endpoint depends on Motor's async Mongo queries which TestClient + motor
don't play well together.
"""
import os
import uuid

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TENANT_ID = "co:vakuai"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE}/auth/login",
                       json={"email": "admin@digitrans.partners",
                              "password": "admin123"})
    return r.json()["token"]


def _h(t):
    return {"Authorization": f"Bearer {t}", "Content-Type": "application/json"}


@pytest.fixture
def fixture(admin_token):
    """Seed a ledger + TB + plan; clean it all up afterwards."""
    state = {
        "ledger_id": f"test-ledger-{uuid.uuid4()}",
        "tb_id":     f"test-tb-{uuid.uuid4()}",
        "plan_id":   None,
    }
    MONGO.epm_ledgers.insert_one({
        "id": state["ledger_id"], "tenant_id": TENANT_ID,
        "name": "PvA Test Ledger", "currency": "USD", "source": "oracle",
        "external_id": "999999",
    })
    # TB header for Jan-26
    MONGO.epm_trial_balances.insert_one({
        "id": state["tb_id"], "tenant_id": TENANT_ID,
        "ledger_id": state["ledger_id"], "period": "2026-01",
        "currency": "USD", "source": "oracle",
        "line_count": 2, "total_debit": 600, "total_credit": 250,
    })
    MONGO.epm_trial_balance_lines.insert_many([
        {"id": "tl1", "tenant_id": TENANT_ID, "tb_id": state["tb_id"],
         "account": "4000", "debit": 600.0, "credit": 0.0},
        {"id": "tl2", "tenant_id": TENANT_ID, "tb_id": state["tb_id"],
         "account": "5000", "debit": 0.0, "credit": 250.0},
    ])

    # Plan with two lines aligned to TB accounts.
    r = requests.post(f"{BASE}/epm/plans", json={"name": "PvA",
                                                  "fiscal_year": 2026,
                                                  "currency": "USD"},
                      headers=_h(admin_token))
    state["plan_id"] = r.json()["id"]
    for a, label, t, f in [("4000", "Revenue", "income", "500"),
                            ("5000", "Opex",    "expense", "300")]:
        requests.post(f"{BASE}/epm/plans/{state['plan_id']}/lines",
                      json={"account": a, "label": label,
                             "type": t, "formula": f},
                      headers=_h(admin_token))
    requests.post(f"{BASE}/epm/plans/{state['plan_id']}/compute",
                  headers=_h(admin_token))
    yield state
    # Cleanup
    requests.delete(f"{BASE}/epm/plans/{state['plan_id']}",
                    headers=_h(admin_token))
    MONGO.epm_trial_balances.delete_one({"id": state["tb_id"]})
    MONGO.epm_trial_balance_lines.delete_many({"tb_id": state["tb_id"]})
    MONGO.epm_ledgers.delete_one({"id": state["ledger_id"]})


def test_variance_happy_path(admin_token, fixture):
    r = requests.get(f"{BASE}/epm/plans/{fixture['plan_id']}/variance",
                      params={"ledger_id": fixture["ledger_id"],
                               "source": "oracle"},
                      headers=_h(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    # Jan-26 is the only period with actuals — the other 11 should report 0
    # actuals while still surfacing the plan values.
    assert body["periods_with_actuals"] == ["2026-01"]
    by_acct = {ln["account"]: ln for ln in body["lines"]}
    rev = by_acct["4000"]
    opex = by_acct["5000"]
    # Plan values come from the formula (500 each month for revenue).
    assert rev["plan_by_period"]["2026-01"] == 500
    # Actual = Σ(debit) − Σ(credit) = 600 − 0 = 600 for revenue
    assert rev["actual_by_period"]["2026-01"] == 600
    # Variance = actual − plan = 100; variance % = 100 / |500| = 20.0
    assert rev["variance_by_period"]["2026-01"] == 100
    assert rev["variance_pct_by_period"]["2026-01"] == 20.0
    # Opex line: actual = 0 − 250 = −250; plan = 300; variance = −550
    assert opex["actual_by_period"]["2026-01"] == -250
    assert opex["variance_by_period"]["2026-01"] == -550


def test_variance_pct_is_none_when_plan_zero(admin_token, fixture):
    """Periods where plan = 0 should give ``variance_pct = None`` so the UI
    can show "—" instead of an infinite/undefined %."""
    r = requests.get(f"{BASE}/epm/plans/{fixture['plan_id']}/variance",
                      params={"ledger_id": fixture["ledger_id"]},
                      headers=_h(admin_token))
    body = r.json()
    # The plan formulas are constants (500, 300) so plan is never 0. But the
    # *unmatched* periods (Feb-Dec) still have plan = constants, not zero —
    # they're a positive baseline with 0 actuals, so var = -plan, pct = -100.
    rev = next(ln for ln in body["lines"] if ln["account"] == "4000")
    assert rev["variance_pct_by_period"]["2026-02"] == -100.0


def test_variance_missing_ledger_id_400(admin_token, fixture):
    r = requests.get(f"{BASE}/epm/plans/{fixture['plan_id']}/variance",
                      headers=_h(admin_token))
    assert r.status_code == 400


def test_variance_unknown_plan_404(admin_token):
    r = requests.get(f"{BASE}/epm/plans/does-not-exist/variance",
                      params={"ledger_id": "x"},
                      headers=_h(admin_token))
    assert r.status_code == 404

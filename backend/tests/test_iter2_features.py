"""Iteration 2 tests: roles, approvals, repayment, maturity."""
import os, uuid, time
import pytest, requests
from datetime import datetime, timezone, timedelta

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
ADMIN = {"email": "admin@digitrans.partners", "password": "admin123"}

def _login(email, password):
    r = requests.post(f"{BASE}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["token"]

def _hdr(tok): return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}

@pytest.fixture(scope="module")
def admin_tok():
    return _login(**ADMIN)

@pytest.fixture(scope="module")
def maker_tok(admin_tok):
    email = f"TEST_maker_{uuid.uuid4().hex[:6]}@treasury.com"
    r = requests.post(f"{BASE}/auth/register", json={"email": email, "password": "maker123", "name": "M"})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    # promote to maker
    r2 = requests.post(f"{BASE}/users/role", json={"email": email, "role": "maker"}, headers=_hdr(admin_tok))
    assert r2.status_code == 200, r2.text
    # re-login to ensure fresh state (token still has only sub/email; role is fetched on /auth/me)
    return {"tok": tok, "email": email}

@pytest.fixture(scope="module")
def checker_tok(admin_tok):
    email = f"TEST_checker_{uuid.uuid4().hex[:6]}@treasury.com"
    r = requests.post(f"{BASE}/auth/register", json={"email": email, "password": "chk123", "name": "C"})
    assert r.status_code == 200
    tok = r.json()["token"]
    r2 = requests.post(f"{BASE}/users/role", json={"email": email, "role": "checker"}, headers=_hdr(admin_tok))
    assert r2.status_code == 200
    return {"tok": tok, "email": email}

# ---- Roles ----
def test_list_users_admin_only(admin_tok, maker_tok):
    r = requests.get(f"{BASE}/users", headers=_hdr(admin_tok))
    assert r.status_code == 200
    assert isinstance(r.json(), list)

    r2 = requests.get(f"{BASE}/users", headers=_hdr(maker_tok["tok"]))
    assert r2.status_code == 403

def test_role_update_non_admin_forbidden(maker_tok):
    r = requests.post(f"{BASE}/users/role", json={"email": "x@y.com", "role": "checker"},
                     headers=_hdr(maker_tok["tok"]))
    assert r.status_code == 403

# ---- Maker workflow ----
def test_maker_fd_creates_pending_txn(maker_tok):
    fd = {"counterparty": "TEST_MakerFD", "principal": 1000, "currency": "USD",
          "interest_rate": 5, "start_date": "2024-01-01", "maturity_date": "2024-06-01"}
    r = requests.post(f"{BASE}/fixed-deposits", json=fd, headers=_hdr(maker_tok["tok"]))
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    # find the auto-posted txn
    rt = requests.get(f"{BASE}/transactions?instrument_id={fid}", headers=_hdr(maker_tok["tok"]))
    assert rt.status_code == 200
    txns = rt.json()
    assert len(txns) >= 1
    assert txns[0]["status"] == "pending"
    assert txns[0]["created_by"] == maker_tok["email"].lower()

def test_admin_fd_creates_approved_txn(admin_tok):
    fd = {"counterparty": "TEST_AdminFD", "principal": 500, "currency": "USD",
          "interest_rate": 4, "start_date": "2024-01-01", "maturity_date": "2024-06-01"}
    r = requests.post(f"{BASE}/fixed-deposits", json=fd, headers=_hdr(admin_tok))
    assert r.status_code == 200
    fid = r.json()["id"]
    rt = requests.get(f"{BASE}/transactions?instrument_id={fid}", headers=_hdr(admin_tok))
    assert rt.json()[0]["status"] == "approved"

# ---- Approvals queue ----
def test_approvals_flow(admin_tok, maker_tok, checker_tok):
    # maker creates a loan -> pending
    ln = {"counterparty": "TEST_AppLn", "principal": 2000, "currency": "USD",
          "interest_rate": 6, "start_date": "2024-01-01", "maturity_date": "2025-01-01",
          "direction": "borrowed"}
    r = requests.post(f"{BASE}/loans", json=ln, headers=_hdr(maker_tok["tok"]))
    lid = r.json()["id"]

    rq = requests.get(f"{BASE}/approvals", headers=_hdr(admin_tok))
    assert rq.status_code == 200
    body = rq.json()
    assert body["count"] >= 1
    target = next((t for t in body["transactions"] if t["instrument_id"] == lid), None)
    assert target is not None

    # maker cannot approve
    rm = requests.post(f"{BASE}/approvals/{target['id']}/approve", headers=_hdr(maker_tok["tok"]))
    assert rm.status_code == 403

    # checker approves
    rc = requests.post(f"{BASE}/approvals/{target['id']}/approve", headers=_hdr(checker_tok["tok"]))
    assert rc.status_code == 200

    # create another pending and reject it
    r2 = requests.post(f"{BASE}/loans", json=ln, headers=_hdr(maker_tok["tok"]))
    lid2 = r2.json()["id"]
    rq2 = requests.get(f"{BASE}/approvals", headers=_hdr(admin_tok))
    target2 = next(t for t in rq2.json()["transactions"] if t["instrument_id"] == lid2)
    rj = requests.post(f"{BASE}/approvals/{target2['id']}/reject", headers=_hdr(checker_tok["tok"]))
    assert rj.status_code == 200

    # filter: rejected txns excluded from /transactions
    rl = requests.get(f"{BASE}/transactions", headers=_hdr(admin_tok))
    ids = [t["id"] for t in rl.json()]
    assert target2["id"] not in ids
    # pending kept? create yet another
    r3 = requests.post(f"{BASE}/loans", json=ln, headers=_hdr(maker_tok["tok"]))
    lid3 = r3.json()["id"]
    rl3 = requests.get(f"{BASE}/transactions?instrument_id={lid3}", headers=_hdr(admin_tok))
    assert rl3.json()[0]["status"] == "pending"

# ---- Loan Repayment ----
def test_loan_repay_reduces_outstanding(admin_tok):
    ln = {"counterparty": "TEST_Repay", "principal": 1000, "currency": "USD",
          "interest_rate": 5, "start_date": "2024-01-01", "maturity_date": "2025-01-01",
          "direction": "borrowed"}
    r = requests.post(f"{BASE}/loans", json=ln, headers=_hdr(admin_tok))
    lid = r.json()["id"]
    rp = requests.post(f"{BASE}/loans/{lid}/repay",
                      json={"amount": 300, "interest_amount": 25, "value_date": "2024-06-01"},
                      headers=_hdr(admin_tok))
    assert rp.status_code == 200, rp.text
    txns = rp.json()["transactions"]
    assert len(txns) == 2
    types = sorted(t["txn_type"] for t in txns)
    assert types == ["interest_payment", "principal_repayment"]
    # direction_sign for borrowed repayment must be negative (cash out)
    pr = next(t for t in txns if t["txn_type"] == "principal_repayment")
    assert pr["direction_sign"] == -300
    # outstanding reduced
    rl = requests.get(f"{BASE}/loans", headers=_hdr(admin_tok))
    rec = next(l for l in rl.json() if l["id"] == lid)
    assert rec["outstanding"] == 700

# ---- Maturity ----
def test_maturity_run_and_idempotent(admin_tok):
    # FD that matured yesterday
    yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
    fd = {"counterparty": "TEST_MatFD", "principal": 800, "currency": "USD",
          "interest_rate": 6, "start_date": "2023-01-01", "maturity_date": yesterday}
    r = requests.post(f"{BASE}/fixed-deposits", json=fd, headers=_hdr(admin_tok))
    assert r.status_code == 200
    # loan matured yesterday
    ln = {"counterparty": "TEST_MatLn", "principal": 400, "currency": "USD",
          "interest_rate": 5, "start_date": "2023-01-01", "maturity_date": yesterday,
          "direction": "borrowed"}
    r2 = requests.post(f"{BASE}/loans", json=ln, headers=_hdr(admin_tok))
    assert r2.status_code == 200

    run1 = requests.post(f"{BASE}/maturity/run", headers=_hdr(admin_tok))
    assert run1.status_code == 200, run1.text
    posted1 = run1.json()["posted"]
    assert posted1 >= 2

    # idempotent
    run2 = requests.post(f"{BASE}/maturity/run", headers=_hdr(admin_tok))
    assert run2.status_code == 200
    assert run2.json()["posted"] == 0

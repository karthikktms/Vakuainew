"""Treasury backend API tests."""
import os
import io
import time
import pytest
import requests
from datetime import datetime, timezone, timedelta

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://repo-loader-54.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASSWORD = "admin123"


@pytest.fixture(scope="session")
def token():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    data = r.json()
    assert "token" in data and "user" in data
    assert data["user"]["email"] == ADMIN_EMAIL
    return data["token"]


@pytest.fixture(scope="session")
def client(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return s


def test_auth_me(client):
    r = client.get(f"{API}/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == ADMIN_EMAIL


def test_auth_register_dup_or_new(client):
    email = f"TEST_user_{int(time.time())}@example.com"
    r = requests.post(f"{API}/auth/register", json={"email": email, "password": "pass1234", "name": "T"}, timeout=30)
    assert r.status_code == 200
    # Backend normalises emails to lowercase, so compare case-insensitively.
    assert r.json()["user"]["email"].lower() == email.lower()


def test_currencies(client):
    r = client.get(f"{API}/currencies")
    assert r.status_code == 200
    codes = [c["code"] for c in r.json()]
    for code in ["USD", "EUR", "GBP", "AED", "INR"]:
        assert code in codes


def test_fx_rates_list_and_create(client):
    r = client.get(f"{API}/fx-rates")
    assert r.status_code == 200
    assert isinstance(r.json(), list) and len(r.json()) > 0
    r2 = client.post(f"{API}/fx-rates", json={"base": "USD", "quote": "EUR", "rate": 0.93, "source": "manual"})
    assert r2.status_code == 200
    assert r2.json()["rate"] == 0.93


def test_bloomberg_unconfigured(client):
    r = client.post(f"{API}/fx-rates/sync-bloomberg")
    assert r.status_code == 200
    assert r.json()["status"] == "unconfigured"


@pytest.fixture(scope="session")
def bank_account(client):
    r = client.post(f"{API}/bank-accounts", json={
        "name": "TEST_USD_Acct", "bank_name": "TestBank", "account_number": "TEST123",
        "currency": "USD", "opening_balance": 100000.0
    })
    assert r.status_code == 200
    acct = r.json()
    assert acct["currency"] == "USD"
    yield acct
    client.delete(f"{API}/bank-accounts/{acct['id']}")


def test_bank_accounts_list(client, bank_account):
    r = client.get(f"{API}/bank-accounts")
    assert r.status_code == 200
    ids = [a["id"] for a in r.json()]
    assert bank_account["id"] in ids
    a = next(x for x in r.json() if x["id"] == bank_account["id"])
    assert "current_balance" in a


@pytest.fixture(scope="session")
def fd(client, bank_account):
    today = datetime.now(timezone.utc).date()
    mat = today + timedelta(days=365)
    r = client.post(f"{API}/fixed-deposits", json={
        "counterparty": "TEST_FDBank", "principal": 100000, "currency": "USD",
        "interest_rate": 5.0, "start_date": today.isoformat(), "maturity_date": mat.isoformat(),
        "bank_account_id": bank_account["id"]
    })
    assert r.status_code == 200
    return r.json()


def test_fd_list_and_accrue(client, fd):
    r = client.get(f"{API}/fixed-deposits")
    assert r.status_code == 200
    found = next((x for x in r.json() if x["id"] == fd["id"]), None)
    assert found is not None
    assert "accrued_interest" in found and "status" in found
    # txn auto-posted
    tr = client.get(f"{API}/transactions", params={"instrument_type": "fd", "instrument_id": fd["id"]})
    assert tr.status_code == 200
    assert any(t["txn_type"] == "principal_disbursement" for t in tr.json())
    # accrue
    ar = client.post(f"{API}/fixed-deposits/{fd['id']}/accrue")
    assert ar.status_code == 200


@pytest.fixture(scope="session")
def loan(client):
    today = datetime.now(timezone.utc).date()
    r = client.post(f"{API}/loans", json={
        "counterparty": "TEST_LoanCo", "principal": 50000, "currency": "USD",
        "interest_rate": 7.0, "start_date": today.isoformat(),
        "maturity_date": (today + timedelta(days=180)).isoformat(), "direction": "borrowed"
    })
    assert r.status_code == 200
    return r.json()


def test_loan_list_and_accrue(client, loan):
    r = client.get(f"{API}/loans")
    assert r.status_code == 200
    found = next((x for x in r.json() if x["id"] == loan["id"]), None)
    assert found and "outstanding" in found
    ar = client.post(f"{API}/loans/{loan['id']}/accrue")
    assert ar.status_code == 200


def test_fx_deal(client):
    today = datetime.now(timezone.utc).date().isoformat()
    r = client.post(f"{API}/fx-deals", json={
        "deal_date": today, "buy_currency": "EUR", "buy_amount": 10000,
        "sell_currency": "USD", "sell_amount": 10800
    })
    assert r.status_code == 200
    assert r.json()["buy_currency"] == "EUR"


def test_revaluation(client, fd, loan):
    r = client.post(f"{API}/revaluation/run", json={"base_currency": "USD"})
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data and "total_pnl" in data
    assert data["base_currency"] == "USD"


def test_transactions_list_and_filter(client, fd):
    r = client.get(f"{API}/transactions")
    assert r.status_code == 200
    assert len(r.json()) > 0
    r2 = client.get(f"{API}/transactions", params={"instrument_type": "fd"})
    assert r2.status_code == 200
    assert all(t["instrument_type"] == "fd" for t in r2.json())


def test_csv_upload_and_list(client, bank_account):
    csv_data = "date,description,reference,amount\n2026-06-10,Test credit,REF1,1000.00\n2026-06-11,Test debit,REF2,-500.00\n"
    files = {"file": ("test.csv", io.BytesIO(csv_data.encode()), "text/csv")}
    # Use raw request without JSON content-type for multipart
    r = requests.post(
        f"{API}/bank-statements/upload-csv",
        params={"bank_account_id": bank_account["id"]},
        files=files,
        headers={"Authorization": client.headers["Authorization"]},
        timeout=30,
    )
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 2
    lr = client.get(f"{API}/bank-statements", params={"bank_account_id": bank_account["id"]})
    assert lr.status_code == 200
    assert len(lr.json()) >= 2


def test_lean_unconfigured(client, bank_account):
    r = client.post(f"{API}/bank-statements/sync-lean", json={"bank_account_id": bank_account["id"]})
    assert r.status_code == 200
    assert r.json()["status"] == "unconfigured"


def test_reconciliation_suggestions(client, bank_account):
    r = client.get(f"{API}/reconciliation/suggestions", params={"bank_account_id": bank_account["id"]})
    assert r.status_code == 200
    assert "suggestions" in r.json()


def test_dashboard(client):
    r = client.get(f"{API}/dashboard", params={"base_currency": "USD"})
    assert r.status_code == 200
    d = r.json()
    assert "kpis" in d and "cash_by_currency" in d and "recent_transactions" in d
    for k in ("total_fd", "total_loan", "total_cash", "accrued_interest", "mtm_pnl"):
        assert k in d["kpis"]


def test_reconciliation_match_unmatch(client, bank_account):
    # Create FD-like bank credit transaction matched to a CSV line
    today = datetime.now(timezone.utc).date().isoformat()
    txr = client.post(f"{API}/transactions", json={
        "txn_type": "bank_credit", "amount": 777.0, "currency": "USD",
        "value_date": today, "bank_account_id": bank_account["id"],
        "instrument_type": "bank"
    })
    assert txr.status_code == 200
    txn_id = txr.json()["id"]
    csv_data = f"date,description,reference,amount\n{today},Match candidate,M1,777.00\n"
    files = {"file": ("m.csv", io.BytesIO(csv_data.encode()), "text/csv")}
    r = requests.post(
        f"{API}/bank-statements/upload-csv",
        params={"bank_account_id": bank_account["id"]},
        files=files,
        headers={"Authorization": client.headers["Authorization"]},
        timeout=30,
    )
    assert r.status_code == 200
    lines = client.get(f"{API}/bank-statements", params={"bank_account_id": bank_account["id"]}).json()
    line = next(x for x in lines if x["reference"] == "M1")
    m = client.post(f"{API}/reconciliation/match", json={"bank_line_id": line["id"], "transaction_id": txn_id})
    assert m.status_code == 200
    u = client.post(f"{API}/reconciliation/unmatch", json={"bank_line_id": line["id"], "transaction_id": txn_id})
    assert u.status_code == 200

# Schedule III — Comparative (PY) / Movement (prior month) columns, Opening Balance TB tag,
# Schedule-III create-ledger API contract, and Ledger Consolidation (same + different currency).
# Creates TEST_ ledgers/TBs only and deletes them by id at the end. Seeded ind_as data is read-only.
import io
import os

import pytest
import requests
from openpyxl import load_workbook

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
SEED_LEDGER = "Mashreq MGN India PRL"
CASH, CAPITAL = "110020121", "201010001"  # ind_as: cash_and_cash_equivalents / equity_share_capital
REV, EXP = "465010560", "380202201"        # ind_as: revenue_from_operations / other_expenses


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{BASE}/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"})
    if r.status_code != 200:
        pytest.skip("login failed")
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def seed(h):
    d = requests.get(f"{BASE}/epm/trial-balances", headers=h).json()
    return {t["period"]: t["id"] for t in d if t.get("ledger_name") == SEED_LEDGER}


def _upload(h, ledger_id, period, cash, rev=0, exp=0, tb_type=None):
    cap = cash + exp - rev
    csv = f"account,account_name,debit,credit\n{CASH},Cash,{cash},0\n{CAPITAL},Capital,0,{cap}\n"
    if rev:
        csv += f"{REV},Revenue,0,{rev}\n"
    if exp:
        csv += f"{EXP},Expense,{exp},0\n"
    data = {"ledger_id": ledger_id, "period": period}
    if tb_type:
        data["tb_type"] = tb_type
    return requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h, data=data,
                         files={"file": ("tb.csv", csv.encode(), "text/csv")})


@pytest.fixture(scope="module")
def state(h):
    ledgers = requests.get(f"{BASE}/epm/ledgers", headers=h).json()
    coa = next(l for l in ledgers if l["name"] == SEED_LEDGER)["coa_id"]
    st = {"ledgers": [], "tbs": []}
    for nm, cur in (("TEST_S3_A", "INR"), ("TEST_S3_B", "AED"), ("TEST_S3_C", "INR")):
        r = requests.post(f"{BASE}/epm/ledgers", headers=h, json={"name": nm, "currency": cur, "coa_id": coa})
        assert r.status_code == 200, r.text
        st[nm] = r.json()["id"]
        st["ledgers"].append(st[nm])
    for lid, p, cash, rev, exp in ((st["TEST_S3_A"], "2029-06", 500, 0, 0), (st["TEST_S3_A"], "2030-05", 800, 100, 40),
                                   (st["TEST_S3_A"], "2030-06", 1000, 300, 100), (st["TEST_S3_B"], "2030-06", 10, 4, 2),
                                   (st["TEST_S3_C"], "2030-06", 50, 0, 0)):
        r = _upload(h, lid, p, cash, rev, exp)
        assert r.status_code == 200, r.text
        st[(lid, p)] = r.json()["id"]
        st["tbs"].append(r.json()["id"])
    yield st
    for t in st["tbs"]:
        requests.delete(f"{BASE}/epm/trial-balances/{t}", headers=h)
    for l in st["ledgers"]:
        requests.delete(f"{BASE}/epm/ledgers/{l}", headers=h)


def _row(d, key):
    for s in d["sections"]:
        for r in s["rows"]:
            if r["key"] == key:
                return r
    raise AssertionError(key)


# --- Comparative / Movement on seeded ind_as data
def test_seed_sep_movement_present_comparative_null(h, seed):
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": seed["2026-09"], "format_type": "ind_as"}).json()
    assert d["comparative_tb"] is None
    assert d["movement_tb"]["period"] == "2026-08"
    rows = [r for s in d["sections"] for r in s["rows"]]
    assert all(r["comparative"] is None for r in rows)
    assert sum(1 for r in rows if r["movement"]) >= 3
    assert all(isinstance(g, dict) and {"label", "amount", "comparative", "movement"} <= set(g) for g in d["grand_totals"])
    assert _row(d, "equity_share_capital")["schedule_label"].startswith("Schedule 1")


def test_seed_apr_no_movement(h, seed):
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": seed["2026-04"], "format_type": "ind_as"}).json()
    assert d["movement_tb"] is None and d["comparative_tb"] is None
    assert all(r["movement"] is None and r["comparative"] is None for s in d["sections"] for r in s["rows"])


def test_seed_pl_multi_period_null_cols(h, seed):
    d = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                      json={"tb_ids": [seed["2026-04"], seed["2026-09"]], "format_type": "ind_as"}).json()
    assert all(g["comparative"] is None and g["movement"] is None for g in d["grand_totals"])


def test_seed_schedule_detail_comparative_null(h, seed):
    scheds = requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type=ind_as", headers=h).json()
    d = requests.post(f"{BASE}/epbcs/fin-reports/schedule-detail", headers=h,
                      json={"schedule_key": scheds[0]["key"], "closing_tb_id": seed["2026-09"], "format_type": "ind_as"})
    assert d.status_code == 200
    assert d.json()["comparative_tb"] is None


def test_seed_bs_export_valid_xlsx(h, seed):
    r = requests.get(f"{BASE}/epbcs/fin-reports/balance-sheet/export?tb_id={seed['2026-09']}&format_type=ind_as", headers=h)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    text = " ".join(str(c) for row in ws.iter_rows(values_only=True) for c in row if c is not None)
    assert "Movement" in text and "Schedule" in text


# --- Comparative/Movement math on a TEST ledger with PY + prior-month siblings
def test_comparative_and_movement_math(h, state):
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": state[(state["TEST_S3_A"], "2030-06")], "format_type": "ind_as"}).json()
    cash = _row(d, "cash_and_cash_equivalents")
    assert cash["amount"] == 1000 and cash["comparative"] == 500 and cash["movement"] == 200
    assert d["comparative_tb"]["period"] == "2029-06" and d["movement_tb"]["period"] == "2030-05"


def test_pl_movement_math(h, state):
    d = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                      json={"tb_ids": [state[(state["TEST_S3_A"], "2030-06")]], "format_type": "ind_as"}).json()
    rev = _row(d, "revenue_from_operations")
    assert rev["amount"] == 300 and rev["movement"] == 200


def test_bs_export_with_comparative(h, state):
    r = requests.get(f"{BASE}/epbcs/fin-reports/balance-sheet/export?tb_id={state[(state['TEST_S3_A'], '2030-06')]}&format_type=ind_as", headers=h)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    text = " ".join(str(c) for row in ws.iter_rows(values_only=True) for c in row if c is not None)
    assert "Comparative" in text and "Movement" in text


# --- Opening balance tag
def test_opening_balance_upload_tag(h, state):
    r = _upload(h, state["TEST_S3_C"], "2030-05", 20, tb_type="opening_balance")
    assert r.status_code == 200
    state["tbs"].append(r.json()["id"])
    assert r.json()["tb_type"] == "opening_balance"
    listed = [t for t in requests.get(f"{BASE}/epm/trial-balances", headers=h).json() if t["id"] == r.json()["id"]]
    assert listed and listed[0]["tb_type"] == "opening_balance"
    # Next month's movement should resolve against the opening-balance TB
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": state[(state["TEST_S3_C"], "2030-06")], "format_type": "ind_as"}).json()
    assert _row(d, "cash_and_cash_equivalents")["movement"] == 30


def test_invalid_tb_type_400(h, state):
    assert _upload(h, state["TEST_S3_C"], "2030-07", 1, tb_type="bogus").status_code == 400


# --- Create-ledger contract used by the Schedule III mini-form (no coa_id sent)
def test_create_ledger_without_coa_id(h, state):
    r = requests.post(f"{BASE}/epm/ledgers", headers=h, json={"name": "TEST_S3_NoCoa", "currency": "INR", "source": "manual"})
    if r.status_code == 200:
        state["ledgers"].append(r.json()["id"])
    assert r.status_code == 200, f"Schedule III create-ledger form payload fails: {r.status_code} {r.text[:100]}"


# --- Consolidation
def test_consolidate_same_currency(h, state):
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-balance-sheet", headers=h, json={
        "ledger_ids": [state["TEST_S3_A"], state["TEST_S3_C"]], "period": "2030-06",
        "format_type": "ind_as", "target_currency": "INR"})
    assert r.status_code == 200, r.text
    assert _row(r.json(), "cash_and_cash_equivalents")["amount"] == 1050
    assert all(l["rate"] == 1.0 and l["found"] for l in r.json()["legs"])


def test_consolidate_fx_required(h, state):
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-balance-sheet", headers=h, json={
        "ledger_ids": [state["TEST_S3_A"], state["TEST_S3_B"]], "period": "2030-06",
        "format_type": "ind_as", "target_currency": "INR"})
    assert r.status_code == 400 and "AED" in r.json()["detail"]


def test_consolidate_fx_bs_and_pl(h, state):
    body = {"ledger_ids": [state["TEST_S3_A"], state["TEST_S3_B"]], "format_type": "ind_as",
            "target_currency": "INR", "fx_rates": {"AED": 22.5}}
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-balance-sheet", headers=h, json={**body, "period": "2030-06"})
    assert r.status_code == 200
    assert _row(r.json(), "cash_and_cash_equivalents")["amount"] == 1225
    p = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-profit-loss", headers=h, json={**body, "periods": ["2030-06"]})
    assert p.status_code == 200
    assert _row(p.json(), "revenue_from_operations")["amount"] == 390


def test_consolidate_validation(h, state):
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-balance-sheet", headers=h, json={
        "ledger_ids": [state["TEST_S3_A"]], "period": "2030-06", "format_type": "ind_as", "target_currency": "INR"})
    assert r.status_code == 400
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-balance-sheet", headers=h, json={
        "ledger_ids": [state["TEST_S3_A"], state["TEST_S3_C"]], "period": "1999-01", "format_type": "ind_as", "target_currency": "INR"})
    assert r.status_code == 404


def test_consolidate_duplicate_ledger_ids_not_double_counted(h, state):
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-balance-sheet", headers=h, json={
        "ledger_ids": [state["TEST_S3_A"], state["TEST_S3_A"]], "period": "2030-06", "format_type": "ind_as", "target_currency": "INR"})
    assert r.status_code == 400 or _row(r.json(), "cash_and_cash_equivalents")["amount"] == 1000

# Schedule III Financial Statements (Planning & Budgeting > Financials > schedule3)
# Covers: catalog, mapping CRUD/bulk/template, TB quick-upload (shared EPM store),
# unmapped check, Balance Sheet / P&L math, cross-statement exclusion, per-format mapping, exports.
import io
import os

import pytest
import requests
from openpyxl import Workbook, load_workbook

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"

CSV = (
    "account,account_name,debit,credit\n"
    "TST9001,TEST Share Capital,0,100000\n"
    "TST9002,TEST Trade Payables,0,30000\n"
    "TST9003,TEST Cash,80000,0\n"
    "TST9004,TEST Receivables,40000,0\n"
    "TST9005,TEST Revenue,0,50000\n"
    "TST9006,TEST Salaries,35000,0\n"
    "TST9007,TEST Rent,25000,0\n"
)
STD_MAP = {
    "TST9001": "share_capital", "TST9002": "trade_payables", "TST9003": "cash_and_bank",
    "TST9004": "trade_receivables", "TST9005": "revenue_operations",
    "TST9006": "employee_benefit_expense", "TST9007": "other_expenses",
}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{BASE}/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"})
    if r.status_code != 200:
        pytest.skip("login failed")
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def state(h):
    st = {"tb_ids": [], "map_ids": []}
    # Guard: never clobber real mappings
    for fmt in ("standard", "banking"):
        rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type={fmt}", headers=h).json()
        assert not any(r["account_code"].startswith("TST9") for r in rows), "TST9xxx mapping already exists"
    yield st
    for mid in st["map_ids"]:
        requests.delete(f"{BASE}/epbcs/fin-reports/mapping/{mid}", headers=h)
    # also clean any TST9 mapping created by bulk upload
    for fmt in ("standard", "banking"):
        for r in requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type={fmt}", headers=h).json():
            if r["account_code"].startswith("TST9") and r.get("updated_by") == "admin@digitrans.partners":
                requests.delete(f"{BASE}/epbcs/fin-reports/mapping/{r['id']}", headers=h)
    for tid in st["tb_ids"]:
        requests.delete(f"{BASE}/epm/trial-balances/{tid}", headers=h)


def _ledger(h):
    ls = requests.get(f"{BASE}/epm/ledgers", headers=h).json()
    m = [l for l in ls if l["name"] == "MHI Ledger"] or ls
    return m[0]


def _save_map(h, st, code, line, fmt="standard"):
    r = requests.post(f"{BASE}/epbcs/fin-reports/mapping", headers=h,
                      json={"account_code": code, "account_name": f"TEST {code}", "line_key": line, "format_type": fmt})
    assert r.status_code == 200, r.text
    st["map_ids"].append(r.json()["id"])
    return r.json()


# Catalog
def test_formats_and_catalog(h):
    f = requests.get(f"{BASE}/epbcs/fin-reports/formats", headers=h).json()
    assert {x["key"] for x in f} == {"standard", "banking", "ind_as"}
    c = requests.get(f"{BASE}/epbcs/fin-reports/catalog?format_type=banking&statement=balance_sheet", headers=h).json()
    keys = [ln["key"] for s in c for ln in s["lines"]]
    assert "deposits" in keys and "advances" in keys
    assert requests.get(f"{BASE}/epbcs/fin-reports/catalog?format_type=xyz", headers=h).status_code == 400


# TB quick upload -> shared EPM store
def test_tb_quick_upload(h, state):
    led = _ledger(h)
    r = requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h,
                      files={"file": ("tb.csv", CSV, "text/csv")},
                      data={"ledger_id": led["id"], "period": "2026-10", "currency": ""})
    assert r.status_code == 200, r.text
    d = r.json()
    state["tb_ids"].append(d["id"])
    assert d["line_count"] == 7 and d["total_debit"] == 180000 and d["total_credit"] == 180000
    assert d["balanced"] is True and d["ledger_name"] == led["name"] and d["currency"] == led["currency"]
    tbs = requests.get(f"{BASE}/epm/trial-balances", headers=h).json()
    assert any(t["id"] == d["id"] for t in tbs)
    lines = requests.get(f"{BASE}/epm/trial-balances/{d['id']}/lines", headers=h).json()
    assert len(lines) == 7


def test_tb_upload_bad_ledger_and_empty(h):
    r = requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h,
                      files={"file": ("tb.csv", CSV, "text/csv")}, data={"ledger_id": "nope", "period": "2026-10"})
    assert r.status_code == 400
    led = _ledger(h)
    r = requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h,
                      files={"file": ("tb.csv", "account,debit,credit\n", "text/csv")},
                      data={"ledger_id": led["id"], "period": "2026-10"})
    assert r.status_code == 400


def test_tb_upload_non_numeric_amount_returns_400(h, state):
    led = _ledger(h)
    r = requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h,
                      files={"file": ("tb.csv", "account,debit,credit\nTST9001,abc,0\n", "text/csv")},
                      data={"ledger_id": led["id"], "period": "2026-10"})
    if r.status_code == 200:
        state["tb_ids"].append(r.json()["id"])
    assert r.status_code == 400, f"got {r.status_code}"


# Mapping + unmapped
def test_unmapped_before_mapping(h, state):
    r = requests.get(f"{BASE}/epbcs/fin-reports/unmapped?tb_id={state['tb_ids'][0]}&format_type=standard", headers=h)
    assert r.status_code == 200
    assert set(STD_MAP) <= set(r.json()["unmapped"])
    assert r.json()["total_accounts"] == 7


def test_mapping_invalid_line_key(h):
    r = requests.post(f"{BASE}/epbcs/fin-reports/mapping", headers=h,
                      json={"account_code": "TST9999", "line_key": "bogus", "format_type": "standard"})
    assert r.status_code == 400
    r = requests.post(f"{BASE}/epbcs/fin-reports/mapping", headers=h,
                      json={"account_code": "", "line_key": "share_capital"})
    assert r.status_code == 400


def test_bs_with_partial_mapping(h, state):
    # Map BS accounts only -> P&L accounts are unmapped
    for code in ("TST9001", "TST9002", "TST9003", "TST9004"):
        _save_map(h, state, code, STD_MAP[code])
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    assert {r["account_code"] for r in rows} >= {"TST9001", "TST9002", "TST9003", "TST9004"}
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": state["tb_ids"][0], "format_type": "standard"}).json()
    assert set(d["unmapped_accounts"]) == {"TST9005", "TST9006", "TST9007"}


def test_full_mapping_bs_math_and_exclusion(h, state):
    for code in ("TST9005", "TST9006", "TST9007"):
        _save_map(h, state, code, STD_MAP[code])
    u = requests.get(f"{BASE}/epbcs/fin-reports/unmapped?tb_id={state['tb_ids'][0]}&format_type=standard", headers=h).json()
    assert u["unmapped"] == []
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": state["tb_ids"][0], "format_type": "standard"}).json()
    assert d["unmapped_accounts"] == []
    rows = {r["key"]: r["amount"] for s in d["sections"] for r in s["rows"]}
    assert rows["share_capital"] == 100000 and rows["trade_payables"] == 30000
    assert rows["cash_and_bank"] == 80000 and rows["trade_receivables"] == 40000
    gt = {g["label"]: g["amount"] for g in d["grand_totals"]}
    assert gt["Total Equity and Liabilities"] == 130000 and gt["Total Assets"] == 120000
    assert d["balanced"] is False
    assert all(s["key"] != "unmapped" for s in d["sections"])


def test_pl_math_and_exclusion(h, state):
    d = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                      json={"tb_ids": state["tb_ids"][:1], "format_type": "standard"}).json()
    assert d["unmapped_accounts"] == []
    gt = {g["label"]: g["amount"] for g in d["grand_totals"]}
    assert gt["Total Income"] == 50000 and gt["Total Expenses"] == 60000 and gt["Net Profit / (Loss)"] == -10000


def test_pl_multi_period_sum(h, state):
    led = _ledger(h)
    r = requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h,
                      files={"file": ("tb2.csv", CSV, "text/csv")},
                      data={"ledger_id": led["id"], "period": "2026-11"})
    state["tb_ids"].append(r.json()["id"])
    d = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                      json={"tb_ids": state["tb_ids"][:2] if len(state["tb_ids"]) >= 2 else state["tb_ids"],
                            "format_type": "standard"}).json()
    gt = {g["label"]: g["amount"] for g in d["grand_totals"]}
    assert gt["Total Income"] == 100000 and gt["Net Profit / (Loss)"] == -20000


def test_banking_format_separate_mapping(h, state):
    tb = state["tb_ids"][0]
    u = requests.get(f"{BASE}/epbcs/fin-reports/unmapped?tb_id={tb}&format_type=banking", headers=h).json()
    assert set(STD_MAP) <= set(u["unmapped"])
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": tb, "format_type": "banking"}).json()
    assert d["sections"][0]["label"] == "Capital and Liabilities"
    assert set(STD_MAP) <= set(d["unmapped_accounts"])
    _save_map(h, state, "TST9001", "capital", "banking")
    _save_map(h, state, "TST9002", "deposits", "banking")
    _save_map(h, state, "TST9003", "cash_central_bank", "banking")
    _save_map(h, state, "TST9004", "advances", "banking")
    _save_map(h, state, "TST9005", "interest_earned", "banking")
    _save_map(h, state, "TST9006", "interest_expended", "banking")
    _save_map(h, state, "TST9007", "operating_expenses", "banking")
    d = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": tb, "format_type": "banking"}).json()
    gt = {g["label"]: g["amount"] for g in d["grand_totals"]}
    assert d["unmapped_accounts"] == []
    assert gt["Total Capital and Liabilities"] == 130000 and gt["Total Assets"] == 120000
    p = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                      json={"tb_ids": [tb], "format_type": "banking"}).json()
    gtp = {g["label"]: g["amount"] for g in p["grand_totals"]}
    assert gtp["Total Income"] == 50000 and gtp["Total Expenditure"] == 60000


def test_exports(h, state):
    tb = state["tb_ids"][0]
    r = requests.get(f"{BASE}/epbcs/fin-reports/balance-sheet/export?tb_id={tb}&format_type=standard", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    wb = load_workbook(io.BytesIO(r.content))
    vals = [c for row in wb.active.iter_rows(values_only=True) for c in row if c is not None]
    assert 130000 in vals and 120000 in vals
    r = requests.get(f"{BASE}/epbcs/fin-reports/profit-loss/export?tb_ids={tb}&format_type=standard", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    vals = [c for row in load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True) for c in row if c is not None]
    assert -10000 in vals


def test_template_and_bulk_upload(h, state):
    r = requests.get(f"{BASE}/epbcs/fin-reports/mapping/template?format_type=standard", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    wb = load_workbook(io.BytesIO(r.content))
    assert "Valid line_key values" in wb.sheetnames
    valid = [row[2] for row in wb["Valid line_key values"].iter_rows(min_row=2, values_only=True)]
    assert "inventories" in valid
    out = Workbook()
    ws = out.active
    ws.append(["account_code", "account_name", "line_key"])
    ws.append(["TST9008", "TEST Inventory", "inventories"])
    ws.append(["TST9001", "TEST Share Capital", "share_capital"])  # update existing
    ws.append(["TST9009", "TEST bad", "not_a_key"])
    buf = io.BytesIO(); out.save(buf)
    r = requests.post(f"{BASE}/epbcs/fin-reports/mapping/bulk-upload", headers=h,
                      files={"file": ("m.xlsx", buf.getvalue())}, data={"format_type": "standard"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["created"] == 1 and d["updated"] == 1 and d["failed"] == 1
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    m = [x for x in rows if x["account_code"] == "TST9008"]
    assert m and m[0]["line_key"] == "inventories"
    state["map_ids"].append(m[0]["id"])


def test_delete_mapping(h, state):
    mid = state["map_ids"][0]
    assert requests.delete(f"{BASE}/epbcs/fin-reports/mapping/{mid}", headers=h).status_code == 200
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    assert not any(r["id"] == mid for r in rows)


def test_bs_404_and_400(h):
    assert requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h, json={"tb_id": "nope"}).status_code == 404
    assert requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h, json={}).status_code == 400
    assert requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h, json={"tb_ids": []}).status_code == 400

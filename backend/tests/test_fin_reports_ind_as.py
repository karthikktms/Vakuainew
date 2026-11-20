# Schedule III — Ind AS (Banking Branch, Detailed) format: formats, BS/PL statements,
# 18 supporting schedules, schedule-detail drill-down + export, mapping count, unmapped,
# Excel exports, and regression for standard/banking schedule lists. Read-only on seeded data.
import io
import os

import pytest
import requests
from openpyxl import load_workbook

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
LEDGER = "Mashreq MGN India PRL"
PERIODS = ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09"]


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{BASE}/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"})
    if r.status_code != 200:
        pytest.skip("login failed")
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def tbs(h):
    r = requests.get(f"{BASE}/epm/trial-balances", headers=h)
    assert r.status_code == 200
    d = r.json()
    d = d if isinstance(d, list) else d.get("items", [])
    out = {t["period"]: t["id"] for t in d if t.get("ledger_name") == LEDGER}
    for p in PERIODS:
        assert p in out, f"missing seeded TB {p}"
    return out


def _xlsx(r):
    assert r.status_code == 200, r.text[:300]
    assert "spreadsheetml" in r.headers.get("content-type", "")
    return load_workbook(io.BytesIO(r.content))


# --- formats / catalog
def test_formats_include_ind_as(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/formats", headers=h)
    assert r.status_code == 200
    assert "ind_as" in str(r.json()) and "standard" in str(r.json()) and "banking" in str(r.json())


def test_invalid_format_400(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type=bogus", headers=h)
    assert r.status_code == 400
    assert "ind_as" in r.json()["detail"]


# --- Balance sheet
def test_balance_sheet_ind_as_sections(h, tbs):
    r = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": tbs["2026-09"], "format_type": "ind_as"})
    assert r.status_code == 200
    d = r.json()
    keys = [s["key"] for s in d["sections"]]
    assert keys[:5] == ["shareholders_funds", "non_current_liabilities", "current_liabilities",
                        "non_current_assets", "current_assets"]
    assert "unmapped" in keys
    assert len(d["unmapped_accounts"]) == 26
    assert d["grand_totals"][0]["label"] == "Total Liabilities"
    assert d["grand_totals"][1]["label"] == "Total Assets"
    assert isinstance(d["balanced"], bool)
    rows = {r["key"] for s in d["sections"] for r in s["rows"]}
    for k in ["equity_share_capital", "other_equity", "noncurrent_provisions", "current_provisions",
              "statutory_liabilities", "sundry_creditors", "current_tax_liabilities",
              "property_plant_equipment", "deferred_tax_assets", "cash_and_cash_equivalents",
              "staff_loans", "other_financial_assets", "other_current_assets"]:
        assert k in rows


@pytest.mark.parametrize("period", PERIODS)
def test_unmapped_26_each_period(h, tbs, period):
    r = requests.get(f"{BASE}/epbcs/fin-reports/unmapped?tb_id={tbs[period]}&format_type=ind_as", headers=h)
    assert r.status_code == 200
    # 390610140 only exists in the 2026-09 TB -> 26 there, 25 for Apr-Aug
    assert len(r.json()["unmapped"]) == (26 if period == "2026-09" else 25)


# --- P&L
def test_profit_loss_ind_as(h, tbs):
    r = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                      json={"tb_ids": [tbs["2026-09"]], "format_type": "ind_as"})
    assert r.status_code == 200
    d = r.json()
    rows = {r["key"]: r["amount"] for s in d["sections"] for r in s["rows"]}
    for k in ["revenue_from_operations", "other_income", "employee_benefits_expense", "finance_costs",
              "depreciation_amortisation", "other_expenses"]:
        assert k in rows
    assert rows["finance_costs"] == 0.0
    gt = {g["label"]: g["amount"] for g in d["grand_totals"]}
    inc = sum(s["total"] for s in d["sections"] if s["group"] == "income")
    exp = sum(s["total"] for s in d["sections"] if s["group"] in ("expenses", "unmapped"))
    assert abs(gt["Total Income"] - inc) < 1
    assert abs(gt["Total Expenses"] - exp) < 1
    assert abs(gt["Net Profit / (Loss)"] - (inc - exp)) < 1


# --- mapping
def test_mapping_count_164(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=ind_as", headers=h)
    assert r.status_code == 200
    assert len(r.json()) == 164


# --- schedules
def test_schedules_ind_as_18(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type=ind_as", headers=h)
    d = r.json()
    assert len(d) == 18
    assert all(s["key"].startswith("sch") and s["line_keys"] for s in d)
    assert "fixed_assets" not in [s["key"] for s in d]


@pytest.mark.parametrize("fmt", ["standard", "banking"])
def test_schedules_regression_5(h, fmt):
    d = requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type={fmt}", headers=h).json()
    assert [s["key"] for s in d] == ["fixed_assets", "investments", "trade_receivables",
                                     "trade_payables", "share_capital_reserves"]


def test_all_ind_as_schedules_detail_200(h, tbs):
    for s in requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type=ind_as", headers=h).json():
        r = requests.post(f"{BASE}/epbcs/fin-reports/schedule-detail", headers=h, json={
            "schedule_key": s["key"], "format_type": "ind_as",
            "closing_tb_id": tbs["2026-09"], "opening_tb_id": tbs["2026-04"]})
        assert r.status_code == 200, f"{s['key']}: {r.text[:200]}"
        assert r.json()["has_movement"] is True


def test_sch17_other_expenses_subcategories(h, tbs):
    r = requests.post(f"{BASE}/epbcs/fin-reports/schedule-detail", headers=h, json={
        "schedule_key": "sch17_other_expenses", "format_type": "ind_as",
        "closing_tb_id": tbs["2026-09"], "opening_tb_id": tbs["2026-04"]})
    d = r.json()
    assert len(d["rows"]) >= 10
    for row in d["rows"]:
        assert abs(row["movement"] - (row["closing"] - row["opening"])) < 0.02
    assert abs(d["total"]["closing"] - sum(x["closing"] for x in d["rows"])) < 1
    # schedule total ties back to P&L other_expenses line
    pl = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                       json={"tb_ids": [tbs["2026-09"]], "format_type": "ind_as"}).json()
    oe = [r["amount"] for s in pl["sections"] for r in s["rows"] if r["key"] == "other_expenses"][0]
    assert abs(oe - d["total"]["closing"]) < 1


@pytest.mark.parametrize("key", ["sch17_other_expenses", "sch8_ppe", "sch1_equity_share_capital"])
def test_schedule_export_ind_as(h, tbs, key):
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedule-detail/export?schedule_key={key}"
                     f"&closing_tb_id={tbs['2026-09']}&opening_tb_id={tbs['2026-04']}&format_type=ind_as", headers=h)
    wb = _xlsx(r)
    assert wb.active.max_row > 2


def test_bs_export_ind_as(h, tbs):
    r = requests.get(f"{BASE}/epbcs/fin-reports/balance-sheet/export?tb_id={tbs['2026-09']}&format_type=ind_as", headers=h)
    wb = _xlsx(r)
    txt = " ".join(str(c.value) for row in wb.active.iter_rows() for c in row if c.value)
    assert "Balance Sheet (Ind AS Schedule III)" in txt


def test_pl_export_ind_as(h, tbs):
    ids = ",".join(tbs[p] for p in PERIODS)
    r = requests.get(f"{BASE}/epbcs/fin-reports/profit-loss/export?tb_ids={ids}&format_type=ind_as", headers=h)
    wb = _xlsx(r)
    txt = " ".join(str(c.value) for row in wb.active.iter_rows() for c in row if c.value)
    assert "Statement of Profit & Loss (Ind AS Schedule III)" in txt


@pytest.mark.parametrize("fmt", ["standard", "banking"])
def test_statements_regression(h, tbs, fmt):
    r = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": tbs["2026-09"], "format_type": fmt})
    assert r.status_code == 200
    labels = {"standard": "Total Equity and Liabilities", "banking": "Total Capital and Liabilities"}
    assert r.json()["grand_totals"][0]["label"] == labels[fmt]
    r = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                      json={"tb_ids": [tbs["2026-09"]], "format_type": fmt})
    assert r.status_code == 200
    exp = {"standard": "Total Expenses", "banking": "Total Expenditure"}
    assert r.json()["grand_totals"][1]["label"] == exp[fmt]

# Schedule III Supporting Schedules (Phase 2): schedules list, schedule-detail grouping
# (sub_category vs per-account), movement (opening vs closing), empty state, validation, export.
import io
import os

import pytest
import requests
from openpyxl import load_workbook

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"

TB1 = ("account,account_name,debit,credit\n"
       "TSS1500,TEST Plant Cost,180000,0\n"
       "TSS1501,TEST Plant Acc Depreciation,0,40000\n"
       "TSS1100,TEST Trade Receivables,50000,0\n"
       "TSS3000,TEST Share Capital,0,190000\n")
TB2 = ("account,account_name,debit,credit\n"
       "TSS1500,TEST Plant Cost,220000,0\n"
       "TSS1501,TEST Plant Acc Depreciation,0,55000\n"
       "TSS1100,TEST Trade Receivables,65000,0\n"
       "TSS3000,TEST Share Capital,0,230000\n")
MAPS = [("TSS1500", "TEST Plant Cost", "tangible_assets", "TEST Plant & Machinery"),
        ("TSS1501", "TEST Plant Acc Depreciation", "tangible_assets", "TEST Plant & Machinery"),
        ("TSS1100", "TEST Trade Receivables", "trade_receivables", ""),
        ("TSS3000", "TEST Share Capital", "share_capital", "")]


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{BASE}/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"})
    if r.status_code != 200:
        pytest.skip("login failed")
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def st(h):
    existing = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    assert not any(m["account_code"].startswith("TSS") for m in existing)
    ls = requests.get(f"{BASE}/epm/ledgers", headers=h).json()
    led = ([l for l in ls if l["name"] == "MHI Ledger"] or ls)[0]
    s = {"tb": {}, "maps": []}
    for name, csv, period in (("tb1", TB1, "TEST-2026-08"), ("tb2", TB2, "TEST-2026-09")):
        r = requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h,
                          files={"file": ("tb.csv", csv.encode(), "text/csv")},
                          data={"ledger_id": led["id"], "period": period})
        assert r.status_code == 200, r.text
        assert r.json()["balanced"] is True
        s["tb"][name] = r.json()["id"]
    for code, name, lk, sub in MAPS:
        r = requests.post(f"{BASE}/epbcs/fin-reports/mapping", headers=h, json={
            "format_type": "standard", "account_code": code, "account_name": name,
            "line_key": lk, "sub_category": sub})
        assert r.status_code == 200, r.text
        assert r.json()["sub_category"] == sub
        s["maps"].append(r.json()["id"])
    yield s
    for mid in s["maps"]:
        requests.delete(f"{BASE}/epbcs/fin-reports/mapping/{mid}", headers=h)
    for tid in s["tb"].values():
        requests.delete(f"{BASE}/epm/trial-balances/{tid}", headers=h)


def _detail(h, **body):
    body.setdefault("format_type", "standard")
    return requests.post(f"{BASE}/epbcs/fin-reports/schedule-detail", headers=h, json=body)


def test_list_schedules(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedules", headers=h)
    assert r.status_code == 200
    labels = [x["label"] for x in r.json()]
    assert labels == ["Fixed Assets", "Investments", "Trade Receivables", "Trade Payables", "Share Capital and Reserves"]


def test_list_schedules_banking(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type=banking", headers=h)
    assert r.status_code == 200 and len(r.json()) == 5
    assert requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type=xx", headers=h).status_code == 400


def test_fixed_assets_closing_only_subcategory_nets(h, st):
    r = _detail(h, schedule_key="fixed_assets", closing_tb_id=st["tb"]["tb2"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["has_movement"] is False
    assert len(d["rows"]) == 1
    assert d["rows"][0]["label"] == "TEST Plant & Machinery"
    assert d["rows"][0]["closing"] == 165000
    assert "opening" not in d["rows"][0]
    assert d["total"]["closing"] == 165000


def test_fixed_assets_movement(h, st):
    d = _detail(h, schedule_key="fixed_assets", closing_tb_id=st["tb"]["tb2"], opening_tb_id=st["tb"]["tb1"]).json()
    assert d["has_movement"] is True
    row = d["rows"][0]
    assert (row["opening"], row["movement"], row["closing"]) == (140000, 25000, 165000)
    assert d["total"] == {"closing": 165000, "opening": 140000, "movement": 25000}
    assert d["opening_tb"]["id"] == st["tb"]["tb1"]


def test_trade_receivables_per_account_fallback(h, st):
    d = _detail(h, schedule_key="trade_receivables", closing_tb_id=st["tb"]["tb2"]).json()
    assert len(d["rows"]) == 1
    assert d["rows"][0]["label"] == "TSS1100 — TEST Trade Receivables"
    assert d["rows"][0]["closing"] == 65000


def test_share_capital_credit_side_positive(h, st):
    d = _detail(h, schedule_key="share_capital_reserves", closing_tb_id=st["tb"]["tb2"],
                opening_tb_id=st["tb"]["tb1"]).json()
    row = d["rows"][0]
    assert (row["opening"], row["movement"], row["closing"]) == (190000, 40000, 230000)


def test_investments_empty(h, st):
    d = _detail(h, schedule_key="investments", closing_tb_id=st["tb"]["tb2"]).json()
    assert d["rows"] == [] and d["total"]["closing"] == 0


def test_validation_errors(h, st):
    assert _detail(h, schedule_key="fixed_assets").status_code == 400
    assert _detail(h, schedule_key="bogus", closing_tb_id=st["tb"]["tb2"]).status_code == 400
    assert _detail(h, schedule_key="fixed_assets", closing_tb_id="nope").status_code == 404
    assert _detail(h, schedule_key="fixed_assets", closing_tb_id=st["tb"]["tb2"], opening_tb_id="nope").status_code == 404


def test_export_closing_only(h, st):
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedule-detail/export", headers=h,
                     params={"schedule_key": "fixed_assets", "closing_tb_id": st["tb"]["tb2"]})
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    vals = [[c for c in row] for row in ws.iter_rows(values_only=True)]
    hdr = next(v for v in vals if v and v[0] == "Account / Sub-category")
    assert [x for x in hdr if x] == ["Account / Sub-category", "Current Period", "Comparative (Prior Year)"]
    row = next(v for v in vals if v and v[0] == "TEST Plant & Machinery")
    assert row[1] == 165000


def test_export_movement(h, st):
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedule-detail/export", headers=h,
                     params={"schedule_key": "fixed_assets", "closing_tb_id": st["tb"]["tb2"],
                             "opening_tb_id": st["tb"]["tb1"]})
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    vals = [list(row) for row in ws.iter_rows(values_only=True)]
    hdr = next(v for v in vals if v and v[0] == "Account / Sub-category")
    assert hdr[:4] == ["Account / Sub-category", "Opening", "Movement", "Current Period"]
    row = next(v for v in vals if v and v[0] == "TEST Plant & Machinery")
    assert row[1:4] == [140000, 25000, 165000]


def test_mapping_list_has_subcategory(h, st):
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    m = {r["account_code"]: r for r in rows if r["account_code"].startswith("TSS")}
    assert m["TSS1500"]["sub_category"] == "TEST Plant & Machinery"
    assert m["TSS1100"]["sub_category"] == ""


def test_balance_sheet_regression(h, st):
    r = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                      json={"tb_id": st["tb"]["tb2"], "format_type": "standard"})
    assert r.status_code == 200
    d = r.json()
    assert d["balanced"] is True and d["unmapped_accounts"] == []

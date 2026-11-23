# Iteration 41: Schedule III fixes - mapping bulk-upload (empty-template 400, Mapping sheet by name,
# numeric codes), consolidated supporting schedule endpoint, and regression of the schedule-detail/exports.
import io
import os
import pytest
import requests
from openpyxl import load_workbook

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
MASHREQ = "54ced41b-cfe1-4d04-b86f-4a24ee252d35"
MASH_SEP = "9ca68288-6eb1-4150-aac5-d56ca7e55f93"
TEST_CODES = ["991000001", "991000002"]  # ZZTEST accounts that exist only in our temp TB


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{BASE}/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"})
    if r.status_code != 200:
        pytest.skip("login failed")
    tok = r.json().get("access_token") or r.json().get("token")
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def st(h):
    """Temp ledgers: ZZTEST_A (INR, copy of Mashreq Sep + 2 unmapped test accounts), ZZTEST_FX (AED)."""
    s = {"ledgers": [], "tbs": [], "maps": []}
    lines = requests.get(f"{BASE}/epm/trial-balances/{MASH_SEP}/lines", headers=h).json()
    extra = [{"account": c, "description": f"ZZTEST acct {c}", "debit": 100.0 if i == 0 else 0.0,
              "credit": 0.0 if i == 0 else 100.0} for i, c in enumerate(TEST_CODES)]
    for nm, cur in [("ZZTEST_iter41_A", "INR"), ("ZZTEST_iter41_FX", "AED")]:
        r = requests.post(f"{BASE}/epm/ledgers", headers=h, json={"name": nm, "currency": cur, "source": "manual"})
        assert r.status_code == 200, r.text
        lid = r.json()["id"]
        s["ledgers"].append(lid)
        s[nm] = lid
        tl = lines + (extra if nm.endswith("_A") else [])
        r = requests.post(f"{BASE}/epm/trial-balances", headers=h,
                          json={"ledger_id": lid, "period": "2026-09", "source": "manual", "lines": tl})
        assert r.status_code == 200, r.text
        s["tbs"].append(r.json()["id"])
        s["tb_" + nm] = r.json()["id"]
    yield s
    for mid in s["maps"]:
        requests.delete(f"{BASE}/epbcs/fin-reports/mapping/{mid}", headers=h)
    for t in s["tbs"]:
        requests.delete(f"{BASE}/epm/trial-balances/{t}", headers=h)
    for l in s["ledgers"]:
        requests.delete(f"{BASE}/epm/ledgers/{l}", headers=h)


def _upload(h, content, fmt="ind_as"):
    return requests.post(f"{BASE}/epbcs/fin-reports/mapping/bulk-upload", headers=h,
                         files={"file": ("m.xlsx", content)}, data={"format_type": fmt})


def _template(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/mapping/template?format_type=ind_as", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    return r.content


# ---- Bug 1: bulk upload
def test_unmodified_template_returns_400(h):
    r = _upload(h, _template(h))
    assert r.status_code == 400
    assert "No account rows were found" in r.json()["detail"]


def test_filled_template_creates_then_updates(h, st):
    unm_before = requests.get(f"{BASE}/epbcs/fin-reports/unmapped?tb_id={st['tb_ZZTEST_iter41_A']}&format_type=ind_as", headers=h).json()
    codes_before = [u if isinstance(u, str) else (u.get("account") or u.get("account_code")) for u in unm_before["unmapped"]]
    assert all(c in codes_before for c in TEST_CODES), codes_before
    wb = load_workbook(io.BytesIO(_template(h)))
    ws = wb["Mapping"]
    ws.append([int(TEST_CODES[0]), "ZZTEST acct 1", "equity_share_capital", "ZZTEST_sub"])  # numeric cell
    ws.append([TEST_CODES[1], "ZZTEST acct 2", "equity_share_capital"])
    wb.active = 1  # leave the reference sheet active - backend must still read "Mapping"
    buf = io.BytesIO(); wb.save(buf)
    r = _upload(h, buf.getvalue())
    assert r.status_code == 200, r.text
    d = r.json()
    assert d == {"created": 2, "updated": 0, "failed": 0, "errors": []} or (d["created"] == 2 and d["failed"] == 0), d
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=ind_as", headers=h).json()
    mine = [x for x in rows if x["account_code"] in TEST_CODES]
    st["maps"].extend(m["id"] for m in mine)
    assert len(mine) == 2 and all(m["line_key"] == "equity_share_capital" for m in mine)
    assert not any(x["account_code"] == TEST_CODES[0] + ".0" for x in rows)
    unm_after = requests.get(f"{BASE}/epbcs/fin-reports/unmapped?tb_id={st['tb_ZZTEST_iter41_A']}&format_type=ind_as", headers=h).json()
    assert len(unm_after["unmapped"]) == len(unm_before["unmapped"]) - 2
    # re-upload -> updated
    r2 = _upload(h, buf.getvalue())
    assert r2.status_code == 200 and r2.json()["updated"] == 2 and r2.json()["created"] == 0


def test_invalid_line_key_reports_failed(h, st):
    wb = load_workbook(io.BytesIO(_template(h)))
    wb["Mapping"].append(["991000099", "ZZTEST bad", "not_a_line"])
    buf = io.BytesIO(); wb.save(buf)
    r = _upload(h, buf.getvalue())
    assert r.status_code == 200
    d = r.json()
    assert d["failed"] == 1 and d["created"] == 0 and "not_a_line" in d["errors"][0]["error"]


def test_garbage_file_400(h):
    r = _upload(h, b"not an excel file")
    assert r.status_code == 400


# ---- Bug 3: consolidated schedule
def _single(h, key, tb=MASH_SEP):
    r = requests.post(f"{BASE}/epbcs/fin-reports/schedule-detail", headers=h,
                      json={"schedule_key": key, "format_type": "ind_as", "closing_tb_id": tb})
    assert r.status_code == 200, r.text
    return r.json()


def test_consolidated_schedule_same_ccy_is_sum(h, st):
    single = _single(h, "sch10_cash_and_cash_equivalents")
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-schedule-detail", headers=h, json={
        "ledger_ids": [MASHREQ, st["ZZTEST_iter41_A"]], "periods": ["2026-09"],
        "schedule_key": "sch10_cash_and_cash_equivalents", "format_type": "ind_as", "target_currency": "INR"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert abs(d["total"]["closing"] - 2 * single["total"]["closing"]) < 0.05
    assert len(d["rows"]) == len(single["rows"]) and len(d["legs"]) == 2 and all(l["found"] for l in d["legs"])
    assert d["tb"]["currency"] == "INR" and "_id" not in str(d.keys())


def test_consolidated_schedule_fx(h, st):
    single = _single(h, "sch10_cash_and_cash_equivalents")
    body = {"ledger_ids": [MASHREQ, st["ZZTEST_iter41_FX"]], "periods": ["2026-09"],
            "schedule_key": "sch10_cash_and_cash_equivalents", "format_type": "ind_as", "target_currency": "INR"}
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-schedule-detail", headers=h, json=body)
    assert r.status_code == 400 and "Missing FX rate" in r.json()["detail"]
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-schedule-detail", headers=h, json={**body, "fx_rates": {"AED": 22.5}})
    assert r.status_code == 200
    assert abs(r.json()["total"]["closing"] - 23.5 * single["total"]["closing"]) < 1.0


def test_consolidated_schedule_matches_consolidated_bs_line(h, st):
    body = {"ledger_ids": [MASHREQ, st["ZZTEST_iter41_A"]], "format_type": "ind_as", "target_currency": "INR"}
    bs = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-balance-sheet", headers=h, json={**body, "period": "2026-09"}).json()
    sch = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-schedule-detail", headers=h,
                        json={**body, "periods": ["2026-09"], "schedule_key": "sch10_cash_and_cash_equivalents"}).json()
    rows = [r for s in bs["sections"] for r in s["rows"] if "cash" in r["label"].lower() and "equivalent" in r["label"].lower()]
    assert rows and abs(rows[0]["amount"] - sch["total"]["closing"]) < 0.05


def test_consolidated_schedule_pl_multi_period(h, st):
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-schedule-detail", headers=h, json={
        "ledger_ids": [MASHREQ, st["ZZTEST_iter41_A"]], "periods": ["2026-08", "2026-09"],
        "schedule_key": "sch15_employee_benefits", "format_type": "ind_as", "target_currency": "INR"})
    assert r.status_code == 200
    legs = r.json()["legs"]
    assert len(legs) == 4 and sum(1 for l in legs if not l["found"]) == 1  # ZZTEST_A has no Aug TB


@pytest.mark.parametrize("patch,code", [
    ({"ledger_ids": [MASHREQ]}, 400),
    ({"ledger_ids": [MASHREQ, MASHREQ]}, 400),
    ({"periods": []}, 400),
    ({"schedule_key": ""}, 400),
    ({"schedule_key": "nope"}, 400),
    ({"target_currency": ""}, 400),
    ({"periods": ["2031-01"]}, 404),
    ({"format_type": "bogus"}, 400),
])
def test_consolidated_schedule_validation(h, st, patch, code):
    body = {"ledger_ids": [MASHREQ, st["ZZTEST_iter41_A"]], "periods": ["2026-09"],
            "schedule_key": "sch1_equity_share_capital", "format_type": "ind_as", "target_currency": "INR", **patch}
    r = requests.post(f"{BASE}/epbcs/fin-reports/consolidated-schedule-detail", headers=h, json=body)
    assert r.status_code == code, r.text


# ---- Regression
def test_regular_schedule_detail_and_export(h):
    d = _single(h, "sch10_cash_and_cash_equivalents")
    assert d["rows"] and "closing" in d["total"]
    r = requests.get(f"{BASE}/epbcs/fin-reports/schedule-detail/export?schedule_key=sch10_cash_and_cash_equivalents"
                     f"&closing_tb_id={MASH_SEP}&format_type=ind_as", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"


def test_statement_exports(h):
    r = requests.get(f"{BASE}/epbcs/fin-reports/balance-sheet/export?tb_id={MASH_SEP}&format_type=ind_as", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    r = requests.get(f"{BASE}/epbcs/fin-reports/profit-loss/export?tb_ids={MASH_SEP}&format_type=ind_as", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"


@pytest.mark.parametrize("fmt", ["standard", "banking", "ind_as"])
def test_statements_all_formats(h, fmt):
    assert requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h, json={"tb_id": MASH_SEP, "format_type": fmt}).status_code == 200
    assert requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h, json={"tb_ids": [MASH_SEP], "format_type": fmt}).status_code == 200
    assert requests.get(f"{BASE}/epbcs/fin-reports/schedules?format_type={fmt}", headers=h).status_code == 200

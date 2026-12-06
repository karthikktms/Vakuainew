# Consolidation iter44: 3-level dims, code lock, mandatory JV fields + JV-ID, attachments, workflow w/o year/period,
# FX to_currency, account mapping auto-name, bulk TB upload/template, BS/IS hierarchy, run preference.
import os
import io
import uuid
import base64
import pytest
import requests
import openpyxl
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/consolidation"
ADMIN = {"email": "admin@digitrans.partners", "password": "Karthik2030$"}
SFX = uuid.uuid4().hex[:4].upper()
ENT = f"TB{SFX}"
ACC = [f"9A{SFX}", f"9B{SFX}", f"9C{SFX}", f"9D{SFX}"]  # asset, liability, revenue, expense
UNMAPPED = f"9Z{SFX}"
CUR_F, CUR_T = f"X{SFX[:2]}", f"Y{SFX[:2]}"
YEAR, PER = "2026", "Jan"
CREATED = {"dims": [], "journals": [], "attachments": [], "assign": []}


@pytest.fixture(scope="module")
def s():
    sess = requests.Session()
    r = sess.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    sess.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    yield sess
    # teardown — only this run's records, by id / unique codes
    for jid in CREATED["journals"]:
        sess.post(f"{API}/journals/{jid}/action", json={"action": "delete"})
    for aid in CREATED["assign"]:
        sess.delete(f"{API}/workflow-assignments/{aid}")
    for m in sess.get(f"{API}/account-mapping", params={"entity": ENT}).json():
        sess.delete(f"{API}/account-mapping/{m['id']}")
    for dt, did in CREATED["dims"]:
        sess.delete(f"{API}/dimensions/{dt}/{did}")
    for d in sess.get(f"{API}/dimensions/intercompany").json():
        if d.get("entity_code") == ENT:
            sess.delete(f"{API}/dimensions/intercompany/{d['id']}")
    db = MongoClient("mongodb://localhost:27017")["treasury_db"]
    db.cons_gl_balances.delete_many({"entity": ENT})
    db.cons_runs.delete_many({"entity": ENT})
    db.cons_approvals.delete_many({"pov_key": {"$regex": f"^{ENT}\\|"}})
    db.cons_exchange_rates.delete_many({"from_currency": CUR_F, "to_currency": CUR_T})
    if CREATED["attachments"]:
        db.cons_attachments.delete_many({"id": {"$in": CREATED["attachments"]}})


def _dim(s, dt, body):
    r = s.post(f"{API}/dimensions/{dt}", json=body)
    assert r.status_code == 200, r.text
    CREATED["dims"].append((dt, r.json()["id"]))
    return r.json()


@pytest.fixture(scope="module")
def setup(s):
    ent = _dim(s, "entity", {"code": ENT, "name": f"TEST_{ENT}", "currency": "AED"})
    types = ["Asset", "Liability", "Income", "Expense"]
    accs = [_dim(s, "account", {"code": c, "name": f"TEST_acct_{c}", "type": t}) for c, t in zip(ACC, types)]
    return ent, accs


# --- standard taxonomy ---
def test_data_source_3_level(s):
    ds = {d["code"]: d for d in s.get(f"{API}/dimensions/data_source").json()}
    assert ds["TOTAL_DS"]["parent"] == ""
    assert ds["DATA_INPUT"]["parent"] == "TOTAL_DS"
    assert ds["SOURCE_DATA"]["parent"] == "DATA_INPUT" and ds["JOURNAL_INPUT"]["parent"] == "DATA_INPUT"
    assert "SRC_DATA" not in ds
    mv = {d["code"]: d for d in s.get(f"{API}/dimensions/movement").json()}
    assert mv["CLOSING_BAL"]["parent"] == "" and mv["OPENING_BAL"]["parent"] == "CLOSING_BAL" and mv["MOVEMENT"]["parent"] == "CLOSING_BAL"


def test_year_period_options(s):
    y = s.get(f"{API}/year-options").json()["years"]
    assert "2026" in y and len(y) == 11
    p = s.get(f"{API}/period-options").json()
    assert p["periods"][:12] == ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    assert len(p["reversal_periods"]) == 12


# --- code lock ---
def test_code_editable_when_unused_then_locked(s, setup):
    ent, accs = setup
    a = accs[0]
    assert s.get(f"{API}/dimensions/account/{a['id']}/in-use").json()["in_use"] is False
    # rename code while unused
    r = s.post(f"{API}/dimensions/account", json={"id": a["id"], "code": ACC[0] + "X", "name": a["name"], "type": "Asset"})
    assert r.status_code == 200 and r.json()["code"] == ACC[0] + "X"
    r = s.post(f"{API}/dimensions/account", json={"id": a["id"], "code": ACC[0], "name": a["name"], "type": "Asset"})
    assert r.status_code == 200


def test_standard_dims_in_use(s):
    sd = next(d for d in s.get(f"{API}/dimensions/data_source").json() if d["code"] == "SOURCE_DATA")
    assert s.get(f"{API}/dimensions/data_source/{sd['id']}/in-use").json()["in_use"] is True
    assert s.delete(f"{API}/dimensions/data_source/{sd['id']}").status_code == 400


# --- account mapping ---
def test_account_mapping_auto_name(s, setup):
    codes = [5, 38, 44, 52]  # intangibles(asset), trade payables, revenue, G&A
    # check FS codes exist
    items = {i["code"] for i in s.get(f"{API}/fs-line-items").json()["items"]}
    assert len(items) == 74
    for c, fs in zip(ACC, codes):
        r = s.post(f"{API}/account-mapping", json={"entity": ENT, "account_code": c, "fs_line_item": fs})
        assert r.status_code == 200, r.text
        assert r.json()["account_name"] == f"TEST_acct_{c}"
        assert "year" not in r.json()
    rows = s.get(f"{API}/account-mapping", params={"entity": ENT}).json()
    assert {m["account_code"] for m in rows} == set(ACC)


def test_account_code_locked_after_mapping(s, setup):
    ent, accs = setup
    a = accs[0]
    assert s.get(f"{API}/dimensions/account/{a['id']}/in-use").json()["in_use"] is True
    r = s.post(f"{API}/dimensions/account", json={"id": a["id"], "code": ACC[0] + "Q", "name": a["name"], "type": "Asset"})
    assert r.status_code == 400
    assert s.get(f"{API}/dimensions/entity/{ent['id']}/in-use").json()["in_use"] is True


# --- bulk TB ---
def test_template_prefilled(s, setup):
    r = s.get(f"{API}/gl-balances/template", params={"entity": ENT})
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(r.json()["excel_base64"])))
    rows = list(wb.active.iter_rows(values_only=True))
    assert rows[0][0] == "Account Code"
    assert {x[0] for x in rows[1:]} == set(ACC)


def _xlsx(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Account Code", "Account Name", "Balance", "Intercompany"])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_bulk_upload_xlsx(s, setup):
    # Assets 1000 = Liab 400 + equity(profit 600); revenue 1000, expense 400 -> profit 600
    data = _xlsx([[ACC[0], "a", 1000, ""], [ACC[1], "b", 400, "IC_" + ENT], [ACC[2], "c", 1000, ""],
                  [ACC[3], "d", 400, ""], [UNMAPPED, "u", 55, ""], [f"9Y{SFX}", "bad", "abc", ""]])
    r = s.post(f"{API}/gl-balances/bulk-upload", params={"entity": ENT, "year": YEAR, "period": PER},
               files={"file": ("tb.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["rows_saved"] == 5 and d["rows_skipped"] == 1
    assert d["unmapped_accounts"] == [UNMAPPED] and d["warning"]
    gl = {b["account_code"]: b for b in s.get(f"{API}/gl-balances", params={"entity": ENT, "year": YEAR, "period": PER}).json()}
    assert gl[ACC[0]]["balance"] == 1000 and gl[ACC[0]]["data_source"] == "SOURCE_DATA"
    assert gl[ACC[1]]["intercompany"] == "IC_" + ENT


def test_bulk_upload_csv_and_missing_cols(s, setup):
    csv = f"Account Code,Balance\n{ACC[0]},1000\n".encode()
    r = s.post(f"{API}/gl-balances/bulk-upload", params={"entity": ENT, "year": YEAR, "period": PER},
               files={"file": ("tb.csv", csv, "text/csv")})
    assert r.status_code == 200 and r.json()["rows_saved"] == 1
    bad = b"Foo,Bar\n1,2\n"
    r = s.post(f"{API}/gl-balances/bulk-upload", params={"entity": ENT, "year": YEAR, "period": PER},
               files={"file": ("tb.csv", bad, "text/csv")})
    assert r.status_code == 400


def test_bulk_upload_invalid_excel_returns_4xx(s, setup):
    r = s.post(f"{API}/gl-balances/bulk-upload", params={"entity": ENT, "year": YEAR, "period": PER},
               files={"file": ("tb.xls", b"not an excel file", "application/vnd.ms-excel")})
    assert r.status_code == 400, f"expected 400 for corrupt/.xls file, got {r.status_code}"


# --- statements ---
def test_balance_sheet_hierarchy(s, setup):
    r = s.post(f"{API}/balance-sheet", json={"entity": ENT, "year": YEAR, "period": PER})
    assert r.status_code == 200
    bs = r.json()
    assert bs["heading"] == "2026 – 31-Jan-2026"
    secs = {x["section"]: x for x in bs["sections"]}
    assert list(secs) == ["Non-current Assets", "Current Assets", "Equity", "Non-current Liabilities", "Current Liabilities"]
    assert secs["Current Assets"]["subgroups"] == []  # zero suppression
    assert secs["Non-current Assets"]["total"] == 1000
    assert bs["total_assets"] == 1000 and bs["total_liabilities"] == 400
    assert bs["total_equity"] == 600 and bs["difference"] == 0


def test_income_statement(s, setup):
    r = s.post(f"{API}/income-statement", json={"entity": ENT, "year": YEAR, "period": PER})
    assert r.status_code == 200
    d = r.json()
    rows = {x["key"]: x for x in d["rows"]}
    assert rows["revenue"]["amount"] == 1000 and rows["ga_expenses"]["amount"] == -400
    assert rows["gross_profit"]["is_subtotal"] and rows["profit_for_period"]["amount"] == 600
    assert "direct_costs" not in rows  # zero row suppressed
    assert d["total_comprehensive_income"] == 600 and d["owners_profit"] == 600 and d["nci_profit"] == 0


def test_run_then_statements_prefer_run(s, setup):
    r = s.post(f"{API}/runs", json={"entity": ENT, "year": YEAR, "period": PER})
    assert r.status_code == 200 and r.json()["execution_status"] == "Completed"
    assert "results_by_code" in r.json() and "nci_profit" in r.json()
    bs = s.post(f"{API}/balance-sheet", json={"entity": ENT, "year": YEAR, "period": PER}).json()
    assert bs["total_assets"] == 1000 and bs["difference"] == 0
    is_ = s.post(f"{API}/income-statement", json={"entity": ENT, "year": YEAR, "period": PER}).json()
    assert is_["profit_for_period"] == 600


# --- journals ---
def test_journal_mandatory_fields(s, setup):
    r = s.post(f"{API}/journals", json={"journal_name": "TEST_jv_nopov", "lines": []})
    assert r.status_code == 400 and "mandatory" in r.json()["detail"]
    r = s.post(f"{API}/journals", json={"journal_name": "TEST_jv_nopov", "scenario": "ACTUAL", "year": YEAR, "lines": []})
    assert r.status_code == 400


def test_journal_create_id_and_attachment(s, setup):
    up = s.post(f"{API}/attachments", files={"file": ("support.txt", b"hello support", "text/plain")})
    assert up.status_code == 200
    att = up.json()
    CREATED["attachments"].append(att["id"])
    g = s.get(f"{BASE_URL}{att['url']}")
    assert g.status_code == 200 and g.content == b"hello support"
    lines = [{"entity": ENT, "account": ACC[0], "currency": "AED", "debit_amount": 100, "credit_amount": 0},
             {"entity": ENT, "account": ACC[1], "currency": "AED", "debit_amount": 0, "credit_amount": 100}]
    r = s.post(f"{API}/journals", json={"journal_name": "TEST_jv_ok", "scenario": "ACTUAL", "year": YEAR, "period": PER,
                                        "supporting_document": att, "lines": lines})
    assert r.status_code == 200, r.text
    j = r.json()
    CREATED["journals"].append(j["id"])
    assert j["journal_code"].startswith("JV-") and len(j["journal_code"]) == 9
    assert all(ln["data_source"] == "JOURNAL_INPUT" for ln in j["lines"])
    got = s.get(f"{API}/journals/{j['id']}").json()
    assert got["supporting_document"]["id"] == att["id"]
    # editing keeps code
    r2 = s.post(f"{API}/journals", json={**got, "description": "edit"})
    assert r2.json()["journal_code"] == j["journal_code"]


def test_attachment_tenant_and_404(s):
    assert s.get(f"{API}/attachments/does-not-exist").status_code == 404


# --- workflow ---
def test_workflow_assignment_no_year_period(s, setup):
    r = s.post(f"{API}/workflow-assignments", json={"entity": ENT, "scenario": "ACTUAL", "year": "2026", "period": "Jan",
                                                    "preparer": "admin@digitrans.partners", "reviewers": ["rev1@test.com"]})
    assert r.status_code == 200
    d = r.json()
    CREATED["assign"].append(d["id"])
    assert "year" not in d and "period" not in d


def test_approval_submit_fields(s, setup):
    pov = {"entity": ENT, "scenario": "ACTUAL", "year": YEAR, "period": PER}
    r = s.post(f"{API}/approvals/action", json={"pov": pov, "action": "submit",
                                                "attachments": [{"id": "x", "name": "TEST_a.txt", "url": "/x"}]})
    assert r.status_code == 200, r.text
    a = s.post(f"{API}/approvals/list", json={"pov": pov}).json()
    assert a["status"] == "submitted" and a["submission_date"]
    assert a["current_owner"] == "rev1@test.com"
    assert a["attachments"][0]["name"] == "TEST_a.txt"
    assert a["approval_date"] is None
    r = s.post(f"{API}/approvals/action", json={"pov": pov, "action": "approve"})
    a = s.post(f"{API}/approvals/list", json={"pov": pov}).json()
    assert a["status"] == "approved" and a["approval_date"]


# --- FX ---
def test_exchange_rate_to_currency(s):
    r = s.post(f"{API}/exchange-rates", json={"year": YEAR, "scenario": "ACTUAL", "from_currency": CUR_F,
                                              "to_currency": CUR_T, "rate_type": "Ending Rate", "rates": {"Jan": 3.67, "Feb": ""}})
    assert r.status_code == 200
    rows = [x for x in s.get(f"{API}/exchange-rates", params={"year": YEAR}).json()
            if x["from_currency"] == CUR_F and x["to_currency"] == CUR_T]
    assert len(rows) == 1 and rows[0]["rates"] == {"Jan": 3.67} and "entity" not in rows[0]
    r = s.post(f"{API}/exchange-rates", json={"year": YEAR, "scenario": "ACTUAL", "from_currency": CUR_F, "rate_type": "Ending Rate"})
    assert r.status_code == 400

# Financial Consolidation module tests (setup, dims, ownership, journals, workflow, FX, statements, notes, runs, IC, adjustments)
import os
import uuid
import base64
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "admin@digitrans.partners", "password": "Karthik2030$"}
SFX = uuid.uuid4().hex[:4].upper()
PAR, SUB = f"TP{SFX}", f"TS{SFX}"
YEAR, PER = "FY2091", "Mar"
API = f"{BASE_URL}/api/consolidation"


@pytest.fixture(scope="module")
def s():
    sess = requests.Session()
    r = sess.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    sess.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return sess


@pytest.fixture(scope="module")
def entities(s):
    for code in (PAR, SUB):
        r = s.post(f"{API}/dimensions/entity", json={"code": code, "name": f"TEST_{code}", "currency": "AED"})
        assert r.status_code == 200, r.text
    yield PAR, SUB
    # teardown: remove only this run's records (by entity codes generated above)
    import subprocess, sys as _sys
    subprocess.run([_sys.executable, os.path.join(os.path.dirname(__file__), "_cleanup_consolidation_test_data.py"), PAR, SUB],
                   capture_output=True, timeout=60)


# --- config ---
def test_config_persist(s):
    orig = s.get(f"{API}/config").json()
    r = s.post(f"{API}/config", json={"fiscal_year_start": "April", "number_of_periods": 13})
    assert r.status_code == 200
    g = s.get(f"{API}/config").json()
    assert g["fiscal_year_start"] == "April" and g["number_of_periods"] == 13
    assert "Adj" in s.get(f"{API}/period-structure").json()["periods"]
    assert s.post(f"{API}/config", json={"number_of_periods": 14}).status_code == 400
    s.post(f"{API}/config", json={"fiscal_year_start": orig.get("fiscal_year_start", "January"),
                                  "number_of_periods": orig.get("number_of_periods", 12)})


# --- dimensions ---
def test_dimensions(s, entities):
    ic = [d["code"] for d in s.get(f"{API}/dimensions/intercompany").json()]
    assert f"IC_{SUB}" in ic and f"IC_{PAR}" in ic
    sc = {d["code"]: d for d in s.get(f"{API}/dimensions/scenario").json()}
    assert "ACT" in sc and "BUD" in sc
    vs = [d["code"] for d in s.get(f"{API}/dimensions/version").json()]
    assert {"WKG", "SUB", "APP"} <= set(vs)
    assert len(s.get(f"{API}/dimensions/data_source").json()) > 1
    assert len(s.get(f"{API}/dimensions/movement").json()) > 1
    # dup
    r = s.post(f"{API}/dimensions/entity", json={"code": SUB, "name": "dup", "currency": "AED"})
    assert r.status_code == 400
    # validations
    assert s.post(f"{API}/dimensions/entity", json={"code": "X1", "name": "x"}).status_code == 400
    assert s.post(f"{API}/dimensions/account", json={"code": "X1", "name": "x", "type": "Bogus"}).status_code == 400
    assert s.get(f"{API}/dimensions/bogus").status_code == 400
    # standard cannot be deleted
    assert s.delete(f"{API}/dimensions/scenario/{sc['ACT']['id']}").status_code == 400
    # create+delete account
    r = s.post(f"{API}/dimensions/account", json={"code": f"TA{SFX}", "name": "TEST_acc", "type": "Asset"})
    if r.status_code == 400:
        types = r.json()
        pytest.fail(f"account create failed: {types}")
    aid = r.json()["id"]
    assert s.delete(f"{API}/dimensions/account/{aid}").status_code == 200
    assert f"TA{SFX}" not in [d["code"] for d in s.get(f"{API}/dimensions/account").json()]


# --- ownership ---
def test_ownership(s, entities):
    r = s.post(f"{API}/ownership", json={"entity": SUB, "parent_entity": PAR, "direct_ownership_pct": 80})
    d = r.json()
    assert d["consolidation_pct"] == 100 and d["nci_pct"] == 20
    r2 = s.post(f"{API}/ownership", json={"entity": f"TX{SFX}", "parent_entity": PAR, "direct_ownership_pct": 30}).json()
    assert r2["consolidation_pct"] == 30 and r2["nci_pct"] == 70
    s.delete(f"{API}/ownership/{r2['id']}")
    assert s.post(f"{API}/ownership", json={"entity": SUB, "parent_entity": PAR, "direct_ownership_pct": 120}).status_code == 400


# --- journals ---
def _lines(d1, c2, ent):
    return [{"entity": ent, "account": "1000", "debit_amount": d1, "credit_amount": 0},
            {"entity": ent, "account": "2000", "debit_amount": 0, "credit_amount": c2}]


def test_journal_lifecycle(s, entities):
    j = s.post(f"{API}/journals", json={"journal_name": f"TEST_JV_{SFX}", "scenario": "ACT", "year": YEAR,
                                        "period": PER, "lines": _lines(100, 100, PAR)}).json()
    assert j["status"] == "saved"
    for act, st in (("submit", "submitted"), ("approve", "approved"), ("post", "posted")):
        r = s.post(f"{API}/journals/{j['id']}/action", json={"action": act})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == st
    assert len(r.json()["history"]) == 4
    # edit locked
    assert s.post(f"{API}/journals", json={"id": j["id"], "journal_name": "x"}).status_code == 409
    # unbalanced
    u = s.post(f"{API}/journals", json={"journal_name": f"TEST_JVU_{SFX}", "scenario": "ACT", "year": YEAR,
                                        "period": PER, "lines": _lines(100, 50, PAR)}).json()
    r = s.post(f"{API}/journals/{u['id']}/action", json={"action": "submit"})
    assert r.status_code == 400 and "not balanced" in r.json()["detail"]
    s.post(f"{API}/journals/{u['id']}/action", json={"action": "delete"})
    # both debit & credit on a line
    bad = s.post(f"{API}/journals", json={"journal_name": "TEST_bad", "lines": [{"entity": PAR, "debit_amount": 5, "credit_amount": 5}]})
    assert bad.status_code == 400


def test_auto_reversing(s, entities):
    assert s.post(f"{API}/journals", json={"journal_name": "TEST_AR_nr", "journal_type": "Auto Reversing"}).status_code == 400
    j = s.post(f"{API}/journals", json={"journal_name": f"TEST_AR_{SFX}", "journal_type": "Auto Reversing",
                                        "reversal_period": "Apr", "scenario": "ACT", "year": YEAR, "period": PER,
                                        "lines": _lines(70, 70, PAR)}).json()
    for act in ("submit", "approve", "post"):
        assert s.post(f"{API}/journals/{j['id']}/action", json={"action": act}).status_code == 200
    rev = [x for x in s.get(f"{API}/journals", params={"year": YEAR, "period": "Apr"}).json() if x.get("reversal_of") == j["id"]]
    assert len(rev) == 1
    assert rev[0]["lines"][0]["credit_amount"] == 70 and rev[0]["lines"][0]["debit_amount"] == 0
    assert rev[0]["status"] == "posted"


# --- workflow ---
def test_workflow_and_approvals(s, entities):
    a = s.post(f"{API}/workflow-assignments", json={"entity": PAR, "scenario": "ACT", "year": YEAR, "period": PER,
                                                     "preparer": ADMIN["email"], "reviewers": [ADMIN["email"], "r2@test.com"]})
    assert a.status_code == 200
    aid = a.json()["id"]
    assert s.post(f"{API}/workflow-assignments", json={"preparer": ""}).status_code == 400
    assert s.post(f"{API}/workflow-assignments", json={"preparer": "a@b.c", "reviewers": []}).status_code == 400
    pov = {"entity": PAR, "scenario": "ACT", "year": YEAR, "period": PER}
    lst = s.post(f"{API}/approvals/list", json={"pov": pov}).json()
    assert lst["status"] == "not_started" and lst["assignment"]["id"] == aid
    seq = [("take_ownership", "working"), ("submit", "submitted"), ("approve", "under_review"), ("approve", "approved")]
    for act, st in seq:
        r = s.post(f"{API}/approvals/action", json={"pov": pov, "action": act})
        assert r.status_code == 200, r.text
        assert r.json()["approval"]["status"] == st
    assert len(s.post(f"{API}/approvals/list", json={"pov": pov}).json()["history"]) == 4
    assert s.post(f"{API}/approvals/action", json={"pov": pov, "action": "submit"}).status_code == 400
    assert s.delete(f"{API}/workflow-assignments/{aid}").status_code == 200


def test_sla_persist(s):
    orig = s.get(f"{API}/sla-settings").json()
    rules = dict(orig["rules"])
    rules["submitted"] = {"sla_days": 5, "remind_before_days": 2, "escalation_to": "esc@test.com"}
    s.post(f"{API}/sla-settings", json={"weekdays_only": True, "rules": rules})
    g = s.get(f"{API}/sla-settings").json()
    assert g["rules"]["submitted"] == {"sla_days": 5, "remind_before_days": 2, "escalation_to": "esc@test.com"}
    s.post(f"{API}/sla-settings", json=orig)


def test_sla_remind_zero(s):
    orig = s.get(f"{API}/sla-settings").json()
    rules = dict(orig["rules"])
    rules["working"] = {"sla_days": 3, "remind_before_days": 0, "escalation_to": ""}
    g = s.post(f"{API}/sla-settings", json={"weekdays_only": True, "rules": rules}).json()
    s.post(f"{API}/sla-settings", json=orig)
    assert g["rules"]["working"]["remind_before_days"] == 0, "remind_before_days=0 coerced to 1"


# --- FX ---
def test_fx(s, entities):
    r = s.post(f"{API}/exchange-rates", json={"entity": SUB, "year": YEAR, "scenario": "ACT", "from_currency": "USD",
                                             "rate_type": "Average Rate", "rates": {"Jan": 3.67, "Feb": 3.68, "Mar": 3.69}})
    assert r.status_code == 200
    lst = s.get(f"{API}/exchange-rates", params={"entity": SUB, "year": YEAR}).json()
    assert lst and lst[0]["rates"]["Feb"] == 3.68
    assert s.post(f"{API}/exchange-rates", json={"entity": SUB, "year": YEAR, "scenario": "ACT",
                                                "from_currency": "USD", "rate_type": "X"}).status_code == 400


def test_fx_empty_rate_not_500(s, entities):
    r = s.post(f"{API}/exchange-rates", json={"entity": SUB, "year": YEAR, "scenario": "ACT", "from_currency": "EUR",
                                             "rate_type": "Ending Rate", "rates": {"Jan": 4.0, "Feb": ""}})
    assert r.status_code != 500, "empty rate string -> 500"


# --- statements + consolidation ---
def test_statements_and_consolidation(s, entities):
    s.post(f"{API}/ownership", json={"entity": SUB, "parent_entity": PAR, "direct_ownership_pct": 80})
    v = s.post(f"{API}/runs/validate", json={"entity": PAR, "year": YEAR, "period": PER}).json()
    assert v["ready"] is False and SUB in v["tree"]
    assert s.post(f"{API}/account-mapping", json={"entity": PAR, "year": YEAR, "period": PER, "account_code": "1",
                                                 "fs_line_item": 9999}).status_code == 400
    for ent, ic in ((PAR, f"IC_{SUB}"), (SUB, f"IC_{PAR}")):
        assert s.post(f"{API}/account-mapping", json={"entity": ent, "year": YEAR, "period": PER, "account_code": "1100",
                                                     "fs_line_item": 19}).status_code == 200
        assert s.post(f"{API}/account-mapping", json={"entity": ent, "year": YEAR, "period": PER, "account_code": "3000",
                                                     "fs_line_item": 21}).status_code == 200
        s.post(f"{API}/gl-balances", json={"entity": ent, "year": YEAR, "period": PER, "account_code": "3000", "balance": 500})
    s.post(f"{API}/gl-balances", json={"entity": PAR, "year": YEAR, "period": PER, "account_code": "1100", "balance": 1000, "intercompany": f"IC_{SUB}"})
    s.post(f"{API}/gl-balances", json={"entity": SUB, "year": YEAR, "period": PER, "account_code": "1100", "balance": 900, "intercompany": f"IC_{PAR}"})
    bs = s.post(f"{API}/balance-sheet", json={"entity": PAR, "year": YEAR, "period": PER}).json()
    row19 = [r for sec in bs["sections"] for r in sec["rows"] if r["code"] == 19][0]
    assert row19["amount"] == 1000
    assert bs["total_assets"] == 1000 and bs["difference"] == 1000 - bs["total_equity_and_liabilities"]
    isr = s.post(f"{API}/income-statement", json={"entity": PAR, "year": YEAR, "period": PER})
    assert isr.status_code == 200 and "gross_profit" in isr.json()
    dl = s.post(f"{API}/download", json={"entity": PAR, "year": YEAR, "period": PER, "scenario": "ACT"}).json()
    assert base64.b64decode(dl["excel_base64"])[:2] == b"PK"
    v = s.post(f"{API}/runs/validate", json={"entity": PAR, "year": YEAR, "period": PER}).json()
    assert v["ready"] is True
    run = s.post(f"{API}/runs", json={"entity": PAR, "year": YEAR, "period": PER}).json()
    cash = [v for k, v in run["results"].items() if k == "Cash and bank balances"][0]
    assert cash == 1900
    assert run["nci_total"] == 100.0  # 20% of SUB equity 500
    rec = s.get(f"{API}/ic-reconciliation", params={"run_entity": PAR, "year": YEAR, "period": PER}).json()
    assert rec and rec[0]["matching_status"] == "Mismatched" and abs(rec[0]["difference"]) == 100
    u = s.post(f"{API}/ic-reconciliation/{rec[0]['id']}", json={"resolution_status": "Under Review", "comments": "TEST"}).json()
    assert u["resolution_status"] == "Under Review"
    # adjustment
    assert s.post(f"{API}/adjustments", json={"entity": PAR, "year": YEAR, "period": PER, "account": "1100",
                                             "debit": 5, "credit": 5, "description": "x"}).status_code == 400
    adj = s.post(f"{API}/adjustments", json={"entity": PAR, "year": YEAR, "period": PER, "account": "1100",
                                            "debit": 250, "description": "TEST_adj"}).json()
    assert adj["status"] == "Draft"
    assert s.post(f"{API}/adjustments/{adj['id']}/action", json={"action": "approve"}).status_code == 400
    assert s.post(f"{API}/adjustments/{adj['id']}/action", json={"action": "submit"}).json()["status"] == "Submitted"
    assert s.post(f"{API}/adjustments/{adj['id']}/action", json={"action": "approve"}).json()["status"] == "Approved"
    run2 = s.post(f"{API}/runs", json={"entity": PAR, "year": YEAR, "period": PER}).json()
    cash2 = [v for k, v in run2["results"].items() if k == "Cash and bank balances"][0]
    assert cash2 == 2150
    # mapping delete
    m = s.get(f"{API}/account-mapping", params={"entity": PAR, "year": YEAR, "period": PER}).json()
    assert len(m) == 2


def test_ic_reconciliation_no_duplicate_rows(s, entities):
    rec = s.get(f"{API}/ic-reconciliation", params={"run_entity": PAR, "year": YEAR, "period": PER}).json()
    assert len(rec) == 1, f"expected 1 pair row, got {len(rec)}"


# --- notes ---
def test_note_rollforward_ppe_and_eosb(s, entities):
    tpl = s.get(f"{API}/dataform-templates").json()
    assert len(tpl) >= 27
    base = {"entity": PAR, "scenario": "ACT", "year": YEAR}
    s.post(f"{API}/dataforms/DF-05", json={**base, "period": "Jan", "values": {
        "buildings": {"cost_additions": 1000, "cost_disposals": 200, "dep_charge": 100}}})
    g = s.get(f"{API}/dataforms/DF-05", params={**base, "period": "Jan"}).json()
    b = g["values"]["buildings"]
    assert b["cost_closing"] == 800 and b["dep_closing"] == 100 and b["carrying_current"] == 700
    s.post(f"{API}/dataforms/DF-05", json={**base, "period": "Feb", "values": {"buildings": {"cost_additions": 50}}})
    b2 = s.get(f"{API}/dataforms/DF-05", params={**base, "period": "Feb"}).json()["values"]["buildings"]
    assert b2["cost_opening"] == 800 and b2["cost_closing"] == 850
    s.post(f"{API}/dataforms/DF-17", json={**base, "period": "Jan", "submit": True, "values": {
        "current": {"charge_for_year": 300, "paid_during_year": 120, "transferred_related_party": -30}}})
    e = s.get(f"{API}/dataforms/DF-17", params={**base, "period": "Jan"}).json()
    assert e["values"]["current"]["closing"] == 150 and e["status"] == "Submitted"
    assert s.get(f"{API}/dataforms/NOPE", params={**base, "period": "Jan"}).status_code == 404


def test_unauth():
    assert requests.get(f"{API}/config").status_code == 401


# --- regression: menu defaults + fin_analyzer lockdown for a fresh TEST user ---
def test_new_user_menus_and_fin_analyzer_lockdown():
    pa = requests.Session()
    r = pa.post(f"{BASE_URL}/api/auth/login", json={"email": "product@digitrans.partners", "password": "Karthik2030$"})
    if r.status_code != 200:
        pytest.skip("product admin login failed")
    pa.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    email = f"test_cons_{SFX.lower()}@example.com"
    inv = pa.post(f"{BASE_URL}/api/erp-agents/admin/users", json={"email": email, "name": "TEST_cons user",
                                                                  "password": "TestPass123!", "role": "user", "company": "TEST_ConsCo"})
    assert inv.status_code == 200, inv.text
    uid = inv.json()["user"]["id"]
    try:
        assert "consolidation" in inv.json()["user"]["allowed_menus"]
        u = requests.Session()
        tok = u.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": "TestPass123!"}).json()["token"]
        u.headers.update({"Authorization": f"Bearer {tok}"})
        assert u.get(f"{API}/config").status_code == 200
        assert u.get(f"{BASE_URL}/api/fin-analyzer/settings").status_code == 200  # default menus include it
        m = pa.put(f"{BASE_URL}/api/erp-agents/admin/users/{uid}/menus", json={"menus": ["consolidation"]})
        assert m.status_code == 200
        tok = u.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": "TestPass123!"}).json()["token"]
        u.headers.update({"Authorization": f"Bearer {tok}"})
        assert u.get(f"{BASE_URL}/api/fin-analyzer/settings").status_code == 403
        assert u.get(f"{API}/config").status_code == 200
    finally:
        pa.delete(f"{BASE_URL}/api/erp-agents/admin/users/{uid}")

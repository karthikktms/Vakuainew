"""EPBCS Phase 4 (Workforce) & Phase 5 (Financials + Approvals + Dashboards) backend tests."""
import os
import pytest
import requests

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
API = f"{BASE_URL}/api"

EMAIL = "product@digitrans.partners"
PASS = "Karthikk2026$"

POV_D30 = {"entity": "E100", "division": "D30", "scenario": "BUD", "version": "V1"}
POV_D10 = {"entity": "E100", "division": "D10", "scenario": "BUD", "version": "V1"}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASS})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    tok = r.json()["token"]
    hdr = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    # ensure planning window
    requests.post(f"{API}/epbcs/settings", headers=hdr, json={
        "current_year": "FY26", "budget_year": "FY27",
        "budget_start": "2027-01", "budget_end": "2028-12",
        "actuals_through": "2026-07", "base_currency": "USD"})
    # idempotent seeds
    requests.post(f"{API}/epbcs/seed-demo", headers=hdr)
    requests.post(f"{API}/epbcs/workforce/seed-demo", headers=hdr, json={"pov": POV_D30})
    return hdr


# ---------------- Workforce ----------------

class TestWorkforceSeed:
    def test_seed_idempotent(self, h):
        r = requests.post(f"{API}/epbcs/workforce/seed-demo", headers=h, json={"pov": POV_D30})
        assert r.status_code == 200
        d = r.json()
        assert d.get("ok") is True

    def test_pay_scales_grade(self, h):
        r = requests.get(f"{API}/epbcs/pay-scales?scale_type=grade", headers=h)
        assert r.status_code == 200
        rows = r.json()
        assert isinstance(rows, list) and len(rows) >= 1
        keys = set()
        for row in rows:
            keys.update((row.get("rates") or {}).keys())
        assert {"60100", "60200", "60300"} & keys, f"Missing salary account rates: {keys}"

    def test_pay_scales_position(self, h):
        r = requests.get(f"{API}/epbcs/pay-scales?scale_type=position", headers=h)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_pay_scale_upsert_invalid(self, h):
        # POST endpoint validates scale_type
        r = requests.post(f"{API}/epbcs/pay-scales", headers=h,
                          json={"scale_type": "xyz", "code": "G1",
                                "employee_category": "Permanent", "rates": {}})
        assert r.status_code == 400

    def test_pay_scale_upsert(self, h):
        r = requests.get(f"{API}/epbcs/pay-scales?scale_type=grade", headers=h)
        rows = r.json()
        target = next((row for row in rows if row.get("code") == "G1"
                       and row.get("employee_category") == "Permanent"), rows[0] if rows else None)
        assert target is not None
        payload = {"scale_type": "grade", "code": target["code"],
                   "employee_category": target["employee_category"],
                   "rates": {**(target.get("rates") or {}), "60100":
                             (target.get("rates") or {}).get("60100", 100)}}
        u = requests.post(f"{API}/epbcs/pay-scales", headers=h, json=payload)
        assert u.status_code in (200, 201), f"{u.status_code} {u.text}"


class TestEmployees:
    def test_list_employees(self, h):
        r = requests.post(f"{API}/epbcs/employees/list", headers=h, json={"pov": POV_D30})
        assert r.status_code == 200
        d = r.json()
        emps = d.get("employees") or []
        assert len(emps) >= 5, f"Expected >=5 employees, got {len(emps)}"
        codes = [e.get("employee_code") for e in emps]
        assert "EMP001" in codes
        e1 = next(e for e in emps if e.get("employee_code") == "EMP001")
        assert e1.get("monthly_total") == 11300.0, f"EMP001 monthly_total={e1.get('monthly_total')}"

    def test_create_delete_employee(self, h):
        payload = {"pov": POV_D30, "employee_code": "TEST_EMP99",
                   "employee_name": "Test Emp",
                   "grade": "G1", "position": "P01", "employee_category": "Permanent",
                   "cost_centre": "CC100",
                   "monthly": {"60100": 5000, "60200": 1000, "60300": 500}}
        r = requests.post(f"{API}/epbcs/employees", headers=h, json=payload)
        assert r.status_code in (200, 201), f"{r.status_code} {r.text}"
        emp = r.json()
        eid = emp.get("id")
        assert eid, f"no id: {emp}"
        d = requests.delete(f"{API}/epbcs/employees/{eid}", headers=h)
        assert d.status_code in (200, 204)


class TestNewHires:
    def test_existing_hire_math(self, h):
        r = requests.post(f"{API}/epbcs/new-hires/list", headers=h, json={"pov": POV_D30})
        assert r.status_code == 200
        d = r.json()
        hires = d.get("hires") or d.get("new_hires") or (d if isinstance(d, list) else [])
        assert isinstance(hires, list) and len(hires) >= 1, f"{d}"
        target = next((hi for hi in hires
                       if hi.get("grade") == "G2" and hi.get("position") == "P02"
                       and hi.get("employee_category") == "Contract"), None)
        assert target is not None, f"Expected preseeded hire in D30: {hires}"
        comp = target.get("compensation") or {}
        assert abs(comp.get("60100", 0) - 27540.0) < 0.5
        assert abs(comp.get("60200", 0) - 8606.25) < 0.5
        assert abs(comp.get("60300", 0) - 2754.0) < 0.5
        assert abs(target.get("monthly_total", 0) - 38900.25) < 0.5
        assert target.get("active_months") == 21

    def test_create_delete_hire(self, h):
        payload = {"pov": POV_D30, "grade": "G1", "position": "P01",
                   "employee_category": "Permanent", "headcounts": 2,
                   "start_date": "2027-06-01", "cost_centre": "CC100"}
        r = requests.post(f"{API}/epbcs/new-hires", headers=h, json=payload)
        assert r.status_code in (200, 201), f"{r.status_code} {r.text}"
        hire = r.json()
        hid = hire.get("id")
        assert hid, hire
        d = requests.delete(f"{API}/epbcs/new-hires/{hid}", headers=h)
        assert d.status_code in (200, 204)


class TestWorkforceReview:
    def test_review_totals(self, h):
        r = requests.post(f"{API}/epbcs/workforce-review", headers=h, json={"pov": POV_D30})
        assert r.status_code == 200
        d = r.json()
        rows = d.get("rows") or d.get("review") or []
        assert len(rows) >= 3, f"Expected review rows per salary account: {d}"
        # verify existing+new == total for each account/month
        for row in rows:
            existing = row.get("existing") or {}
            new_h = row.get("new_hires") or {}
            total = row.get("total") or {}
            for month, tval in total.items():
                e = existing.get(month, 0)
                n = new_h.get(month, 0)
                assert abs((e + n) - tval) < 0.01, f"{row.get('account')}/{month}: {e}+{n}!={tval}"


# ---------------- Financials ----------------

class TestIncomeStatement:
    def test_d10_income_statement(self, h):
        r = requests.post(f"{API}/epbcs/income-statement", headers=h, json={"pov": POV_D10})
        assert r.status_code == 200, r.text
        d = r.json()
        # months
        months = d.get("months") or d.get("window") or []
        assert len(months) == 36, f"Expected 36 months got {len(months)}"
        sections = d.get("sections") or {}
        names = {s.get("name", "").lower() for s in (sections if isinstance(sections, list) else [])} \
            if isinstance(sections, list) else set(sections.keys() if isinstance(sections, dict) else [])
        # Look for expected section keys somewhere
        raw = str(d).lower()
        for expected in ["revenue", "operating", "workforce", "depreciation"]:
            assert expected in raw, f"missing section '{expected}' in income statement"
        # net_income key
        assert "net_income" in raw


class TestBalanceSheet:
    def test_balance_sheet_grid(self, h):
        payload = {"form": "fin_balance_sheet", "pov": POV_D30}
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h, json=payload)
        assert r.status_code == 200, r.text
        d = r.json()
        rows = d.get("rows") or []
        codes = {row.get("account") or row.get("code") for row in rows}
        expected = {"10100", "12100", "20100", "21100", "30100", "30200"}
        assert expected.issubset(codes), f"Missing BS accounts. got={codes}"


# ---------------- Approvals ----------------

class TestApprovals:
    def test_default_first_pass(self, h):
        # Use a fresh POV to avoid contaminating existing state
        pov = {"entity": "E100", "division": "D40", "scenario": "BUD", "version": "V1"}
        r = requests.post(f"{API}/epbcs/approvals/list", headers=h, json={"pov": pov})
        assert r.status_code == 200
        d = r.json()
        approvals = d.get("approvals") or []
        assert len(approvals) == 5
        secs = {a["section"] for a in approvals}
        assert secs == {"revenue", "opex", "capex", "workforce", "financials"}
        for a in approvals:
            assert a["status"] == "first_pass"

    def test_invalid_transition(self, h):
        pov = {"entity": "E100", "division": "D40", "scenario": "BUD", "version": "V1"}
        # approve from first_pass -> invalid
        r = requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "revenue", "action": "approve"})
        assert r.status_code == 400

    def test_invalid_section(self, h):
        r = requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": POV_D30, "section": "bogus", "action": "submit"})
        assert r.status_code == 400

    def test_approve_locks_and_reopen(self, h):
        # Use a scratch POV
        pov = {"entity": "E100", "division": "D40", "scenario": "BUD", "version": "V1"}
        try:
            # submit → under_review
            r = requests.post(f"{API}/epbcs/approvals/action", headers=h,
                              json={"pov": pov, "section": "workforce", "action": "submit"})
            assert r.status_code == 200, r.text
            # approve → approved
            r = requests.post(f"{API}/epbcs/approvals/action", headers=h,
                              json={"pov": pov, "section": "workforce", "action": "approve"})
            assert r.status_code == 200, r.text

            # Now try to create employee in that POV → 423
            emp_payload = {"pov": pov, "code": "TEST_LOCK", "name": "Locked",
                           "grade": "G1", "position": "P01", "category": "Permanent",
                           "monthly": {"60100": 100}}
            r = requests.post(f"{API}/epbcs/employees", headers=h, json=emp_payload)
            assert r.status_code == 423, f"Expected 423 (locked), got {r.status_code}"

            hire_payload = {"pov": pov, "grade": "G1", "position": "P01",
                            "category": "Permanent", "headcounts": 1,
                            "start_month": "2027-06-01"}
            r = requests.post(f"{API}/epbcs/new-hires", headers=h, json=hire_payload)
            assert r.status_code == 423
        finally:
            # ALWAYS reopen so nothing stays locked
            requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "workforce", "action": "reopen"})

    def test_capex_lock(self, h):
        pov = {"entity": "E100", "division": "D41", "scenario": "BUD", "version": "V1"}
        try:
            requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "capex", "action": "submit"})
            requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "capex", "action": "approve"})
            r = requests.post(f"{API}/epbcs/projects", headers=h, json={
                "pov": pov, "cost_centre": "CC200", "asset_category": "AC10",
                "name": "TEST_LOCK_PROJ"})
            assert r.status_code == 423, f"Expected 423, got {r.status_code} {r.text}"
        finally:
            requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "capex", "action": "reopen"})

    def test_revenue_lock(self, h):
        pov = {"entity": "E100", "division": "D42", "scenario": "BUD", "version": "V1"}
        try:
            requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "revenue", "action": "submit"})
            requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "revenue", "action": "approve"})
            r = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
                "pov": pov, "form": "revenue_other", "account": "40900",
                "month": "2027-01", "value": 1234})
            assert r.status_code == 423, f"Expected 423, got {r.status_code}"
        finally:
            requests.post(f"{API}/epbcs/approvals/action", headers=h,
                          json={"pov": pov, "section": "revenue", "action": "reopen"})


# ---------------- Dashboard ----------------

class TestDashboard:
    def test_dashboard_d30(self, h):
        r = requests.post(f"{API}/epbcs/dashboard", headers=h, json={"pov": POV_D30})
        assert r.status_code == 200, r.text
        d = r.json()
        kpis = d.get("kpis") or {}
        for key in ("revenue", "opex", "workforce", "capex", "depreciation",
                    "net_income", "headcount", "new_headcount"):
            assert key in kpis, f"missing kpi '{key}': {list(kpis.keys())}"
        assert kpis["headcount"] == 5
        assert kpis["new_headcount"] == 3
        series = d.get("series") or {}
        # 24-month series
        # get any timeseries
        found = False
        for _k, v in series.items() if isinstance(series, dict) else []:
            if isinstance(v, list) and len(v) == 24:
                found = True
                break
        assert found or len(series) > 0, f"missing 24-month series: {series}"

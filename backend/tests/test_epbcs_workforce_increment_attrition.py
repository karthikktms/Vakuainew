"""EPBCS Phase 4 — NEW Workforce forms: Increment Assumptions (wf_increment)
and Employee Attrition / Notice Period (wf_attrition).

Covers: forms catalog entries + ordering, employees/list with form scoping,
increment endpoint validation + effect on workforce-review, attrition endpoint
validation + effect on workforce-review, budget-cycle window sanity.
Cleans up (increment_pct=0 / serving_notice=false) after each test.
"""
import os

import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
base_url = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")
if not base_url:
    raise RuntimeError("REACT_APP_BACKEND_URL missing")
BASE_URL = base_url.rstrip("/")

ADMIN = {"email": "admin@digitrans.partners", "password": "Karthik2030$"}
POV = {"entity": "E100", "division": "D30", "scenario": "BUD", "version": "V1"}
EMP = "EMP001"


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=60)
    if r.status_code != 200:
        pytest.fail(f"Admin login failed {r.status_code}: {r.text[:300]}")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers.update({"Authorization": f"Bearer {tok}"})
    return s


def _employees(client, form="wf_existing"):
    r = client.post(f"{BASE_URL}/api/epbcs/employees/list",
                    json={"pov": POV, "form": form}, timeout=60)
    assert r.status_code == 200, r.text[:300]
    return r.json()


def _emp(client, form="wf_existing", code=EMP):
    data = _employees(client, form)
    e = next((x for x in data["employees"] if x["employee_code"] == code), None)
    assert e, f"{code} not found for POV {POV} (seed demo workforce first)"
    return data, e


def _review(client):
    r = client.post(f"{BASE_URL}/api/epbcs/workforce-review", json={"pov": POV}, timeout=60)
    assert r.status_code == 200, r.text[:300]
    return r.json()


def _reset(client, eid):
    client.post(f"{BASE_URL}/api/epbcs/employees/increment",
                json={"id": eid, "increment_pct": 0, "effective_from": "", "comments": ""}, timeout=60)
    client.post(f"{BASE_URL}/api/epbcs/employees/attrition",
                json={"id": eid, "serving_notice": False, "last_working_date": "", "comments": ""}, timeout=60)


@pytest.fixture(scope="module", autouse=True)
def cleanup(client):
    yield
    _, e = _emp(client)
    _reset(client, e["id"])


# ---------------------------------------------------------------- catalog ---
class TestFormsCatalog:
    def test_new_forms_present_and_ordered(self, client):
        r = client.get(f"{BASE_URL}/api/epbcs/forms", timeout=60)
        assert r.status_code == 200, r.text[:300]
        forms = r.json()["forms"]
        wf = [f for f in forms if f.get("section") == "workforce"]
        keys = [f["key"] for f in wf]
        assert keys[:2] == ["wf_increment", "wf_attrition"], keys
        assert keys[2] == "wf_existing", keys
        by = {f["key"]: f for f in wf}
        assert by["wf_increment"]["label"] == "Increment Assumptions"
        assert by["wf_attrition"]["label"] == "Employee Attrition / Notice Period"
        for k in ("wf_increment", "wf_attrition"):
            assert by[k]["phase"] == 4 and by[k]["kind"] == "input"


# ------------------------------------------------------------ budget cycle ---
class TestBudgetCycle:
    def test_cycle_window_2027_2028(self, client):
        r = client.get(f"{BASE_URL}/api/epbcs/settings", timeout=60)
        assert r.status_code == 200, r.text[:300]
        s = r.json()
        assert s.get("budget_start") == "2027-01", s
        assert s.get("budget_end") == "2028-12", s
        assert s.get("actuals_through") == "2026-07", s

    def test_workforce_months_follow_cycle(self, client):
        d = _employees(client)
        assert d["months"][0] == "2027-01"
        assert d["months"][-1] == "2028-12"
        assert len(d["months"]) == 24


# ----------------------------------------------------------- list scoping ---
class TestEmployeeListForms:
    def test_same_data_for_all_three_forms(self, client):
        base = _employees(client, "wf_existing")["employees"]
        for form in ("wf_increment", "wf_attrition"):
            d = _employees(client, form)
            assert d["perm"] in ("input", "full")
            assert len(d["employees"]) == len(base)
            assert {e["employee_code"] for e in d["employees"]} == \
                   {e["employee_code"] for e in base}

    def test_monthly_total_is_baseline(self, client):
        _, e = _emp(client, "wf_increment")
        assert e["monthly_total"] == round(sum(float(v or 0) for v in e["monthly"].values()), 2)
        assert e["monthly_total"] > 0


# -------------------------------------------------------------- increment ---
class TestIncrement:
    def test_validation_pct_without_effective_from(self, client):
        _, e = _emp(client, "wf_increment")
        r = client.post(f"{BASE_URL}/api/epbcs/employees/increment",
                        json={"id": e["id"], "increment_pct": 10, "effective_from": ""}, timeout=60)
        assert r.status_code == 400, r.text[:300]
        assert "Effective From" in r.json().get("detail", "")

    def test_validation_negative_pct(self, client):
        _, e = _emp(client, "wf_increment")
        r = client.post(f"{BASE_URL}/api/epbcs/employees/increment",
                        json={"id": e["id"], "increment_pct": -5, "effective_from": "2027-06-01"}, timeout=60)
        assert r.status_code == 400, r.text[:300]

    def test_unknown_employee_404(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/employees/increment",
                        json={"id": "does-not-exist", "increment_pct": 0}, timeout=60)
        assert r.status_code == 404, r.text[:300]

    def test_increment_step_up_in_review(self, client):
        _, e = _emp(client, "wf_increment")
        eid = e["id"]
        acct = sorted(e["monthly"].keys())[0]
        before = _review(client)
        row_b = next(r for r in before["rows"] if r["account"] == acct)
        base_by_month = dict(row_b["existing"])

        eff = "2027-06-15"
        r = client.post(f"{BASE_URL}/api/epbcs/employees/increment",
                        json={"id": eid, "increment_pct": 10, "effective_from": eff,
                              "comments": "TEST_increment"}, timeout=60)
        assert r.status_code == 200, r.text[:300]

        # persisted
        _, e2 = _emp(client, "wf_increment")
        assert e2["increment_pct"] == 10
        assert e2["increment_effective_from"] == eff
        assert e2["increment_comments"] == "TEST_increment"
        # raw employee list stays on baseline
        assert e2["monthly_total"] == e["monthly_total"]

        after = _review(client)
        row_a = next(r for r in after["rows"] if r["account"] == acct)
        emp_base = float(e["monthly"][acct])
        for m in after["months"]:
            expected = base_by_month[m] + (emp_base * 0.10 if m >= "2027-06" else 0)
            assert abs(row_a["existing"][m] - expected) < 0.05, \
                f"{m}: got {row_a['existing'][m]} expected {expected}"
        # flat before, stepped after
        assert row_a["existing"]["2027-05"] < row_a["existing"]["2027-06"]

        # revert
        r = client.post(f"{BASE_URL}/api/epbcs/employees/increment",
                        json={"id": eid, "increment_pct": 0, "effective_from": "", "comments": ""}, timeout=60)
        assert r.status_code == 200
        rev = _review(client)
        row_r = next(r for r in rev["rows"] if r["account"] == acct)
        for m in rev["months"]:
            assert abs(row_r["existing"][m] - base_by_month[m]) < 0.01, m


# -------------------------------------------------------------- attrition ---
class TestAttrition:
    def test_validation_serving_without_lwd(self, client):
        _, e = _emp(client, "wf_attrition")
        r = client.post(f"{BASE_URL}/api/epbcs/employees/attrition",
                        json={"id": e["id"], "serving_notice": True, "last_working_date": ""}, timeout=60)
        assert r.status_code == 400, r.text[:300]
        assert "Last Working Date" in r.json().get("detail", "")

    def test_unknown_employee_404(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/employees/attrition",
                        json={"id": "nope", "serving_notice": False}, timeout=60)
        assert r.status_code == 404, r.text[:300]

    def test_attrition_zeroes_months_after_lwd(self, client):
        _, e = _emp(client, "wf_attrition")
        eid = e["id"]
        acct = sorted(e["monthly"].keys())[0]
        before = _review(client)
        row_b = next(r for r in before["rows"] if r["account"] == acct)
        base_by_month = dict(row_b["existing"])
        emp_base = float(e["monthly"][acct])

        lwd = "2027-08-31"
        r = client.post(f"{BASE_URL}/api/epbcs/employees/attrition",
                        json={"id": eid, "serving_notice": True, "last_working_date": lwd,
                              "comments": "TEST_attrition"}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        _, e2 = _emp(client, "wf_attrition")
        assert e2["serving_notice"] is True
        assert e2["last_working_date"] == lwd

        after = _review(client)
        row_a = next(r for r in after["rows"] if r["account"] == acct)
        for m in after["months"]:
            expected = base_by_month[m] - (emp_base if m > "2027-08" else 0)
            assert abs(row_a["existing"][m] - expected) < 0.05, \
                f"{m}: got {row_a['existing'][m]} expected {expected}"

        # revert clears LWD too
        r = client.post(f"{BASE_URL}/api/epbcs/employees/attrition",
                        json={"id": eid, "serving_notice": False, "last_working_date": "", "comments": ""}, timeout=60)
        assert r.status_code == 200
        _, e3 = _emp(client, "wf_attrition")
        assert e3["serving_notice"] is False
        assert e3["last_working_date"] == ""
        rev = _review(client)
        row_r = next(r for r in rev["rows"] if r["account"] == acct)
        for m in rev["months"]:
            assert abs(row_r["existing"][m] - base_by_month[m]) < 0.01, m

    def test_increment_and_attrition_combined(self, client):
        """Increment from 2027-06, LWD 2027-08 -> raised Jun-Aug, zero from Sep."""
        _, e = _emp(client, "wf_attrition")
        eid = e["id"]
        acct = sorted(e["monthly"].keys())[0]
        base = _review(client)
        base_by_month = dict(next(r for r in base["rows"] if r["account"] == acct)["existing"])
        emp_base = float(e["monthly"][acct])
        try:
            assert client.post(f"{BASE_URL}/api/epbcs/employees/increment",
                               json={"id": eid, "increment_pct": 10,
                                     "effective_from": "2027-06-01"}, timeout=60).status_code == 200
            assert client.post(f"{BASE_URL}/api/epbcs/employees/attrition",
                               json={"id": eid, "serving_notice": True,
                                     "last_working_date": "2027-08-31"}, timeout=60).status_code == 200
            after = _review(client)
            row = next(r for r in after["rows"] if r["account"] == acct)
            assert abs(row["existing"]["2027-05"] - base_by_month["2027-05"]) < 0.05
            assert abs(row["existing"]["2027-07"] - (base_by_month["2027-07"] + emp_base * 0.10)) < 0.05
            assert abs(row["existing"]["2027-09"] - (base_by_month["2027-09"] - emp_base)) < 0.05
        finally:
            _reset(client, eid)

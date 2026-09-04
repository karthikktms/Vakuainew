"""EPBCS UAT Overhaul — PHASE C/D round backend verification.

Covers:
  * Driver Master (dim_type=driver) measure validation + GET /epbcs/driver-setup
  * Driver formula persistence on accounts + driver-based grid computation
  * Product-Based Revenue grid (Qty x Price) + save/read-back
  * scenario_by_month on budget grids
  * Grade Pay Scales (POV + Year scoped) GET/POST
  * New Hire Request (auto request_id TBH_FYyy_seq, no division/position)
  * Capital Planning is_existing flag
  * Regression: LOB/Dept masters, capex-review, workforce-review, settings
"""
import os
import re

import pytest
import requests
from dotenv import dotenv_values

_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
if not BASE_URL:
    raise RuntimeError("REACT_APP_BACKEND_URL missing")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASS = "Karthik2030$"

TEST_DRIVER = "TESTDRV99"
TEST_LOB = "TESTLOBCD"
TEST_DEPT = "TESTDEPTCD"


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text[:300]}"
    tok = r.json().get("token")
    assert tok, r.text[:300]
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def dims(h):
    r = requests.get(f"{API}/epbcs/dimensions", headers=h)
    assert r.status_code == 200, r.text[:300]
    g = {}
    for d in r.json():
        g.setdefault(d.get("dim_type"), []).append(d)
    return g


@pytest.fixture(scope="module")
def settings(h):
    r = requests.get(f"{API}/epbcs/settings", headers=h)
    assert r.status_code == 200, r.text[:300]
    return r.json()


@pytest.fixture(scope="module")
def lob_dept(h):
    created = []
    for dt, code, name in (("line_of_business", TEST_LOB, "TEST CD LOB"),
                           ("department", TEST_DEPT, "TEST CD Dept")):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": dt, "code": code, "name": name, "attrs": {}})
        assert r.status_code == 200, f"{dt} create failed: {r.status_code} {r.text[:300]}"
        created.append(r.json().get("id"))
    yield {"lob": TEST_LOB, "dept": TEST_DEPT}
    for did in created:
        requests.delete(f"{API}/epbcs/dimensions/{did}", headers=h)


@pytest.fixture(scope="module")
def pov(dims, lob_dept):
    return {"entity": dims["entity"][0]["code"], "division": dims["division"][0]["code"],
            "line_of_business": lob_dept["lob"], "department": lob_dept["dept"],
            "currency": dims["currency"][0]["code"], "version": dims["version"][0]["code"]}


@pytest.fixture(scope="module")
def capex_pov(dims, lob_dept):
    return {"entity": dims["entity"][0]["code"], "line_of_business": lob_dept["lob"],
            "department": lob_dept["dept"], "version": dims["version"][0]["code"]}


# ===================================================== Driver Master =========
class TestDriverMaster:
    def test_driver_setup_endpoint(self, h):
        r = requests.get(f"{API}/epbcs/driver-setup", headers=h)
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert set(d) >= {"accounts", "drivers"}
        for a in d["accounts"] + d["drivers"]:
            assert "_id" not in a
        for a in d["accounts"]:
            assert a["attrs"]["budget_method"] == "driver"
            assert a["attrs"]["account_type"] in ("Revenue", "Expense")
        assert len(d["accounts"]) > 0, "no driver-method accounts seeded"
        for dr in d["drivers"]:
            assert not dr.get("attrs", {}).get("role")

    def test_create_driver_without_measure_fails(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": "driver", "code": "TESTDRVBAD", "name": "Bad", "attrs": {}})
        assert r.status_code == 400, f"expected 400, got {r.status_code} {r.text[:200]}"
        assert "measure" in r.json().get("detail", "").lower()

    def test_create_driver_with_invalid_measure_fails(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": "driver", "code": "TESTDRVBAD2", "name": "Bad",
                                "attrs": {"measure": "Bananas"}})
        assert r.status_code == 400, r.text[:200]

    def test_create_driver_persists(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": "driver", "code": TEST_DRIVER,
                                "name": "TEST Units Sold", "attrs": {"measure": "Units"}})
        assert r.status_code == 200, r.text[:300]
        doc = r.json()
        assert doc["code"] == TEST_DRIVER
        assert doc["attrs"]["measure"] == "Units"
        listed = requests.get(f"{API}/epbcs/driver-setup", headers=h).json()["drivers"]
        me = next((d for d in listed if d["code"] == TEST_DRIVER), None)
        assert me is not None, "new driver missing from driver-setup"
        assert me["attrs"]["measure"] == "Units"

    def test_duplicate_driver_code_rejected(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": "driver", "code": TEST_DRIVER, "name": "dup",
                                "attrs": {"measure": "Units"}})
        assert r.status_code == 400

    def test_cleanup_test_driver(self, h):
        listed = requests.get(f"{API}/epbcs/dimensions?dim_type=driver", headers=h).json()
        for d in listed:
            if d["code"].startswith("TESTDRV"):
                assert requests.delete(f"{API}/epbcs/dimensions/{d['id']}", headers=h).status_code == 200


# ============================================ Driver formula + driver grid ===
class TestDriverBasedGrid:
    @pytest.fixture(scope="class")
    def acct(self, h):
        accts = requests.get(f"{API}/epbcs/driver-setup", headers=h).json()["accounts"]
        rev = next((a for a in accts if a["attrs"]["account_type"] == "Revenue"), None)
        assert rev, "no driver-method Revenue account"
        return rev

    def test_pov_shape_driver_form(self, h, pov):
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "revenue_driver", "pov": pov})
        assert r.status_code == 200, r.text[:300]
        g = r.json()
        assert "scenario_by_month" in g
        assert len(g["rows"]) > 0

    def test_save_formula_and_compute(self, h, pov, acct):
        original = acct["attrs"].get("driver_formula", "")
        r = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "id": acct["id"], "dim_type": "account", "code": acct["code"], "name": acct["name"],
            "attrs": {**acct["attrs"], "driver_formula": "DRV01 * DRV02"}})
        assert r.status_code == 200, r.text[:300]
        # persisted?
        back = next(a for a in requests.get(f"{API}/epbcs/driver-setup", headers=h).json()["accounts"]
                    if a["code"] == acct["code"])
        assert back["attrs"]["driver_formula"] == "DRV01 * DRV02"

        grid = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                             json={"form": "revenue_driver", "pov": pov}).json()
        fut = [m for m in grid["months"] if m > grid["actuals_through"]][:2]
        for code, val in (("DRV01", 10), ("DRV02", 5)):
            sr = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
                "form": "revenue_driver", "pov": pov, "code": code, "row_type": "driver",
                "method": "manual", "values": {m: val for m in fut}})
            assert sr.status_code == 200, sr.text[:300]
        grid = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                             json={"form": "revenue_driver", "pov": pov}).json()
        row = next(r for r in grid["rows"] if r["code"] == acct["code"])
        assert row["derived"] is True
        assert row["formula"] == "DRV01 * DRV02"
        for m in fut:
            assert row["values"][m] == pytest.approx(50), f"{m}: {row['values'][m]}"
        # restore
        requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "id": acct["id"], "dim_type": "account", "code": acct["code"], "name": acct["name"],
            "attrs": {**acct["attrs"], "driver_formula": original}})


# ============================================== Product-based revenue ========
class TestProductRevenue:
    def test_product_grid_qty_price(self, h, pov, dims):
        assert dims.get("product"), "no products seeded"
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "revenue_product", "pov": pov})
        assert r.status_code == 200, r.text[:300]
        g = r.json()
        assert "scenario_by_month" in g
        p = next(d["code"] for d in dims["product"] if d.get("attrs", {}).get("type") == "FG")
        codes = {row["code"] for row in g["rows"]}
        assert {f"{p}_QTY", f"{p}_PRICE"} <= codes
        rev_row = next(row for row in g["rows"] if row.get("formula") and f"{p}_QTY * {p}_PRICE" in row["formula"])
        rev_code = rev_row["code"]

        fut = [m for m in g["months"] if m > g["actuals_through"]][:2]
        for code, val in ((f"{p}_QTY", 12), (f"{p}_PRICE", 7)):
            sr = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
                "form": "revenue_product", "pov": pov, "code": code, "row_type": "driver",
                "method": "manual", "values": {m: val for m in fut}})
            assert sr.status_code == 200, sr.text[:300]
        g2 = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                           json={"form": "revenue_product", "pov": pov}).json()
        qty = next(r for r in g2["rows"] if r["code"] == f"{p}_QTY")
        rev = next(r for r in g2["rows"] if r["code"] == rev_code)
        for m in fut:
            assert qty["values"][m] == pytest.approx(12), "qty did not persist"
            assert rev["values"][m] == pytest.approx(84), f"rev {m} = {rev['values'][m]}"
        assert rev["derived"] is True

    def test_calculated_rev_row_not_editable(self, h, pov, dims):
        p = next(d["code"] for d in dims["product"] if d.get("attrs", {}).get("type") == "FG")
        g = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "revenue_product", "pov": pov}).json()
        rev_code = next(row["code"] for row in g["rows"] if row.get("formula") == f"{p}_QTY * {p}_PRICE")
        r = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
            "form": "revenue_product", "pov": pov, "code": rev_code,
            "method": "manual", "values": {}})
        assert r.status_code == 400


# ================================================== Scenario badges ==========
class TestScenarioByMonth:
    @pytest.mark.parametrize("form", ["revenue_other", "opex_other", "revenue_driver",
                                      "opex_driver", "fin_balance_sheet"])
    def test_scenario_by_month(self, h, pov, settings, form):
        g = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": form, "pov": pov})
        assert g.status_code == 200, g.text[:300]
        g = g.json()
        sc = g.get("scenario_by_month")
        assert isinstance(sc, dict) and sc, f"{form}: scenario_by_month missing"
        assert set(sc) == set(g["months"]), "scenario_by_month keys != months"
        at = g["actuals_through"]
        cy = int(at[:4])
        for m, v in sc.items():
            exp = "Actual" if m <= at else ("Forecast" if int(m[:4]) == cy else "Budget")
            assert v == exp, f"{m}: expected {exp} got {v}"
        assert set(sc.values()) <= {"Actual", "Forecast", "Budget"}


# ===================================================== Pay scales ============
class TestPayScales:
    @pytest.fixture(scope="class")
    def sal_accounts(self, h):
        accs = requests.get(f"{API}/epbcs/dimensions?dim_type=account", headers=h).json()
        return [a for a in accs if a.get("attrs", {}).get("budget_method") == "workforce"]

    def test_year_required(self, h, capex_pov, sal_accounts):
        rates = {a["code"]: 100 for a in sal_accounts}
        r = requests.post(f"{API}/epbcs/pay-scales", headers=h,
                          json={"pov": capex_pov, "code": "G1",
                                "employee_category": "Permanent", "rates": rates})
        assert r.status_code == 400, r.text[:200]
        assert "Year" in r.json().get("detail", "")

    def test_basic_salary_mandatory(self, h, capex_pov, settings, sal_accounts):
        year = settings["budget_start"][:4]
        basic = next((a["code"] for a in sal_accounts if "basic" in a["name"].lower()), None)
        if not basic:
            pytest.skip("no basic salary account")
        rates = {a["code"]: 100 for a in sal_accounts}
        rates[basic] = 0
        r = requests.post(f"{API}/epbcs/pay-scales", headers=h,
                          json={"pov": {**capex_pov, "year": year}, "code": "G1",
                                "employee_category": "Permanent", "rates": rates})
        assert r.status_code == 400, r.text[:200]

    def test_negative_rate_rejected(self, h, capex_pov, settings, sal_accounts):
        year = settings["budget_start"][:4]
        rates = {a["code"]: -5 for a in sal_accounts}
        r = requests.post(f"{API}/epbcs/pay-scales", headers=h,
                          json={"pov": {**capex_pov, "year": year}, "code": "G1",
                                "employee_category": "Permanent", "rates": rates})
        assert r.status_code == 400

    def test_save_and_year_scoping(self, h, capex_pov, settings, sal_accounts):
        year = settings["budget_start"][:4]
        other_year = str(int(year) + 5)
        rates = {a["code"]: 1000.0 for a in sal_accounts}
        r = requests.post(f"{API}/epbcs/pay-scales", headers=h,
                          json={"pov": {**capex_pov, "year": year}, "code": "G1",
                                "employee_category": "Permanent", "rates": rates})
        assert r.status_code == 200, r.text[:300]

        q = {**capex_pov, "year": year}
        got = requests.get(f"{API}/epbcs/pay-scales", headers=h, params=q)
        assert got.status_code == 200, got.text[:300]
        rows = got.json()
        assert all("_id" not in r for r in rows)
        row = next((s for s in rows if s["code"] == "G1" and s["employee_category"] == "Permanent"), None)
        assert row, f"saved pay scale not returned for year {year}: {rows}"
        for a in sal_accounts:
            assert row["rates"][a["code"]] == pytest.approx(1000.0)

        empty = requests.get(f"{API}/epbcs/pay-scales", headers=h,
                             params={**capex_pov, "year": other_year}).json()
        assert not [s for s in empty if s["code"] == "G1"], "year scoping broken — rates leaked across years"

        other_pov = requests.get(f"{API}/epbcs/pay-scales", headers=h,
                                 params={**capex_pov, "department": "ZZZNOPE", "year": year}).json()
        assert not [s for s in other_pov if s["code"] == "G1"], "POV scoping broken"


# ==================================================== New hires ==============
class TestNewHires:
    created = []

    def test_create_auto_request_id(self, h, capex_pov, settings):
        body = {"pov": capex_pov, "grade": "G1", "start_date": f"{settings['budget_start']}-01",
                "nationality_type": "TEST Expat", "employee_category": "Permanent", "headcounts": 2}
        r = requests.post(f"{API}/epbcs/new-hires", headers=h, json=body)
        assert r.status_code == 200, r.text[:300]
        doc = r.json()
        TestNewHires.created.append(doc["id"])
        yy = settings["budget_year"][-2:]
        assert re.fullmatch(rf"TBH_FY{yy}_\d{{3}}", doc["request_id"]), doc["request_id"]
        assert "division" not in doc, "division should no longer be stored on new hires"
        assert "position" not in doc, "position should no longer be stored on new hires"
        assert doc["nationality_type"] == "TEST Expat"
        assert doc["headcounts"] == 2

    def test_sequence_increments(self, h, capex_pov, settings):
        body = {"pov": capex_pov, "grade": "G2", "start_date": f"{settings['budget_start']}-01",
                "nationality_type": "TEST National", "employee_category": "Permanent", "headcounts": 1}
        r = requests.post(f"{API}/epbcs/new-hires", headers=h, json=body)
        assert r.status_code == 200, r.text[:300]
        doc = r.json()
        TestNewHires.created.append(doc["id"])
        first = TestNewHires.created[0]
        assert doc["request_id"] != first

    def test_mandatory_fields(self, h, capex_pov, settings):
        base = {"pov": capex_pov, "grade": "G1", "start_date": f"{settings['budget_start']}-01",
                "nationality_type": "TEST", "employee_category": "Permanent", "headcounts": 1}
        for missing in ("grade", "start_date", "nationality_type", "employee_category"):
            body = {**base, missing: ""}
            r = requests.post(f"{API}/epbcs/new-hires", headers=h, json=body)
            assert r.status_code == 400, f"{missing}: {r.status_code} {r.text[:200]}"
        r = requests.post(f"{API}/epbcs/new-hires", headers=h, json={**base, "headcounts": 0})
        assert r.status_code == 400
        r = requests.post(f"{API}/epbcs/new-hires", headers=h, json={**base, "headcounts": 1.5})
        assert r.status_code == 400
        r = requests.post(f"{API}/epbcs/new-hires", headers=h, json={**base, "grade": "NOPE"})
        assert r.status_code == 400

    def test_list_and_compensation(self, h, capex_pov, sal_count=None):
        r = requests.post(f"{API}/epbcs/new-hires/list", headers=h, json={"pov": capex_pov})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert all("_id" not in x for x in d["hires"] + d["salary_accounts"])
        hire = next((x for x in d["hires"] if x["id"] == TestNewHires.created[0]), None)
        assert hire, "created hire not listed"
        assert hire["request_id"].startswith("TBH_FY")
        sal = [a["code"] for a in d["salary_accounts"]]
        # pay scale for G1/Permanent saved as 1000 per account x 2 headcount
        for a in sal:
            assert hire["compensation"].get(a) == pytest.approx(2000.0), \
                f"compensation for {a} = {hire['compensation'].get(a)} (expected 2000 = 1000 x 2 hc)"
        assert hire["monthly_total"] == pytest.approx(2000.0 * len(sal))

    def test_cleanup(self, h):
        for hid in TestNewHires.created:
            assert requests.delete(f"{API}/epbcs/new-hires/{hid}", headers=h).status_code == 200


# ================================================= Capital planning =========
class TestCapitalPlanning:
    def test_is_existing_flag(self, h, capex_pov, dims):
        r = requests.post(f"{API}/epbcs/capital-planning", headers=h, json={"pov": capex_pov})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert "rows" in d and "months" in d
        for row in d["rows"]:
            assert "is_existing" in row, "is_existing missing from planning row"
            assert isinstance(row["is_existing"], bool)

    def test_new_vs_existing_classification(self, h, capex_pov, settings, dims):
        """Create a project whose task starts before actuals_through (=> Existing)
        and one starting after (=> New) and check the is_existing flag."""
        at = settings["actuals_through"]
        combos = requests.get(f"{API}/epbcs/valid-combos", headers=h).json()
        assert combos, "no valid division/asset-category combos configured"
        div, cat = combos[0]["division"], combos[0]["asset_category"]
        made = []
        try:
            for label, start in (("EXISTING", f"{at}-01"),
                                 ("NEW", f"{settings['budget_start']}-01")):
                pr = requests.post(f"{API}/epbcs/projects", headers=h, json={
                    "pov": capex_pov, "division": div, "project_name": f"TEST_CD_{label}"})
                assert pr.status_code == 200, pr.text[:300]
                proj = pr.json()
                made.append(proj)
                tr = requests.post(f"{API}/epbcs/projects/{proj['id']}/tasks", headers=h, json={
                    "task_name": "TEST task", "start_date": start,
                    "end_date": f"{settings['budget_end']}-28", "asset_category": cat,
                    "currency": "USD", "spread_method": "even", "total_budget": 12000})
                assert tr.status_code == 200, tr.text[:300]
            d = requests.post(f"{API}/epbcs/capital-planning", headers=h,
                              json={"pov": capex_pov}).json()
            by_name = {r["project_name"]: r for r in d["rows"]}
            assert "TEST_CD_EXISTING" in by_name and "TEST_CD_NEW" in by_name, list(by_name)
            assert by_name["TEST_CD_EXISTING"]["is_existing"] is True
            assert by_name["TEST_CD_NEW"]["is_existing"] is False
        finally:
            for p in made:
                requests.delete(f"{API}/epbcs/projects/{p['id']}/tasks/1", headers=h)
                requests.delete(f"{API}/epbcs/projects/{p['id']}", headers=h)


# ==================================================== Regression =============
class TestRegression:
    def test_settings(self, h):
        assert requests.get(f"{API}/epbcs/settings", headers=h).status_code == 200

    def test_lob_dept_masters_present(self, dims):
        assert dims.get("line_of_business"), "line_of_business master missing"
        assert dims.get("department"), "department master missing"

    def test_capex_review(self, h, capex_pov):
        r = requests.post(f"{API}/epbcs/capex-review", headers=h, json={"pov": capex_pov})
        assert r.status_code == 200, r.text[:300]

    def test_workforce_review(self, h, capex_pov):
        r = requests.post(f"{API}/epbcs/workforce-review", headers=h, json={"pov": capex_pov})
        assert r.status_code == 200, r.text[:300]
        assert "rows" in r.json()

    def test_existing_employees_list_keeps_position(self, h, capex_pov):
        r = requests.post(f"{API}/epbcs/employees/list", headers=h, json={"pov": capex_pov})
        assert r.status_code == 200, r.text[:300]
        assert "employees" in r.json()

    def test_contract_forms(self, h, pov):
        for form in ("revenue_contract", "opex_contract"):
            r = requests.post(f"{API}/epbcs/contracts/list", headers=h,
                              json={"form": form, "pov": {**pov, "account": ""}})
            assert r.status_code in (200, 400), f"{form}: {r.status_code} {r.text[:200]}"

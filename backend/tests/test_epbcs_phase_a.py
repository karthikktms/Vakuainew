"""EPBCS UAT Overhaul — PHASE A (Foundation) backend verification.

Covers:
  * Masters: cost_centre dim_type purged/rejected, line_of_business + department
    dim_types accepted & CRUD-able, versions list contains only V1.
  * Budget POV: entity/division/line_of_business/department/currency/version
    (no cost_centre, no scenario) for revenue_other, revenue_driver,
    opex_other, opex_driver, fin_balance_sheet + save/read-back persistence.
  * Contracts: POV shape (entity/division/account/line_of_business/department/version).
  * CapEx: CAPEX_POV = entity/line_of_business/department/version; project &
    asset creation use `division` and generate <Div>_FY<yy>_<seq> codes;
    valid-combos keyed on division; capex-review returns division.
  * Excel templates: header labels for capex-wbs & budget templates.
  * Regression: settings, dashboard KPIs, workforce, material/fuel/fleet grids,
    approvals list.
"""
import io
import os
import re

import pytest
import requests
from dotenv import dotenv_values
from openpyxl import load_workbook

_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
if not BASE_URL:
    raise RuntimeError("REACT_APP_BACKEND_URL missing")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASS = "Karthik2030$"

TEST_LOB = "TESTLOB1"
TEST_DEPT = "TESTDEPT1"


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
def lob_dept(h):
    """Create LOB + Department masters (they start empty by design)."""
    created = []
    for dt, code, name in (("line_of_business", TEST_LOB, "TEST Consumer Banking"),
                           ("department", TEST_DEPT, "TEST Finance")):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": dt, "code": code, "name": name, "attrs": {}})
        assert r.status_code == 200, f"{dt} create failed: {r.status_code} {r.text[:300]}"
        created.append(r.json().get("id"))
    yield {"lob": TEST_LOB, "dept": TEST_DEPT, "ids": created}
    for did in created:
        if did:
            requests.delete(f"{API}/epbcs/dimensions/{did}", headers=h)


@pytest.fixture(scope="module")
def pov(h, dims, lob_dept):
    ent = dims["entity"][0]["code"]
    div = next((d["code"] for d in dims.get("division", []) if d["code"] == "D30"),
               dims["division"][0]["code"])
    cur = dims["currency"][0]["code"]
    return {"entity": ent, "division": div, "line_of_business": lob_dept["lob"],
            "department": lob_dept["dept"], "currency": cur, "version": "V1"}


# --------------------------------------------------------------------------
# Masters
# --------------------------------------------------------------------------
class TestMasters:
    def test_no_cost_centre_members_remain(self, dims):
        assert "cost_centre" not in dims, \
            f"cost_centre members still present: {[d['code'] for d in dims['cost_centre']]}"

    def test_cost_centre_dim_type_rejected(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": "cost_centre", "code": "TESTCC", "name": "TEST CC"})
        assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text[:200]}"

    def test_versions_only_v1(self, dims):
        codes = sorted(d["code"] for d in dims.get("version", []))
        assert codes == ["V1"], f"expected only V1, got {codes}"
        v1 = dims["version"][0]
        assert v1["name"] == "Working", v1

    def test_lob_and_dept_created_and_persisted(self, h, lob_dept):
        r = requests.get(f"{API}/epbcs/dimensions", headers=h)
        assert r.status_code == 200
        data = r.json()
        lob = next((d for d in data if d["dim_type"] == "line_of_business" and d["code"] == TEST_LOB), None)
        dept = next((d for d in data if d["dim_type"] == "department" and d["code"] == TEST_DEPT), None)
        assert lob is not None, "line_of_business member not persisted"
        assert dept is not None, "department member not persisted"
        assert lob["name"] == "TEST Consumer Banking"
        assert dept["name"] == "TEST Finance"
        assert "_id" not in lob and "_id" not in dept

    def test_lob_update_and_delete(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": "line_of_business", "code": "TESTLOB2", "name": "TEST Wholesale"})
        assert r.status_code == 200, r.text[:300]
        did = r.json()["id"]
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"id": did, "dim_type": "line_of_business",
                                "code": "TESTLOB2", "name": "TEST Wholesale Renamed"})
        assert r.status_code == 200, r.text[:300]
        got = next(d for d in requests.get(f"{API}/epbcs/dimensions", headers=h).json()
                   if d["code"] == "TESTLOB2")
        assert got["name"] == "TEST Wholesale Renamed"
        assert requests.delete(f"{API}/epbcs/dimensions/{did}", headers=h).status_code == 200
        assert not [d for d in requests.get(f"{API}/epbcs/dimensions", headers=h).json()
                    if d["code"] == "TESTLOB2"]


# --------------------------------------------------------------------------
# Budget grid POV (revenue_other/driver, opex_other/driver, fin_balance_sheet)
# --------------------------------------------------------------------------
GRID_FORMS = ["revenue_other", "revenue_driver", "opex_other", "opex_driver", "fin_balance_sheet"]


class TestBudgetGridPov:
    @pytest.mark.parametrize("form", GRID_FORMS)
    def test_grid_loads_for_new_pov(self, h, pov, form):
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h, json={"form": form, "pov": pov})
        assert r.status_code == 200, f"{form}: {r.status_code} {r.text[:300]}"
        d = r.json()
        assert isinstance(d.get("rows"), list), d
        assert isinstance(d.get("months"), list) and d["months"], d
        assert d.get("perm") in ("read", "input", "full"), d

    def test_save_and_read_back_value(self, h, pov):
        form = "revenue_other"
        g = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": form, "pov": pov}).json()
        rows = [x for x in g["rows"] if not x.get("derived")]
        if not rows:
            pytest.skip("no editable rows for revenue_other")
        code, month = rows[0]["code"], g["months"][-1]  # last month = budget period, not actuals
        r = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
            "form": form, "pov": pov, "code": code, "method": "manual",
            "values": {month: 123456}})
        assert r.status_code == 200, r.text[:300]
        g2 = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                           json={"form": form, "pov": pov}).json()
        row = next(x for x in g2["rows"] if x["code"] == code)
        assert float(row["values"].get(month) or 0) == 123456, row["values"]

    def test_pov_isolation_by_lob(self, h, pov):
        """Same account under a different LOB must not see the saved value."""
        form = "revenue_other"
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": "line_of_business", "code": "TESTLOB3", "name": "TEST Iso"})
        assert r.status_code == 200
        did = r.json()["id"]
        try:
            other = {**pov, "line_of_business": "TESTLOB3"}
            g = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                              json={"form": form, "pov": other}).json()
            month = g["months"][-1]
            for row in g["rows"]:
                assert float(row["values"].get(month) or 0) != 123456, \
                    f"POV leak: {row['code']} shows other-LOB value"
        finally:
            requests.delete(f"{API}/epbcs/dimensions/{did}", headers=h)

    def test_grid_rejects_missing_pov_keys(self, h, pov):
        broken = {k: v for k, v in pov.items() if k != "department"}
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "revenue_other", "pov": broken})
        # Either validated (4xx) or treated as blank dimension — must not 500
        assert r.status_code != 500, r.text[:300]


# --------------------------------------------------------------------------
# Contracts
# --------------------------------------------------------------------------
class TestContracts:
    def _cpov(self, pov, dims, acct_types=("Expense",)):
        acct = next(a["code"] for a in dims["account"]
                    if a.get("attrs", {}).get("account_type") in acct_types)
        return {"entity": pov["entity"], "division": pov["division"], "account": acct,
                "line_of_business": pov["line_of_business"],
                "department": pov["department"], "version": pov["version"]}

    @pytest.mark.parametrize("form", ["revenue_contract", "opex_contract"])
    def test_contract_list_and_create(self, h, pov, dims, form):
        types = ("Revenue",) if form.startswith("revenue") else ("Expense",)
        cpov = self._cpov(pov, dims, types)
        r = requests.post(f"{API}/epbcs/contracts/list", headers=h,
                          json={"form": form, "pov": cpov})
        assert r.status_code == 200, f"{form} list: {r.status_code} {r.text[:300]}"
        data = r.json()
        assert isinstance(data.get("contracts"), list), data
        months = data.get("months") or []
        assert months, data

        payload = {"form": form, "pov": cpov, "division": pov["division"],
                   "contract_number": f"TEST_{form}_001",
                   "description": "TEST contract", "supplier": "TEST Supplier",
                   "start_date": f"{months[0]}-01", "end_date": f"{months[min(2, len(months)-1)]}-28",
                   "currency": pov["currency"], "contract_value": 30000,
                   "spread_method": "even"}
        c = requests.post(f"{API}/epbcs/contracts", headers=h, json=payload)
        assert c.status_code == 200, f"{form} create: {c.status_code} {c.text[:400]}"
        cid = c.json().get("id")
        try:
            lst = requests.post(f"{API}/epbcs/contracts/list", headers=h,
                                json={"form": form, "pov": cpov}).json()
            got = next((x for x in lst["contracts"] if x.get("id") == cid), None)
            assert got is not None, "contract not persisted under new POV"
            assert got["contract_number"] == f"TEST_{form}_001"
            assert "_id" not in got
        finally:
            requests.delete(f"{API}/epbcs/contracts/{cid}", headers=h)


# --------------------------------------------------------------------------
# CapEx — projects / assets / valid combos / review
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def capex_pov(pov):
    return {"entity": pov["entity"], "line_of_business": pov["line_of_business"],
            "department": pov["department"], "version": pov["version"]}


class TestCapexProjects:
    def test_project_create_code_format_and_division(self, h, capex_pov, dims):
        div = "D30" if any(d["code"] == "D30" for d in dims["division"]) else dims["division"][0]["code"]
        r = requests.post(f"{API}/epbcs/projects", headers=h, json={
            "pov": capex_pov, "division": div,
            "project_name": "TEST Phase A Project", "description": "TEST"})
        assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
        body = r.json()
        pid = body.get("id")
        code = body.get("project_code", "")
        try:
            assert re.fullmatch(rf"{div}_FY\d{{2}}_\d{{3}}", code), \
                f"bad project_code format: {code!r} (expected {div}_FY27_001 style)"
            lst = requests.post(f"{API}/epbcs/projects/list", headers=h,
                                json={"pov": capex_pov}).json()
            proj = next((p for p in lst["projects"] if p.get("id") == pid), None)
            assert proj is not None, "project not listed for CapEx POV"
            assert proj.get("division") == div, proj
            assert "cost_centre" not in proj, proj
            assert "_id" not in proj
        finally:
            requests.delete(f"{API}/epbcs/projects/{pid}", headers=h)

    def test_project_requires_division(self, h, capex_pov):
        r = requests.post(f"{API}/epbcs/projects", headers=h, json={
            "pov": capex_pov, "project_name": "TEST No Division"})
        assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text[:200]}"

    def test_project_unknown_division_rejected(self, h, capex_pov):
        """KNOWN GAP: POST /epbcs/projects does not validate `division` against
        the division master (the AI tool path does). Reported to dev agent."""
        r = requests.post(f"{API}/epbcs/projects", headers=h, json={
            "pov": capex_pov, "division": "ZZZNOPE", "project_name": "TEST Bad Division"})
        if r.status_code == 200:
            requests.delete(f"{API}/epbcs/projects/{r.json().get('id')}", headers=h)
        assert r.status_code in (400, 404), f"got {r.status_code}: {r.text[:200]}"


class TestValidCombos:
    def test_combos_are_division_keyed_and_persist(self, h, dims):
        div = dims["division"][0]["code"]
        cat = dims["asset_category"][0]["code"]
        r = requests.get(f"{API}/epbcs/valid-combos", headers=h)
        assert r.status_code == 200, r.text[:300]
        combos = r.json()
        rows = combos if isinstance(combos, list) else combos.get("combos", [])
        for c in rows:
            assert "cost_centre" not in c, c
        # toggle on
        r = requests.post(f"{API}/epbcs/valid-combos", headers=h,
                          json={"division": div, "asset_category": cat, "valid": True})
        assert r.status_code == 200, r.text[:300]
        after = requests.get(f"{API}/epbcs/valid-combos", headers=h).json()
        rows = after if isinstance(after, list) else after.get("combos", [])
        assert any(c.get("division") == div and c.get("asset_category") == cat for c in rows), \
            "combo did not persist"
        return None

    def test_combo_missing_division_rejected(self, h, dims):
        r = requests.post(f"{API}/epbcs/valid-combos", headers=h,
                          json={"asset_category": dims["asset_category"][0]["code"], "valid": True})
        assert r.status_code == 400, f"got {r.status_code}: {r.text[:200]}"


class TestCapexAssets:
    def test_asset_create_code_format(self, h, capex_pov, dims):
        div = dims["division"][0]["code"]
        cat = dims["asset_category"][0]["code"]
        # ensure combo valid
        requests.post(f"{API}/epbcs/valid-combos", headers=h,
                      json={"division": div, "asset_category": cat, "valid": True})
        payload = {"pov": capex_pov, "division": div, "asset_category": cat,
                   "description": "TEST asset", "supplier": "TEST Supplier",
                   "purchase_date": "2027-04-01", "capitalization_start": "2027-05-01",
                   "currency": dims["currency"][0]["code"], "units": 1,
                   "rate": 50000}
        r = requests.post(f"{API}/epbcs/assets", headers=h, json=payload)
        assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
        body = r.json()
        aid = body.get("id")
        code = body.get("asset_code", "")
        try:
            assert re.fullmatch(rf"{div}_FY\d{{2}}_DP_\d{{3}}", code), \
                f"bad asset_code format: {code!r}"
            lst = requests.post(f"{API}/epbcs/assets/list", headers=h,
                                json={"pov": capex_pov}).json()
            rows = lst if isinstance(lst, list) else lst.get("assets", [])
            got = next((a for a in rows if a.get("id") == aid), None)
            assert got is not None, "asset not listed under CapEx POV"
            assert got.get("division") == div, got
            assert "cost_centre" not in got, got
        finally:
            requests.delete(f"{API}/epbcs/assets/{aid}", headers=h)

    def test_asset_invalid_combo_rejected(self, h, capex_pov, dims):
        div = dims["division"][0]["code"]
        r = requests.post(f"{API}/epbcs/assets", headers=h, json={
            "pov": capex_pov, "division": div, "asset_category": "ZZZNOCAT",
            "purchase_date": "2027-04-01", "capitalization_start": "2027-05-01",
            "currency": dims["currency"][0]["code"], "units": 1, "rate": 100})
        assert r.status_code == 400, f"got {r.status_code}: {r.text[:250]}"


class TestCapexReview:
    def test_review_returns_division(self, h, capex_pov):
        r = requests.post(f"{API}/epbcs/capex-review", headers=h, json={"pov": capex_pov})
        assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
        d = r.json()
        rows = d.get("rows") if isinstance(d, dict) else d
        assert rows is not None, d
        for row in (rows or []):
            assert "cost_centre" not in row, row
            assert "division" in row, row


# --------------------------------------------------------------------------
# Excel templates
# --------------------------------------------------------------------------
class TestTemplates:
    def _hdr(self, content, sheet=None):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb.active
        return [str(c or "").strip() for c in next(ws.iter_rows(values_only=True))]

    def test_capex_wbs_template_headers(self, h):
        r = requests.get(f"{API}/epbcs/upload/template", headers=h, params={"kind": "capex_wbs"})
        assert r.status_code == 200, f"{r.status_code} {r.text[:200]}"
        hdr = self._hdr(r.content)
        for col in ("Entity", "Line of Business", "Department", "Version", "Division"):
            assert col in hdr, f"{col} missing from CapEx WBS template: {hdr}"
        assert "Cost Centre" not in hdr, hdr
        assert "Scenario" not in hdr, hdr

    def test_budget_template_headers(self, h):
        r = requests.get(f"{API}/epbcs/upload/template", headers=h,
                         params={"kind": "budget", "form": "revenue_other"})
        assert r.status_code == 200, f"{r.status_code} {r.text[:200]}"
        hdr = self._hdr(r.content)
        for col in ("Entity", "Division", "Line of Business", "Department", "Currency", "Version"):
            assert col in hdr, f"{col} missing from budget template: {hdr}"
        assert "Cost Centre" not in hdr, hdr
        assert "Scenario" not in hdr, hdr

    def test_masters_template_sheets(self, h):
        r = requests.get(f"{API}/epbcs/upload/template", headers=h, params={"kind": "masters"})
        assert r.status_code == 200, f"{r.status_code} {r.text[:200]}"
        wb = load_workbook(io.BytesIO(r.content), read_only=True)
        names = [n.strip().lower() for n in wb.sheetnames]
        assert "lines of business" in names, wb.sheetnames
        assert "departments" in names, wb.sheetnames
        assert not any("cost centre" in n for n in names), wb.sheetnames


# --------------------------------------------------------------------------
# Regression
# --------------------------------------------------------------------------
class TestRegression:
    def test_settings(self, h):
        r = requests.get(f"{API}/epbcs/settings", headers=h)
        assert r.status_code == 200, r.text[:200]
        assert r.json().get("budget_year")

    def test_forms_and_my_access(self, h):
        for ep in ("/epbcs/forms", "/epbcs/my-access"):
            r = requests.get(f"{API}{ep}", headers=h)
            assert r.status_code == 200, f"{ep}: {r.status_code} {r.text[:200]}"

    @pytest.mark.parametrize("form", ["opex_material", "opex_fuel", "opex_fleet"])
    def test_material_fuel_fleet_grids(self, h, pov, form):
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h, json={"form": form, "pov": pov})
        assert r.status_code == 200, f"{form}: {r.status_code} {r.text[:300]}"

    def test_workforce_employees_list(self, h, pov):
        r = requests.post(f"{API}/epbcs/employees/list", headers=h, json={"pov": pov})
        assert r.status_code in (200, 404), f"{r.status_code} {r.text[:250]}"

    def test_approvals_list(self, h, pov):
        for section in ("revenue", "opex", "capex"):
            r = requests.post(f"{API}/epbcs/approvals/list", headers=h,
                              json={"section": section, "pov": pov})
            assert r.status_code == 200, f"{section}: {r.status_code} {r.text[:250]}"

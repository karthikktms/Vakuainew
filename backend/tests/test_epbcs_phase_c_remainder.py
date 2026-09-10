"""EPBCS Phase C remainder — Transportation Expense Setup, BOM row-based master,
Product master Type/Account Mapping validation, dynamic Fuel/Fleet/Material grids,
FG-only Product Revenue with real mapped GL account, Contract Method/Baseline/Increment.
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
API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@digitrans.partners", "password": "Karthik2030$"}
POV = {"entity": "E100", "division": "D30", "cost_centre": "CC100",
       "currency": "AED", "scenario": "Budget", "version": "Working"}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json=ADMIN, timeout=60)
    if r.status_code != 200:
        pytest.fail(f"Admin login failed {r.status_code}: {r.text[:300]}")
    tok = r.json().get("access_token") or r.json().get("token")
    if not tok:
        pytest.fail(f"No token in login response: {r.text[:300]}")
    hdr = {"Authorization": f"Bearer {tok}"}
    s = requests.post(f"{API}/epbcs/seed-demo", headers=hdr, json={}, timeout=180)
    assert s.status_code == 200, f"seed-demo {s.status_code}: {s.text[:300]}"
    return hdr


def _grid(h, form, pov=None):
    r = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                      json={"form": form, "pov": pov or POV}, timeout=90)
    assert r.status_code == 200, f"{form} grid {r.status_code}: {r.text[:400]}"
    return r.json()


def _rows(grid):
    return {row["code"]: row for row in grid["rows"]}


def _future_month(grid):
    """First plannable month — deliberately different from the last-month
    convention used by tests/test_epbcs_material_fuel_fleet.py so the two
    suites don't overwrite each other's driver values."""
    at = grid.get("actuals_through") or ""
    later = [m for m in grid["months"] if m > at]
    assert later, "no plannable month"
    return later[0]


def _save(h, form, code, month, value, row_type="driver"):
    return requests.post(f"{API}/epbcs/budget-line", headers=h, json={
        "form": form, "pov": POV, "code": code, "row_type": row_type,
        "method": "manual", "values": {month: value}}, timeout=60)


def _dims(h, dim_type=""):
    r = requests.get(f"{API}/epbcs/dimensions", headers=h,
                     params={"dim_type": dim_type} if dim_type else None)
    assert r.status_code == 200, r.text[:300]
    data = r.json()
    out = {}
    for d in data:
        out.setdefault(d["dim_type"], []).append(d)
    return out


# ---------------- Forms catalog ----------------
class TestFormsCatalog:
    def test_transport_setup_form_present(self, h):
        r = requests.get(f"{API}/epbcs/forms", headers=h)
        assert r.status_code == 200, r.text[:300]
        keys = [f.get("key") for f in (r.json().get("forms") or r.json())]
        assert "opex_transport_setup" in keys, keys


# ---------------- Transportation Expense Setup ----------------
class TestTransportExpenses:
    def test_seeded_expenses(self, h):
        r = requests.post(f"{API}/epbcs/transport-expenses/list", headers=h, json={})
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert d["perm"] in ("input", "full", "view"), d["perm"]
        by_name = {e["expense_name"]: e for e in d["expenses"]}
        for nm in ("Diesel Expense", "Petrol Expense", "Inspection Fee",
                   "Renewal Fee", "Maintenance Expense", "GPS & Other Charges"):
            assert nm in by_name, f"missing seeded expense {nm}: {list(by_name)}"
            assert by_name[nm]["account_code"], f"{nm} has no account mapping"
            assert "_id" not in by_name[nm]
        assert by_name["Diesel Expense"]["fuel_type"] == "diesel"
        assert by_name["Petrol Expense"]["fuel_type"] == "petrol"
        assert by_name["Inspection Fee"]["fuel_type"] in ("", None)
        # accounts LOV is Expense-only
        assert d["accounts"], "no accounts returned for Account Mapping LOV"
        assert all(a.get("attrs", {}).get("account_type") == "Expense" for a in d["accounts"])

    def test_expense_validation(self, h):
        acct = requests.post(f"{API}/epbcs/transport-expenses/list", headers=h,
                             json={}).json()["accounts"][0]["code"]
        r = requests.post(f"{API}/epbcs/transport-expenses", headers=h,
                          json={"expense_name": "", "account_code": acct})
        assert r.status_code == 400, r.text[:200]
        r = requests.post(f"{API}/epbcs/transport-expenses", headers=h,
                          json={"expense_name": "TEST_NoAcct", "account_code": ""})
        assert r.status_code == 400, r.text[:200]
        r = requests.post(f"{API}/epbcs/transport-expenses", headers=h,
                          json={"expense_name": "TEST_BadAcct", "account_code": "NOPE999"})
        assert r.status_code == 400, r.text[:200]
        r = requests.post(f"{API}/epbcs/transport-expenses", headers=h,
                          json={"expense_name": "Diesel Expense", "account_code": acct})
        assert r.status_code == 400, f"duplicate name accepted: {r.text[:200]}"

    def test_expense_create_and_delete(self, h):
        acct = requests.post(f"{API}/epbcs/transport-expenses/list", headers=h,
                             json={}).json()["accounts"][0]["code"]
        r = requests.post(f"{API}/epbcs/transport-expenses", headers=h,
                          json={"expense_name": "TEST_Tyre Expense", "account_code": acct})
        assert r.status_code == 200, r.text[:300]
        doc = r.json()
        assert doc["expense_name"] == "TEST_Tyre Expense"
        assert doc["account_code"] == acct
        eid = doc["id"]
        try:
            lst = requests.post(f"{API}/epbcs/transport-expenses/list", headers=h, json={}).json()
            assert any(e["id"] == eid for e in lst["expenses"]), "not persisted"
            # non-fuel expense flows into the Fleet grid as a new vehicle x expense row set
            fleet = _grid(h, "opex_fleet")
            assert any(r_["name"].endswith("— TEST_Tyre Expense") for r_ in fleet["rows"]), \
                [r_["name"] for r_ in fleet["rows"]][:10]
        finally:
            d = requests.delete(f"{API}/epbcs/transport-expenses/{eid}", headers=h)
            assert d.status_code == 200
        lst = requests.post(f"{API}/epbcs/transport-expenses/list", headers=h, json={}).json()
        assert not any(e["id"] == eid for e in lst["expenses"]), "delete did not persist"

    def test_fuel_type_lowercased(self, h):
        acct = requests.post(f"{API}/epbcs/transport-expenses/list", headers=h,
                             json={}).json()["accounts"][0]["code"]
        r = requests.post(f"{API}/epbcs/transport-expenses", headers=h,
                          json={"expense_name": "TEST_CNG Expense", "account_code": acct,
                                "fuel_type": "CNG"})
        assert r.status_code == 200, r.text[:300]
        eid = r.json()["id"]
        try:
            assert r.json()["fuel_type"] == "cng"
            veh = requests.post(f"{API}/epbcs/vehicles/list", headers=h, json={}).json()
            assert "cng" in veh["fuel_types"], veh["fuel_types"]
        finally:
            requests.delete(f"{API}/epbcs/transport-expenses/{eid}", headers=h)


class TestVehicles:
    def test_seeded_vehicles(self, h):
        r = requests.post(f"{API}/epbcs/vehicles/list", headers=h, json={})
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        by_code = {v["code"]: v for v in d["vehicles"]}
        for code in ("VEH001", "VEH002", "VEH003"):
            assert code in by_code, list(by_code)
            assert "_id" not in by_code[code]
        assert by_code["VEH001"]["fuel_type"] == "diesel"
        assert by_code["VEH002"]["fuel_type"] == "diesel"
        assert by_code["VEH003"]["fuel_type"] == "petrol"
        assert set(d["fuel_types"]) >= {"diesel", "petrol"}, d["fuel_types"]

    def test_vehicle_validation(self, h):
        r = requests.post(f"{API}/epbcs/vehicles", headers=h, json={"name": "", "fuel_type": "diesel"})
        assert r.status_code == 400, r.text[:200]
        r = requests.post(f"{API}/epbcs/vehicles", headers=h, json={"name": "TEST_V", "fuel_type": ""})
        assert r.status_code == 400, r.text[:200]

    def test_vehicle_autocode_create_delete_and_fuel_grid(self, h):
        before = {v["code"] for v in requests.post(
            f"{API}/epbcs/vehicles/list", headers=h, json={}).json()["vehicles"]}
        r = requests.post(f"{API}/epbcs/vehicles", headers=h,
                          json={"name": "TEST_Van", "fuel_type": "petrol"})
        assert r.status_code == 200, r.text[:300]
        doc = r.json()
        vid = doc["id"]
        try:
            assert doc["code"].startswith("VEH") and doc["code"] not in before, doc
            n = 1
            while f"VEH{n:03d}" in before:
                n += 1
            assert doc["code"] == f"VEH{n:03d}", f"expected next free code VEH{n:03d}, got {doc['code']}"
            lst = requests.post(f"{API}/epbcs/vehicles/list", headers=h, json={}).json()
            assert any(v["id"] == vid for v in lst["vehicles"])
            # dynamic fuel + fleet grids pick the new vehicle up
            fuel = _rows(_grid(h, "opex_fuel"))
            assert doc["code"] in fuel, list(fuel)
            fleet = _grid(h, "opex_fleet")
            assert any(r_["name"].startswith("TEST_Van — ") for r_ in fleet["rows"])
        finally:
            d = requests.delete(f"{API}/epbcs/vehicles/{vid}", headers=h)
            assert d.status_code == 200
        assert doc["code"] not in _rows(_grid(h, "opex_fuel")), "deleted vehicle still in fuel grid"


# ---------------- Product master Type / Account Mapping ----------------
class TestProductMaster:
    def test_seeded_products_have_type_and_mapping(self, h):
        prods = _dims(h)["product"]
        assert prods, "no products seeded"
        for p in prods:
            attrs = p.get("attrs", {})
            assert attrs.get("type") in ("FG", "RM"), f"{p['code']} type={attrs.get('type')}"
            assert attrs.get("account_mapping"), f"{p['code']} missing account_mapping"

    def test_product_requires_type(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "dim_type": "product", "code": "TEST_P1", "name": "TEST Product 1",
            "attrs": {"account_mapping": "40150"}})
        assert r.status_code == 400, r.text[:300]
        assert "Type" in r.json().get("detail", ""), r.text[:300]

    def test_product_requires_account_mapping(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "dim_type": "product", "code": "TEST_P2", "name": "TEST Product 2",
            "attrs": {"type": "FG"}})
        assert r.status_code == 400, r.text[:300]
        assert "Account Mapping" in r.json().get("detail", ""), r.text[:300]

    def test_product_bad_type_rejected(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "dim_type": "product", "code": "TEST_P3", "name": "TEST Product 3",
            "attrs": {"type": "XX", "account_mapping": "40150"}})
        assert r.status_code == 400, r.text[:300]

    def test_create_fg_product_shows_in_product_grid_then_delete(self, h):
        accts = _dims(h)["account"]
        rev = next(a["code"] for a in accts if a.get("attrs", {}).get("account_type") == "Revenue")
        r = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "dim_type": "product", "code": "TEST_FG9", "name": "TEST Finished Good 9",
            "attrs": {"type": "FG", "account_mapping": rev, "unit": "units"}})
        assert r.status_code == 200, r.text[:300]
        did = r.json()["id"]
        try:
            grid = _rows(_grid(h, "revenue_product"))
            assert "TEST_FG9_QTY" in grid and "TEST_FG9_PRICE" in grid, list(grid)
            bom = requests.post(f"{API}/epbcs/bom-master/list", headers=h,
                                json={"entity": POV["entity"]}).json()
            assert "TEST_FG9" in {f["code"] for f in bom["finished_goods"]}
        finally:
            d = requests.delete(f"{API}/epbcs/dimensions/{did}", headers=h)
            assert d.status_code == 200, d.text[:300]


# ---------------- BOM master (row based) ----------------
class TestBomMaster:
    def test_list_shape_and_seeded_rows(self, h):
        r = requests.post(f"{API}/epbcs/bom-master/list", headers=h, json={"entity": POV["entity"]})
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        for k in ("rows", "perm", "finished_goods", "raw_materials"):
            assert k in d, list(d)
        fg_codes = {f["code"] for f in d["finished_goods"]}
        rm_codes = {m["code"] for m in d["raw_materials"]}
        assert {"PROD01", "PROD02", "PROD03", "FG_BREAD"} <= fg_codes, fg_codes
        assert {"RM_SUGAR", "RM_COFFEE", "RM_SPARES"} <= rm_codes, rm_codes
        bread = {r_["raw_material"]: r_["qty"] for r_ in d["rows"] if r_["finished_good"] == "FG_BREAD"}
        assert bread == {"RM_SUGAR": 0.3, "RM_COFFEE": 0.1, "RM_SPARES": 0.05}, bread
        for r_ in d["rows"]:
            assert r_.get("id"), "BOM row missing id (needed for delete icon)"
            assert "_id" not in r_

    def test_bom_validation(self, h):
        # RM code passed as finished good
        r = requests.post(f"{API}/epbcs/bom-master", headers=h, json={
            "entity": POV["entity"], "finished_good": "RM_SUGAR", "raw_material": "RM_COFFEE", "qty": 1})
        assert r.status_code == 400, r.text[:300]
        # FG code passed as raw material
        r = requests.post(f"{API}/epbcs/bom-master", headers=h, json={
            "entity": POV["entity"], "finished_good": "PROD01", "raw_material": "PROD02", "qty": 1})
        assert r.status_code == 400, r.text[:300]
        # zero qty
        r = requests.post(f"{API}/epbcs/bom-master", headers=h, json={
            "entity": POV["entity"], "finished_good": "PROD01", "raw_material": "RM_SUGAR", "qty": 0})
        assert r.status_code == 400, r.text[:300]

    def test_bom_create_feeds_material_grid_then_delete(self, h):
        r = requests.post(f"{API}/epbcs/bom-master", headers=h, json={
            "entity": POV["entity"], "finished_good": "PROD01", "raw_material": "RM_SUGAR", "qty": 2})
        assert r.status_code == 200, r.text[:300]
        try:
            rows = requests.post(f"{API}/epbcs/bom-master/list", headers=h,
                                 json={"entity": POV["entity"]}).json()["rows"]
            got = next((x for x in rows if x["finished_good"] == "PROD01"
                        and x["raw_material"] == "RM_SUGAR"), None)
            assert got and got["qty"] == 2, rows
            bid = got["id"]
            mat = _rows(_grid(h, "opex_material"))
            assert "PROD01×2.0" in mat["RM_SUGAR_QTY"]["formula"] or "PROD01×2" in mat["RM_SUGAR_QTY"]["formula"], \
                mat["RM_SUGAR_QTY"]["formula"]
        finally:
            requests.delete(f"{API}/epbcs/bom-master/{bid}", headers=h)
        rows = requests.post(f"{API}/epbcs/bom-master/list", headers=h,
                             json={"entity": POV["entity"]}).json()["rows"]
        assert not any(x["id"] == bid for x in rows), "BOM delete did not persist"


# ---------------- Material / Fuel / Fleet grids ----------------
class TestMaterialGrid:
    def test_rows_use_product_account_mapping(self, h):
        grid = _grid(h, "opex_material")
        rows = _rows(grid)
        for c in ("PROD01", "FG_BREAD", "RM_SUGAR", "RM_SUGAR_QTY"):
            assert c in rows, list(rows)
        acct_rows = [r for r in grid["rows"] if r["row_type"] == "account"]
        assert acct_rows, "no GL account rows in material grid"
        codes = {r["code"] for r in acct_rows}
        assert {"510001", "510002", "510003"} <= codes, codes
        assert all(r["derived"] for r in acct_rows)
        assert not any(c.endswith("_ACC") for c in codes), codes

    def test_price_change_recalculates_account_row(self, h):
        grid = _grid(h, "opex_material")
        m = _future_month(grid)
        assert _save(h, "opex_material", "FG_BREAD", m, 100).status_code == 200
        assert _save(h, "opex_material", "RM_SUGAR", m, 4).status_code == 200
        rows = _rows(_grid(h, "opex_material"))
        qty = rows["RM_SUGAR_QTY"]["values"][m]
        assert qty == pytest.approx(30.0), qty  # 100 x BOM 0.3
        acct = rows["510001"]["values"][m]
        assert acct == pytest.approx(qty * 4), (acct, qty)


class TestFuelGrid:
    def test_dynamic_rows_and_recalc(self, h):
        grid = _grid(h, "opex_fuel")
        rows = _rows(grid)
        for c in ("VEH001", "VEH002", "VEH003", "DIESEL_PRICE", "PETROL_PRICE",
                  "TOTAL_DIESEL", "TOTAL_PETROL", "520001", "520002"):
            assert c in rows, list(rows)
        m = _future_month(grid)
        assert _save(h, "opex_fuel", "VEH001", m, 500).status_code == 200
        assert _save(h, "opex_fuel", "VEH002", m, 300).status_code == 200
        assert _save(h, "opex_fuel", "DIESEL_PRICE", m, 3).status_code == 200
        rows = _rows(_grid(h, "opex_fuel"))
        assert rows["TOTAL_DIESEL"]["values"][m] == pytest.approx(800)
        assert rows["520001"]["values"][m] == pytest.approx(2400)

    def test_derived_rows_are_protected(self, h):
        grid = _grid(h, "opex_fuel")
        m = _future_month(grid)
        r = _save(h, "opex_fuel", "TOTAL_DIESEL", m, 99)
        assert r.status_code in (400, 403), f"derived row accepted input: {r.status_code} {r.text[:200]}"


class TestFleetGrid:
    def test_row_naming_and_account_totals(self, h):
        grid = _grid(h, "opex_fleet")
        names = [r["name"] for r in grid["rows"] if r["row_type"] == "driver"]
        assert names, "no fleet driver rows"
        assert all(" — " in n for n in names), names[:6]
        veh = requests.post(f"{API}/epbcs/vehicles/list", headers=h, json={}).json()["vehicles"]
        exps = [e for e in requests.post(f"{API}/epbcs/transport-expenses/list", headers=h,
                                         json={}).json()["expenses"] if not e.get("fuel_type")]
        assert len(names) == len(veh) * len(exps), (len(names), len(veh), len(exps))
        acct_codes = {r["code"] for r in grid["rows"] if r["row_type"] == "account"}
        assert {"530001", "530002", "530003", "530004"} <= acct_codes, acct_codes

        insp = next(e for e in exps if e["expense_name"] == "Inspection Fee")
        code = f"{veh[0]['code']}_INSPECTION_FEE"
        m = _future_month(grid)
        before = _rows(_grid(h, "opex_fleet"))[insp["account_code"]]["values"][m]
        assert _save(h, "opex_fleet", code, m, 1250).status_code == 200
        after = _rows(_grid(h, "opex_fleet"))[insp["account_code"]]["values"][m]
        assert after == pytest.approx(before + 1250 if before else 1250) or after >= 1250, (before, after)


class TestProductRevenueGrid:
    def test_fg_only_and_real_account_rollup(self, h):
        grid = _grid(h, "revenue_product")
        rows = _rows(grid)
        assert not any(c.endswith("_REV") for c in rows), [c for c in rows if c.endswith("_REV")]
        dims = _dims(h)
        rm_codes = [p["code"] for p in dims["product"] if p.get("attrs", {}).get("type") == "RM"]
        for rm in rm_codes:
            assert f"{rm}_QTY" not in rows, f"RM product {rm} present in Product Based revenue grid"
        fg_codes = [p["code"] for p in dims["product"] if p.get("attrs", {}).get("type") == "FG"]
        for fg in fg_codes:
            assert f"{fg}_QTY" in rows and f"{fg}_PRICE" in rows, fg
        acct_rows = [r for r in grid["rows"] if r["row_type"] == "account"]
        assert acct_rows
        assert all(r["code"].isdigit() for r in acct_rows), [r["code"] for r in acct_rows]

    def test_qty_x_price(self, h):
        grid = _grid(h, "revenue_product")
        m = _future_month(grid)
        fg = "PROD01"
        for code, val in ((f"{fg}_QTY", 20), (f"{fg}_PRICE", 3)):
            r = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
                "form": "revenue_product", "pov": POV, "code": code, "row_type": "driver",
                "method": "manual", "values": {m: val}}, timeout=60)
            assert r.status_code == 200, r.text[:300]
        grid = _grid(h, "revenue_product")
        dims = _dims(h)
        acct_code = next(p for p in dims["product"] if p["code"] == fg)["attrs"]["account_mapping"]
        rev_row = next(r for r in grid["rows"] if r["code"] == acct_code)
        assert rev_row["row_type"] == "account", rev_row
        assert rev_row["values"][m] == pytest.approx(60), rev_row["values"][m]


# ---------------- Contracts: Method / Baseline / Increment ----------------
class TestContractMethodBaseline:
    def _cpov(self, h, form):
        dims = _dims(h)
        want = "Revenue" if form.startswith("revenue") else "Expense"
        acct = next(a["code"] for a in dims["account"]
                    if a.get("attrs", {}).get("account_type") == want)
        return {"entity": POV["entity"], "division": POV["division"], "account": acct,
                "version": POV["version"]}

    @pytest.mark.parametrize("form", ["opex_contract", "revenue_contract"])
    def test_manual_and_calculated_contracts(self, h, form):
        cpov = self._cpov(h, form)
        lst = requests.post(f"{API}/epbcs/contracts/list", headers=h,
                            json={"form": form, "pov": cpov})
        assert lst.status_code == 200, lst.text[:300]
        data = lst.json()
        assert data.get("forecast_period"), "forecast_period (Forecast Months banner) missing"
        months = data["months"]

        manual = requests.post(f"{API}/epbcs/contracts", headers=h, json={
            "form": form, "pov": cpov, "division": POV["division"], "contract_number": "TEST_C_MANUAL",
            "description": "TEST manual", "supplier": "TEST",
            "start_date": f"{months[0]}-01", "end_date": f"{months[2]}-28",
            "currency": POV["currency"], "method": "manual",
            "contract_value": 30000, "spread_method": "even"})
        assert manual.status_code == 200, manual.text[:400]
        m_doc = manual.json()
        calc = requests.post(f"{API}/epbcs/contracts", headers=h, json={
            "form": form, "pov": cpov, "division": POV["division"], "contract_number": "TEST_C_CALC",
            "description": "TEST calculated", "supplier": "TEST",
            "start_date": f"{months[0]}-01", "end_date": f"{months[-1]}-28",
            "currency": POV["currency"], "method": "calculated",
            "baseline": "cy_budget", "increment_pct": 5})
        assert calc.status_code == 200, calc.text[:400]
        c_doc = calc.json()
        try:
            assert m_doc["method"] == "manual" and m_doc["spread_method"] == "even"
            assert m_doc["baseline"] == "" and m_doc["increment_pct"] == 0
            assert m_doc["contract_value"] == pytest.approx(30000)
            assert c_doc["method"] == "calculated"
            assert c_doc["baseline"] == "cy_budget"
            assert c_doc["increment_pct"] == pytest.approx(5)
            got = {c["contract_number"]: c for c in requests.post(
                f"{API}/epbcs/contracts/list", headers=h,
                json={"form": form, "pov": cpov}).json()["contracts"]}
            assert "TEST_C_MANUAL" in got and "TEST_C_CALC" in got, list(got)
            assert got["TEST_C_CALC"]["method"] == "calculated"
            assert got["TEST_C_CALC"]["baseline"] == "cy_budget"
        finally:
            for cid in (m_doc["id"], c_doc["id"]):
                requests.delete(f"{API}/epbcs/contracts/{cid}", headers=h)

    def test_invalid_method_and_baseline(self, h):
        cpov = self._cpov(h, "opex_contract")
        months = requests.post(f"{API}/epbcs/contracts/list", headers=h,
                               json={"form": "opex_contract", "pov": cpov}).json()["months"]
        base = {"form": "opex_contract", "pov": cpov, "contract_number": "TEST_C_BAD",
                "start_date": f"{months[0]}-01", "end_date": f"{months[1]}-28",
                "currency": POV["currency"]}
        r = requests.post(f"{API}/epbcs/contracts", headers=h, json={**base, "method": "bogus"})
        assert r.status_code == 400, r.text[:300]
        r = requests.post(f"{API}/epbcs/contracts", headers=h,
                          json={**base, "method": "calculated", "baseline": "bogus"})
        assert r.status_code == 400, r.text[:300]


# ---------------- Account master cleanup ----------------
class TestAccountMasterCleanup:
    def test_removed_attrs_not_seeded_on_accounts(self, h):
        dims = _dims(h)
        leftovers = {}
        for a in dims["account"]:
            attrs = a.get("attrs", {})
            stale = [k for k in ("raw_material_code", "fuel_type", "fleet_expense_type")
                     if attrs.get(k)]
            if stale:
                leftovers[a["code"]] = stale
        assert not leftovers, f"accounts still carry removed mapping attrs: {leftovers}"

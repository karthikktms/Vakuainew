"""EPBCS — NEW OpEx forms: Material Cost, Fuel Cost, Transportation Fleet + BOM Master.

Covers: seed-demo idempotency, forms catalog entries, BOM master CRUD (POV=Entity),
material/fuel/fleet grid shapes + derived arithmetic, server-side protection of
derived rows, and Income Statement wiring for material accounts.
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
POV = {"entity": "E100", "division": "D30", "cost_centre": "CC100",
       "currency": "AED", "scenario": "Budget", "version": "Working"}


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=60)
    if r.status_code != 200:
        pytest.fail(f"Admin login failed {r.status_code}: {r.text[:300]}")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers.update({"Authorization": f"Bearer {tok}"})
    r2 = s.post(f"{BASE_URL}/api/epbcs/seed-demo", json={}, timeout=180)
    assert r2.status_code == 200, f"seed-demo {r2.status_code}: {r2.text[:300]}"
    return s


def _grid(client, form, pov=None):
    r = client.post(f"{BASE_URL}/api/epbcs/budget-grid",
                    json={"form": form, "pov": pov or POV}, timeout=90)
    assert r.status_code == 200, f"{form} grid {r.status_code}: {r.text[:400]}"
    return r.json()


def _rows(grid):
    return {row["code"]: row for row in grid["rows"]}


def _month(grid):
    """First plannable (budget) month."""
    months = grid["months"]
    at = grid.get("actuals_through") or ""
    later = [m for m in months if m > at]
    return later[-1] if later else months[-1]


def _save(client, form, code, month, value, row_type="driver"):
    return client.post(f"{BASE_URL}/api/epbcs/budget-line", json={
        "form": form, "pov": POV, "code": code, "row_type": row_type,
        "method": "manual", "values": {month: value}}, timeout=60)


# ---- Forms catalog / seed -------------------------------------------------
class TestCatalog:
    def test_new_forms_present(self, client):
        r = client.get(f"{BASE_URL}/api/epbcs/forms", timeout=60)
        assert r.status_code == 200, r.text[:300]
        data = r.json()
        forms = data if isinstance(data, list) else data.get("forms", [])
        keys = {f.get("key") for f in forms}
        for k in ("opex_material", "opex_bom_master", "opex_fuel", "opex_fleet"):
            assert k in keys, f"{k} missing from forms catalog: {sorted(keys)}"

    def test_new_demo_dims_seeded(self, client):
        r = client.get(f"{BASE_URL}/api/epbcs/dimensions", params={"dim_type": "product"}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        rows = r.json()
        by_code = {d["code"]: d for d in rows}
        for code, ptype in (("FG_BREAD", "FG"), ("RM_SUGAR", "RM"), ("RM_COFFEE", "RM"), ("RM_SPARES", "RM")):
            assert code in by_code, f"product {code} not seeded"
            assert by_code[code].get("attrs", {}).get("type") == ptype
        veh = client.post(f"{BASE_URL}/api/epbcs/vehicles/list", json={}, timeout=60).json()
        veh_by_code = {v["code"]: v for v in veh["vehicles"]}
        for code in ("VEH001", "VEH002", "VEH003"):
            assert code in veh_by_code, f"vehicle {code} not seeded"
        assert veh_by_code["VEH001"]["fuel_type"] == "diesel"
        assert veh_by_code["VEH003"]["fuel_type"] == "petrol"

    def test_new_accounts_seeded(self, client):
        r = client.get(f"{BASE_URL}/api/epbcs/dimensions", params={"dim_type": "account"}, timeout=60)
        assert r.status_code == 200
        rows = r.json()
        methods = {d["code"]: d.get("attrs", {}).get("budget_method") for d in rows}
        for c in ("510001", "510002", "510003"):
            assert methods.get(c) == "material", f"{c} budget_method={methods.get(c)}"
        for c in ("520001", "520002"):
            assert methods.get(c) == "fuel"
        for c in ("530001", "530002", "530003", "530004"):
            assert methods.get(c) == "fleet"


# ---- BOM Master CRUD ------------------------------------------------------
class TestBomMaster:
    def test_seeded_bom_rows(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/bom-master/list",
                        json={"entity": "E100"}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        body = r.json()
        assert all("_id" not in b for b in body["rows"]), "MongoDB _id leaked in bom-master/list"
        by_rm = {b["raw_material"]: b for b in body["rows"] if b["finished_good"] == "FG_BREAD"}
        assert by_rm.get("RM_SUGAR", {}).get("qty") == 0.3
        assert by_rm.get("RM_COFFEE", {}).get("qty") == 0.1
        assert by_rm.get("RM_SPARES", {}).get("qty") == 0.05

    def test_upsert_and_delete_roundtrip(self, client):
        # upsert a new FG/RM link with a distinct qty
        up = client.post(f"{BASE_URL}/api/epbcs/bom-master", json={
            "entity": "E100", "finished_good": "FG_BREAD",
            "raw_material": "RM_COFFEE", "qty": 0.25}, timeout=60)
        assert up.status_code == 200, up.text[:300]
        rows = client.post(f"{BASE_URL}/api/epbcs/bom-master/list",
                           json={"entity": "E100"}, timeout=60).json()["rows"]
        rec = next(b for b in rows if b["finished_good"] == "FG_BREAD" and b["raw_material"] == "RM_COFFEE")
        assert rec["qty"] == 0.25
        # restore original demo value
        client.post(f"{BASE_URL}/api/epbcs/bom-master", json={
            "entity": "E100", "finished_good": "FG_BREAD",
            "raw_material": "RM_COFFEE", "qty": 0.1}, timeout=60)

        # create a throwaway link then delete it
        client.post(f"{BASE_URL}/api/epbcs/bom-master", json={
            "entity": "E900", "finished_good": "FG_BREAD",
            "raw_material": "RM_SUGAR", "qty": 1.5}, timeout=60)
        rows = client.post(f"{BASE_URL}/api/epbcs/bom-master/list",
                           json={"entity": "E900"}, timeout=60).json()["rows"]
        assert len(rows) == 1 and rows[0]["qty"] == 1.5
        d = client.delete(f"{BASE_URL}/api/epbcs/bom-master/{rows[0]['id']}", timeout=60)
        assert d.status_code == 200
        rows = client.post(f"{BASE_URL}/api/epbcs/bom-master/list",
                           json={"entity": "E900"}, timeout=60).json()["rows"]
        assert rows == []

    def test_validation_errors(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/bom-master",
                        json={"entity": "E100", "finished_good": "FG_BREAD"}, timeout=60)
        assert r.status_code == 400, r.status_code
        r = client.post(f"{BASE_URL}/api/epbcs/bom-master", json={
            "entity": "E100", "finished_good": "FG_BREAD",
            "raw_material": "RM_SUGAR", "qty": "abc"}, timeout=60)
        assert r.status_code == 400
        r = client.post(f"{BASE_URL}/api/epbcs/bom-master", json={
            "entity": "E100", "finished_good": "FG_BREAD",
            "raw_material": "RM_SUGAR", "qty": 0}, timeout=60)
        assert r.status_code == 400


# ---- Material Cost grid --------------------------------------------------
class TestMaterialGrid:
    def test_shape_and_calc(self, client):
        grid = _grid(client, "opex_material")
        rows = _rows(grid)
        for code in ("FG_BREAD", "RM_SUGAR", "RM_SUGAR_QTY", "510001",
                     "RM_COFFEE", "RM_COFFEE_QTY", "510002",
                     "RM_SPARES", "RM_SPARES_QTY", "510003"):
            assert code in rows, f"row {code} missing. got {list(rows)}"
        assert rows["FG_BREAD"]["derived"] is False
        assert rows["RM_SUGAR"]["derived"] is False
        assert rows["RM_SUGAR_QTY"]["derived"] is True
        assert rows["510001"]["derived"] is True
        assert rows["510001"]["row_type"] == "account"
        assert "FG_BREAD" in rows["RM_SUGAR_QTY"].get("formula", "")

        m = _month(grid)
        assert _save(client, "opex_material", "FG_BREAD", m, 1000).status_code == 200
        assert _save(client, "opex_material", "RM_SUGAR", m, 2.5).status_code == 200
        rows = _rows(_grid(client, "opex_material"))
        assert rows["RM_SUGAR_QTY"]["values"].get(m) == 300, rows["RM_SUGAR_QTY"]["values"]
        assert rows["510001"]["values"].get(m) == 750, rows["510001"]["values"]
        # coffee: 1000 * 0.1 = 100 qty, no price set yet => cost 0
        assert rows["RM_COFFEE_QTY"]["values"].get(m) == 100

    def test_derived_rows_rejected(self, client):
        grid = _grid(client, "opex_material")
        m = _month(grid)
        r1 = _save(client, "opex_material", "RM_SUGAR_QTY", m, 99)
        assert r1.status_code == 400, r1.status_code
        assert "calculated" in r1.text.lower()
        r2 = _save(client, "opex_material", "510001", m, 99, row_type="account")
        assert r2.status_code == 400, r2.status_code
        assert "calculated" in r2.text.lower()

    def test_income_statement_wiring(self, client):
        grid = _grid(client, "opex_material")
        m = _month(grid)
        r = client.post(f"{BASE_URL}/api/epbcs/income-statement", json={"pov": POV}, timeout=120)
        assert r.status_code == 200, r.text[:400]
        data = r.json()
        flat = []
        for key in ("rows", "lines", "sections", "groups"):
            if isinstance(data.get(key), list):
                for item in data[key]:
                    flat.append(item)
                    for sub in (item.get("rows") or []) if isinstance(item, dict) else []:
                        flat.append(sub)
        match = [x for x in flat if isinstance(x, dict) and str(x.get("code")) == "510001"]
        assert match, f"account 510001 not found in income statement keys={list(data)}"
        vals = match[0].get("values", {})
        assert vals.get(m) == 750, f"IS 510001 {m}={vals.get(m)} expected 750"


    def test_income_statement_aggregates_across_cost_centre(self, client):
        """The Income Statement POV bar only exposes entity/division/scenario/version, so
        material costs saved from the UI grid (which always includes cost_centre + currency)
        must still roll up — mirrors how normal opex grid lines are matched on CAPEX_POV."""
        grid = _grid(client, "opex_material")
        m = _month(grid)
        stmt_pov = {"entity": POV["entity"], "division": POV["division"],
                    "scenario": POV["scenario"], "version": POV["version"]}
        r = client.post(f"{BASE_URL}/api/epbcs/income-statement", json={"pov": stmt_pov}, timeout=120)
        assert r.status_code == 200, r.text[:300]
        flat = []
        data = r.json()
        for key in ("rows", "lines", "sections", "groups"):
            if isinstance(data.get(key), list):
                for item in data[key]:
                    flat.append(item)
                    for sub in (item.get("rows") or []) if isinstance(item, dict) else []:
                        flat.append(sub)
        match = [x for x in flat if isinstance(x, dict) and str(x.get("code")) == "510001"]
        assert match, ("510001 missing from Income Statement when POV omits cost_centre/currency "
                       "— material/fuel/fleet grids are keyed on the FULL pov_key while the "
                       "statement POV has only 4 dims")
        assert match[0].get("values", {}).get(m) == 750


# ---- Fuel Cost grid ------------------------------------------------------
class TestFuelGrid:
    def test_shape_and_calc(self, client):
        grid = _grid(client, "opex_fuel")
        rows = _rows(grid)
        for code in ("VEH001", "VEH002", "VEH003", "DIESEL_PRICE", "PETROL_PRICE",
                     "TOTAL_DIESEL", "TOTAL_PETROL", "520001", "520002"):
            assert code in rows, f"row {code} missing. got {list(rows)}"
        assert rows["TOTAL_DIESEL"]["derived"] is True
        assert rows["520001"]["derived"] is True and rows["520001"]["row_type"] == "account"
        assert rows["VEH001"]["derived"] is False

        m = _month(grid)
        assert _save(client, "opex_fuel", "VEH001", m, 500).status_code == 200
        assert _save(client, "opex_fuel", "DIESEL_PRICE", m, 3.5).status_code == 200
        rows = _rows(_grid(client, "opex_fuel"))
        assert rows["TOTAL_DIESEL"]["values"].get(m) == 500, rows["TOTAL_DIESEL"]["values"]
        assert rows["520001"]["values"].get(m) == 1750, rows["520001"]["values"]
        assert rows["TOTAL_PETROL"]["values"].get(m) == 0
        assert rows["520002"]["values"].get(m) == 0

    def test_derived_rows_rejected(self, client):
        m = _month(_grid(client, "opex_fuel"))
        assert _save(client, "opex_fuel", "TOTAL_DIESEL", m, 10).status_code == 400
        assert _save(client, "opex_fuel", "520001", m, 10, row_type="account").status_code == 400


# ---- Transportation Fleet grid -------------------------------------------
class TestFleetGrid:
    def test_shape_and_calc(self, client):
        grid = _grid(client, "opex_fleet")
        rows = _rows(grid)
        editable = [c for c, r in rows.items() if not r["derived"]]
        accounts = [c for c, r in rows.items() if r["row_type"] == "account"]
        assert len(editable) == 12, f"expected 12 editable rows, got {len(editable)}: {editable}"
        assert sorted(accounts) == ["530001", "530002", "530003", "530004"], accounts

        m = _month(grid)
        exp = client.post(f"{BASE_URL}/api/epbcs/transport-expenses/list", json={}, timeout=60).json()
        assert any(e["expense_name"] == "Inspection Fee" for e in exp["expenses"])
        assert _save(client, "opex_fleet", "VEH001_INSPECTION_FEE", m, 150).status_code == 200
        rows = _rows(_grid(client, "opex_fleet"))
        assert rows["530001"]["values"].get(m) == 150, rows["530001"]["values"]
        assert rows["530002"]["values"].get(m) == 0

    def test_derived_account_rejected(self, client):
        m = _month(_grid(client, "opex_fleet"))
        assert _save(client, "opex_fleet", "530001", m, 10, row_type="account").status_code == 400


# ---- Regression: existing grid forms still respond ----------------------
class TestRegression:
    @pytest.mark.parametrize("form", ["opex_driver", "opex_other", "revenue_product"])
    def test_existing_grids_ok(self, client, form):
        grid = _grid(client, form)
        assert isinstance(grid.get("rows"), list)
        assert grid.get("months")

    def test_invalid_form_rejected(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/budget-grid",
                        json={"form": "opex_bogus", "pov": POV}, timeout=60)
        assert r.status_code == 400

"""EPBCS Phases A-E backend tests (Testing V2 feedback).

Covers:
  * PHASE A – dimension validation for asset_category (accounts + useful_life)
  * PHASE B – masters/budget Excel template + export + import (one sheet per dim)
  * PHASE C – forecasting vs budgeting baselines/increments; back-compat
  * PHASE D – contracts, WBS projects/tasks, assets validation & edit
  * PHASE E – workforce employees & new hires validation

All test data is cleaned up at end of module.
"""
import io
import os
import time
import uuid

import pytest
import requests
from openpyxl import load_workbook

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL",
                          "https://repo-loader-54.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASSWORD = "admin123"

# Standard POV used across tests
POV = {"entity": "E100", "division": "D10", "cost_centre": "CC100",
       "currency": "USD", "scenario": "BUD", "version": "V1"}


# ---------------------------------------------------------------- fixtures --
@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def hdr(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def created_state():
    """Track ids to clean up at end."""
    return {"contracts": [], "projects": [], "assets": [],
            "employees": [], "hires": [], "budget_lines": [],
            "combos": [], "dims": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup(created_state, hdr):
    yield
    for cid in created_state["contracts"]:
        requests.delete(f"{BASE_URL}/api/epbcs/contracts/{cid}", headers=hdr, timeout=15)
    for pid in created_state["projects"]:
        requests.delete(f"{BASE_URL}/api/epbcs/projects/{pid}", headers=hdr, timeout=15)
    for aid in created_state["assets"]:
        requests.delete(f"{BASE_URL}/api/epbcs/assets/{aid}", headers=hdr, timeout=15)
    for eid in created_state["employees"]:
        requests.delete(f"{BASE_URL}/api/epbcs/employees/{eid}", headers=hdr, timeout=15)
    for hid in created_state["hires"]:
        requests.delete(f"{BASE_URL}/api/epbcs/new-hires/{hid}", headers=hdr, timeout=15)
    for cc, cat in created_state["combos"]:
        requests.post(f"{BASE_URL}/api/epbcs/valid-combos",
                      json={"cost_centre": cc, "asset_category": cat, "valid": False},
                      headers=hdr, timeout=15)
    for did in created_state["dims"]:
        requests.delete(f"{BASE_URL}/api/epbcs/dimensions/{did}", headers=hdr, timeout=15)
    # Reset any budget lines we touched back to method=manual, values={}
    for line in created_state["budget_lines"]:
        requests.post(f"{BASE_URL}/api/epbcs/budget-line",
                      json={**line, "method": "manual", "values": {},
                            "baseline_fc": "prior_month", "baseline_bud": "prior_month",
                            "increment_fc": 0, "increment_bud": 0},
                      headers=hdr, timeout=15)


# ============================================================== PHASE A ====
class TestPhaseADimensions:
    """Asset Category dimension validation."""

    def _post(self, hdr, body):
        return requests.post(f"{BASE_URL}/api/epbcs/dimensions",
                             json=body, headers=hdr, timeout=15)

    def test_asset_category_missing_deprn_expense_account_400(self, hdr):
        r = self._post(hdr, {"dim_type": "asset_category",
                             "code": "TESTAC1", "name": "Test AC 1",
                             "attrs": {"useful_life_months": 36,
                                       "asset_cost_account": "15100",
                                       "accum_deprn_account": "15900",
                                       "cip_cost_account": "15500"}})
        assert r.status_code == 400
        assert "Deprn Expense A/c" in r.text and "mandatory" in r.text

    def test_asset_category_missing_asset_cost_account_400(self, hdr):
        r = self._post(hdr, {"dim_type": "asset_category",
                             "code": "TESTAC2", "name": "Test AC 2",
                             "attrs": {"useful_life_months": 36,
                                       "depreciation_expense_account": "70100",
                                       "accum_deprn_account": "15900",
                                       "cip_cost_account": "15500"}})
        assert r.status_code == 400 and "Asset Cost" in r.text

    def test_asset_category_missing_accum_deprn_400(self, hdr):
        r = self._post(hdr, {"dim_type": "asset_category",
                             "code": "TESTAC3", "name": "Test AC 3",
                             "attrs": {"useful_life_months": 36,
                                       "depreciation_expense_account": "70100",
                                       "asset_cost_account": "15100",
                                       "cip_cost_account": "15500"}})
        assert r.status_code == 400 and "Accum Deprn" in r.text

    def test_asset_category_missing_cip_400(self, hdr):
        r = self._post(hdr, {"dim_type": "asset_category",
                             "code": "TESTAC4", "name": "Test AC 4",
                             "attrs": {"useful_life_months": 36,
                                       "depreciation_expense_account": "70100",
                                       "asset_cost_account": "15100",
                                       "accum_deprn_account": "15900"}})
        assert r.status_code == 400 and "CIP" in r.text

    def test_asset_category_decimal_useful_life_400(self, hdr):
        r = self._post(hdr, {"dim_type": "asset_category",
                             "code": "TESTAC5", "name": "Test AC 5",
                             "attrs": {"useful_life_months": 24.5,
                                       "depreciation_expense_account": "70100",
                                       "asset_cost_account": "15100",
                                       "accum_deprn_account": "15900",
                                       "cip_cost_account": "15500"}})
        assert r.status_code == 400 and "positive whole number" in r.text

    def test_asset_category_duplicate_code_400(self, hdr):
        r = self._post(hdr, {"dim_type": "asset_category",
                             "code": "IT-HW", "name": "Dup Test",
                             "attrs": {"useful_life_months": 36,
                                       "depreciation_expense_account": "70100",
                                       "asset_cost_account": "15100",
                                       "accum_deprn_account": "15900",
                                       "cip_cost_account": "15500"}})
        assert r.status_code == 400 and "already exists" in r.text

    def test_asset_category_valid_saves_then_delete(self, hdr, created_state):
        code = "TESTAC_OK"
        r = self._post(hdr, {"dim_type": "asset_category",
                             "code": code, "name": "Test AC OK",
                             "attrs": {"useful_life_months": 48,
                                       "depreciation_expense_account": "70100",
                                       "asset_cost_account": "15100",
                                       "accum_deprn_account": "15900",
                                       "cip_cost_account": "15500"}})
        assert r.status_code == 200, r.text
        did = r.json()["id"]
        # Verify persistence
        g = requests.get(f"{BASE_URL}/api/epbcs/dimensions?dim_type=asset_category",
                         headers=hdr, timeout=15)
        assert g.status_code == 200
        assert any(d["code"] == code for d in g.json())
        # Cleanup right away
        d = requests.delete(f"{BASE_URL}/api/epbcs/dimensions/{did}",
                            headers=hdr, timeout=15)
        assert d.status_code == 200


# ============================================================== PHASE B ====
class TestPhaseBExcel:
    def test_masters_template_one_sheet_per_dim(self, hdr):
        r = requests.get(f"{BASE_URL}/api/epbcs/upload/template?kind=masters",
                         headers=hdr, timeout=30)
        assert r.status_code == 200
        wb = load_workbook(io.BytesIO(r.content), read_only=True)
        expected = {"Entities", "Divisions", "Cost Centres", "Accounts",
                    "Currencies", "Scenarios", "Versions", "Drivers",
                    "Asset Categories", "Grades", "Positions"}
        assert expected <= set(wb.sheetnames), f"missing: {expected - set(wb.sheetnames)}"
        # Asset Categories sheet must have the 4 account columns
        ac = wb["Asset Categories"]
        hdrs = [ac.cell(row=1, column=c).value for c in range(1, ac.max_column + 1)]
        for col in ("Useful Life Months", "Deprn Expense Account",
                    "Asset Cost Account", "Accum Deprn Account", "CIP Cost Account"):
            assert col in hdrs, f"Asset Categories missing column {col}"
        # Entities has only Base Currency attr column (no random columns)
        ent_hdrs = [wb["Entities"].cell(row=1, column=c).value
                    for c in range(1, wb["Entities"].max_column + 1)]
        assert ent_hdrs == ["Code", "Name", "Base Currency"]

    def test_masters_export_and_upsert_roundtrip(self, hdr):
        r = requests.get(f"{BASE_URL}/api/epbcs/upload/export-masters",
                         headers=hdr, timeout=30)
        assert r.status_code == 200
        content = r.content
        # count members across sheets (skip header)
        wb = load_workbook(io.BytesIO(content), read_only=True)
        total = 0
        for sn in wb.sheetnames:
            ws = wb[sn]
            for row in ws.iter_rows(min_row=2, values_only=True):
                if row and row[0]:
                    total += 1
        assert total > 0, "export should contain existing masters"
        # Upsert
        files = {"file": ("export.xlsx", content,
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        u = requests.post(f"{BASE_URL}/api/epbcs/upload/masters?mode=upsert",
                          headers={"Authorization": hdr["Authorization"]},
                          data={"mode": "upsert"}, files=files, timeout=60)
        assert u.status_code == 200, u.text
        result = u.json()
        assert result["failed"] == 0, f"errors: {result.get('errors')}"
        assert result["created"] == 0, "no new members expected on round-trip"
        assert result["updated"] == total, \
            f"expected {total} updated, got {result['updated']}"

    def test_budget_template_prefill_and_upload(self, hdr, created_state):
        params = ("kind=budget&form=opex_other&entity=E100&division=D10"
                  "&cost_centre=CC100&currency=USD&scenario=BUD&version=V1")
        r = requests.get(f"{BASE_URL}/api/epbcs/upload/template?{params}",
                         headers=hdr, timeout=30)
        assert r.status_code == 200
        wb = load_workbook(io.BytesIO(r.content), read_only=True)
        ws = wb.active
        hdrs = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
        assert "Form" in hdrs and "Account" in hdrs
        # find first data row with account 50900 (opex_other)
        target_row = None
        acct_col = hdrs.index("Account") + 1
        for row_ix in range(2, ws.max_row + 1):
            acct = ws.cell(row=row_ix, column=acct_col).value
            if acct == "50900":
                target_row = row_ix
                break
        assert target_row is not None, "template should prefill account 50900"
        # Find a plannable month header (any YYYY-MM)
        month_col = None
        month_label = None
        for i, h in enumerate(hdrs, 1):
            if isinstance(h, str) and len(h) == 7 and h[4] == "-" and h[:4].isdigit():
                if h > "2026-07":  # plannable
                    month_col = i
                    month_label = h
                    break
        assert month_col is not None
        # write to a fresh workbook copy (openpyxl read_only can't write) → rebuild
        wb2 = load_workbook(io.BytesIO(r.content))
        wb2.active.cell(row=target_row, column=month_col, value=1234.56)
        buf = io.BytesIO(); wb2.save(buf); buf.seek(0)
        files = {"file": ("bud.xlsx", buf.getvalue(),
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        up = requests.post(f"{BASE_URL}/api/epbcs/upload/budget",
                           headers={"Authorization": hdr["Authorization"]},
                           files=files, timeout=30)
        assert up.status_code == 200, up.text
        assert up.json()["saved"] >= 1, up.text
        # verify via budget-grid
        g = requests.post(f"{BASE_URL}/api/epbcs/budget-grid",
                          json={"form": "opex_other", "pov": POV},
                          headers=hdr, timeout=15)
        assert g.status_code == 200
        row_50900 = next((r for r in g.json()["rows"] if r["code"] == "50900"), None)
        assert row_50900, "row 50900 not found in grid"
        assert abs(row_50900["values"].get(month_label, 0) - 1234.56) < 0.01
        created_state["budget_lines"].append(
            {"form": "opex_other", "pov": POV, "code": "50900"})


# ============================================================== PHASE C ====
class TestPhaseCCalcEngine:
    def test_budget_grid_returns_both_baseline_lists(self, hdr):
        r = requests.post(f"{BASE_URL}/api/epbcs/budget-grid",
                          json={"form": "opex_other", "pov": POV},
                          headers=hdr, timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data["baselines_fc"] == ["prior_month", "cy_budget", "cy_avg"]
        assert data["baselines_bud"] == ["prior_month", "cy_budget", "cy_actual", "cy_avg"]
        # each row exposes both baseline+increment sets
        row = data["rows"][0]
        for k in ("baseline_fc", "increment_fc", "baseline_bud", "increment_bud"):
            assert k in row, f"row missing {k}"

    def test_calculated_fc_prior_month_bud_cy_avg(self, hdr, created_state):
        # Set line: fc=prior_month +10%, bud=cy_avg +20%
        payload = {"form": "opex_other", "pov": POV, "code": "50900",
                   "row_type": "account", "method": "calculated",
                   "baseline_fc": "prior_month", "increment_fc": 10,
                   "baseline_bud": "cy_avg", "increment_bud": 20}
        r = requests.post(f"{BASE_URL}/api/epbcs/budget-line",
                          json=payload, headers=hdr, timeout=15)
        assert r.status_code == 200, r.text
        created_state["budget_lines"].append(
            {"form": "opex_other", "pov": POV, "code": "50900"})
        # Compute grid
        g = requests.post(f"{BASE_URL}/api/epbcs/budget-grid",
                          json={"form": "opex_other", "pov": POV},
                          headers=hdr, timeout=15)
        data = g.json()
        row = next(r for r in data["rows"] if r["code"] == "50900")
        vals = row["values"]
        # Forecast months: 2026-08..2026-12; each = prev * 1.10 starting from actual 2026-07
        v_07 = vals["2026-07"]
        assert v_07 > 0, "expected actuals for 2026-07"
        assert abs(vals["2026-08"] - round(v_07 * 1.10, 2)) < 0.02
        assert abs(vals["2026-09"] - round(vals["2026-08"] * 1.10, 2)) < 0.02
        # Budget months (>=2027): should equal avg-of-2026 * 1.20 (constant)
        cy_vals = [vals[f"2026-{mm:02d}"] for mm in range(1, 13)]
        avg = sum(cy_vals) / 12
        expected = round(avg * 1.20, 2)
        v_2027_01 = vals["2027-01"]
        assert abs(v_2027_01 - expected) < 0.05, \
            f"2027-01={v_2027_01}, expected~{expected}"
        # All budget months should be equal (constant avg-based)
        assert abs(vals["2027-06"] - v_2027_01) < 0.05

    def test_forecasting_baseline_cy_actual_rejected(self, hdr):
        r = requests.post(f"{BASE_URL}/api/epbcs/budget-line",
                          json={"form": "opex_other", "pov": POV, "code": "50900",
                                "row_type": "account", "method": "calculated",
                                "baseline_fc": "cy_actual", "increment_fc": 5,
                                "baseline_bud": "prior_month", "increment_bud": 0},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "Forecasting baseline" in r.text

    def test_manual_negative_rejected(self, hdr):
        r = requests.post(f"{BASE_URL}/api/epbcs/budget-line",
                          json={"form": "opex_other", "pov": POV, "code": "50900",
                                "row_type": "account", "method": "manual",
                                "values": {"2027-01": -100}},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "positive number" in r.text


# ============================================================== PHASE D ====
class TestPhaseDContracts:
    C_POV = {"entity": "E100", "division": "D10", "cost_centre": "CC100",
             "currency": "USD", "scenario": "BUD", "version": "V1",
             "account": "40200"}  # not actually used by contracts POV keys

    def _post(self, hdr, body):
        return requests.post(f"{BASE_URL}/api/epbcs/contracts",
                             json=body, headers=hdr, timeout=15)

    def test_missing_mandatory_fields(self, hdr):
        # missing cost_centre
        r = self._post(hdr, {"form": "revenue_contract", "pov": self.C_POV,
                             "start_date": "2027-01-01", "end_date": "2027-06-30",
                             "currency": "USD", "spread_method": "even",
                             "contract_value": 1000})
        assert r.status_code == 400 and "Cost Centre" in r.text and "mandatory" in r.text

        # missing spread_method
        r = self._post(hdr, {"form": "revenue_contract", "pov": self.C_POV,
                             "cost_centre": "CC100",
                             "start_date": "2027-01-01", "end_date": "2027-06-30",
                             "currency": "USD", "contract_value": 1000})
        assert r.status_code == 400 and "Spread Method" in r.text

    def test_contract_value_negative(self, hdr):
        r = self._post(hdr, {"form": "revenue_contract", "pov": self.C_POV,
                             "cost_centre": "CC100",
                             "start_date": "2027-01-01", "end_date": "2027-06-30",
                             "currency": "USD", "spread_method": "even",
                             "contract_value": -500})
        assert r.status_code == 400 and "positive number" in r.text

    def test_manual_spread_total_mismatch(self, hdr):
        r = self._post(hdr, {"form": "revenue_contract", "pov": self.C_POV,
                             "cost_centre": "CC100",
                             "start_date": "2027-01-01", "end_date": "2027-03-31",
                             "currency": "USD", "spread_method": "manual",
                             "contract_value": 1000,
                             "allocations": {"2027-01": 100, "2027-02": 200,
                                             "2027-03": 300}})
        assert r.status_code == 400 and "must equal" in r.text

    def test_manual_allocation_outside_period(self, hdr):
        r = self._post(hdr, {"form": "revenue_contract", "pov": self.C_POV,
                             "cost_centre": "CC100",
                             "start_date": "2027-01-01", "end_date": "2027-03-31",
                             "currency": "USD", "spread_method": "manual",
                             "contract_value": 600,
                             "allocations": {"2027-01": 200, "2027-02": 200,
                                             "2027-03": 100, "2027-06": 100}})
        assert r.status_code == 400 and "outside the contract period" in r.text

    def test_valid_manual_contract_saves(self, hdr, created_state):
        r = self._post(hdr, {"form": "revenue_contract", "pov": self.C_POV,
                             "cost_centre": "CC100",
                             "start_date": "2027-01-01", "end_date": "2027-03-31",
                             "currency": "USD", "spread_method": "manual",
                             "contract_value": 600,
                             "allocations": {"2027-01": 200, "2027-02": 200,
                                             "2027-03": 200}})
        assert r.status_code == 200, r.text
        cid = r.json()["id"]
        created_state["contracts"].append(cid)
        assert r.json()["contract_value"] == 600


class TestPhaseDCapexProjects:
    P_POV = {"entity": "E100", "division": "D10",
             "scenario": "BUD", "version": "V1"}

    @pytest.fixture(scope="class", autouse=True)
    def _combo_setup(self, hdr, created_state):
        r = requests.post(f"{BASE_URL}/api/epbcs/valid-combos",
                          json={"cost_centre": "CC400",
                                "asset_category": "IT-HW", "valid": True},
                          headers=hdr, timeout=15)
        assert r.status_code == 200
        created_state["combos"].append(("CC400", "IT-HW"))

    @pytest.fixture(scope="class")
    def project_id(self, hdr, created_state):
        r = requests.post(f"{BASE_URL}/api/epbcs/projects",
                          json={"pov": self.P_POV, "project_name": "TEST Project",
                                "cost_centre": "CC400"},
                          headers=hdr, timeout=15)
        assert r.status_code == 200, r.text
        pid = r.json()["id"]
        created_state["projects"].append(pid)
        return pid

    def test_task_missing_task_name(self, hdr, project_id):
        r = requests.post(f"{BASE_URL}/api/epbcs/projects/{project_id}/tasks",
                          json={"start_date": "2027-01-01", "end_date": "2027-06-30",
                                "asset_category": "IT-HW", "currency": "USD",
                                "spread_method": "even", "total_budget": 12000},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "Task Name" in r.text

    def test_task_manual_outside_period(self, hdr, project_id):
        r = requests.post(f"{BASE_URL}/api/epbcs/projects/{project_id}/tasks",
                          json={"task_name": "T1", "start_date": "2027-01-01",
                                "end_date": "2027-03-31", "asset_category": "IT-HW",
                                "currency": "USD", "spread_method": "manual",
                                "allocations": {"2027-01": 100, "2027-08": 100}},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "outside the task period" in r.text

    def test_project_edit_name_description(self, hdr, project_id):
        r = requests.post(f"{BASE_URL}/api/epbcs/projects",
                          json={"id": project_id,
                                "project_name": "TEST Project Updated",
                                "description": "Updated desc"},
                          headers=hdr, timeout=15)
        assert r.status_code == 200
        assert r.json()["project_name"] == "TEST Project Updated"
        assert r.json()["description"] == "Updated desc"


class TestPhaseDCapexAssets:
    A_POV = {"entity": "E100", "division": "D10",
             "scenario": "BUD", "version": "V1"}

    def _post(self, hdr, body):
        return requests.post(f"{BASE_URL}/api/epbcs/assets",
                             json=body, headers=hdr, timeout=15)

    def test_asset_missing_purchase_date(self, hdr):
        # combo already created by projects test class; ensure exists
        r = self._post(hdr, {"pov": self.A_POV, "cost_centre": "CC400",
                             "asset_category": "IT-HW", "currency": "USD",
                             "capitalization_start": "2027-01-01",
                             "units": 1, "rate": 1000})
        assert r.status_code == 400 and "Purchase Date" in r.text

    def test_asset_units_decimal(self, hdr):
        r = self._post(hdr, {"pov": self.A_POV, "cost_centre": "CC400",
                             "asset_category": "IT-HW", "currency": "USD",
                             "purchase_date": "2027-01-15",
                             "capitalization_start": "2027-02-01",
                             "units": 2.5, "rate": 1000})
        assert r.status_code == 400 and "positive whole number" in r.text

    def test_asset_rate_zero(self, hdr):
        r = self._post(hdr, {"pov": self.A_POV, "cost_centre": "CC400",
                             "asset_category": "IT-HW", "currency": "USD",
                             "purchase_date": "2027-01-15",
                             "capitalization_start": "2027-02-01",
                             "units": 2, "rate": 0})
        assert r.status_code == 400 and "Rate" in r.text

    def test_asset_valid_useful_life_from_category(self, hdr, created_state):
        r = self._post(hdr, {"pov": self.A_POV, "cost_centre": "CC400",
                             "asset_category": "IT-HW", "currency": "USD",
                             "purchase_date": "2027-01-15",
                             "capitalization_start": "2027-02-01",
                             "units": 2, "rate": 1000})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["useful_life_months"] == 36, \
            f"expected 36 from IT-HW, got {body.get('useful_life_months')}"
        created_state["assets"].append(body["id"])


# ============================================================== PHASE E ====
class TestPhaseEWorkforce:
    W_POV = {"entity": "E100", "division": "D10",
             "scenario": "BUD", "version": "V1"}

    def test_employee_missing_position(self, hdr):
        r = requests.post(f"{BASE_URL}/api/epbcs/employees",
                          json={"pov": self.W_POV,
                                "employee_code": f"TESTEMP_{uuid.uuid4().hex[:4]}",
                                "employee_name": "Test Emp",
                                "cost_centre": "CC100", "grade": "G1",
                                "employee_category": "Permanent"},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "Position" in r.text

    def test_employee_duplicate_code(self, hdr, created_state):
        code = f"TESTEMP_{uuid.uuid4().hex[:6]}"
        body = {"pov": self.W_POV, "employee_code": code,
                "employee_name": "Test Emp", "cost_centre": "CC100",
                "position": "P01", "grade": "G1",
                "employee_category": "Permanent",
                "monthly": {"60100": 5000}}
        r = requests.post(f"{BASE_URL}/api/epbcs/employees",
                          json=body, headers=hdr, timeout=15)
        assert r.status_code == 200, r.text
        created_state["employees"].append(r.json()["id"])
        r2 = requests.post(f"{BASE_URL}/api/epbcs/employees",
                           json=body, headers=hdr, timeout=15)
        assert r2.status_code == 400 and "already exists" in r2.text

    def test_new_hire_missing_nationality(self, hdr):
        r = requests.post(f"{BASE_URL}/api/epbcs/new-hires",
                          json={"pov": self.W_POV, "cost_centre": "CC100",
                                "position": "P01", "grade": "G1",
                                "start_date": "2027-03-01",
                                "employee_category": "Permanent",
                                "headcounts": 2},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "Nationality" in r.text

    def test_new_hire_decimal_headcounts(self, hdr):
        r = requests.post(f"{BASE_URL}/api/epbcs/new-hires",
                          json={"pov": self.W_POV, "cost_centre": "CC100",
                                "position": "P01", "grade": "G1",
                                "start_date": "2027-03-01",
                                "nationality_type": "National",
                                "employee_category": "Permanent",
                                "headcounts": 2.5},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "positive whole number" in r.text

    def test_new_hire_zero_headcounts(self, hdr):
        r = requests.post(f"{BASE_URL}/api/epbcs/new-hires",
                          json={"pov": self.W_POV, "cost_centre": "CC100",
                                "position": "P01", "grade": "G1",
                                "start_date": "2027-03-01",
                                "nationality_type": "National",
                                "employee_category": "Permanent",
                                "headcounts": 0},
                          headers=hdr, timeout=15)
        assert r.status_code == 400 and "positive whole number" in r.text

    def test_new_hire_valid(self, hdr, created_state):
        r = requests.post(f"{BASE_URL}/api/epbcs/new-hires",
                          json={"pov": self.W_POV, "cost_centre": "CC100",
                                "position": "P01", "grade": "G1",
                                "start_date": "2027-03-01",
                                "nationality_type": "National",
                                "employee_category": "Permanent",
                                "headcounts": 3},
                          headers=hdr, timeout=15)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["headcounts"] == 3 and isinstance(body["headcounts"], int)
        created_state["hires"].append(body["id"])

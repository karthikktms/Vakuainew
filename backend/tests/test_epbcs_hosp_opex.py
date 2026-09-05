"""EPBCS — Hospitality EXPENSE budgeting (opex_hosp_form1 / opex_hosp_form2).

Covers: forms catalog, grid shape/groups/domain filtering, seed-demo,
total row arithmetic, editability rules, budget-year ratio carry-forward,
and revenue-form regression (no expense rows leaked in).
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
POV = {"entity": "E300", "line_of_business": "LOB1", "department": "DEPT1", "version": "V1"}

EXPENSE_TOTAL_CODES = ["rooms_expense", "fnb_expense", "hv_rooms_expense", "hc_rooms_expense",
                       "admin_general_expense", "security_expense", "sales_marketing_expense",
                       "hr_expense", "is_expense", "engineering_expense"]

EXPECTED_GROUPS = [
    ("exp_occ", "A. Occupancy Drivers"),
    ("exp_rooms", "B. Rooms Expense"),
    ("exp_fnb", "C. F&B Expense"),
    ("exp_hv", "D. Heritage Village Expense"),
    ("exp_hc", "E. Health Club Expense"),
    ("exp_other", "F. Admin, Security, Sales & Marketing, HR Expense"),
    ("exp_is_eng", "G. IS & Engineering Expense"),
    ("exp_total", "Total Hospitality Expense"),
]

EXPECTED_GROUPS_FORM2 = [g for g in EXPECTED_GROUPS if g[0] != "exp_occ"]

REVENUE_GROUP_KEYS = ["room", "fnb_driver", "room_rev", "fnb_rev", "hv_rev", "hc_rev", "other_rev", "total"]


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


def _grid(client, form):
    r = client.post(f"{BASE_URL}/api/epbcs/hospitality/grid", json={"form": form, "pov": POV}, timeout=90)
    assert r.status_code == 200, f"{form} grid {r.status_code}: {r.text[:300]}"
    return r.json()


def _rows(grid):
    return {row["code"]: row for g in grid["groups"] for row in g["rows"]}


# ---- forms catalog ----
class TestFormsCatalog:
    def test_opex_hosp_forms_registered(self, client):
        r = client.get(f"{BASE_URL}/api/epbcs/forms", timeout=60)
        assert r.status_code == 200, r.text[:300]
        data = r.json()
        forms = data if isinstance(data, list) else data.get("forms", [])
        by_key = {f["key"]: f for f in forms}
        for k in ("opex_hosp_form1", "opex_hosp_form2"):
            assert k in by_key, f"{k} missing from forms catalog"
            assert by_key[k]["section"] == "opex"

    def test_invalid_form_rejected(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/hospitality/grid",
                        json={"form": "bogus_form", "pov": POV}, timeout=60)
        assert r.status_code == 400


# ---- seed demo ----
class TestSeedDemo:
    def test_seed_demo(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/hospitality/seed-demo", json={"pov": POV}, timeout=180)
        assert r.status_code == 200, r.text[:300]
        assert r.json().get("ok") is True
        assert r.json().get("seeded", 0) > 0


# ---- form1 (CY forecast) ----
class TestOpexHospForm1:
    def test_groups_order_and_labels(self, client):
        grid = _grid(client, "opex_hosp_form1")
        got = [(g["key"], g["label"]) for g in grid["groups"]]
        assert got == EXPECTED_GROUPS, f"groups mismatch: {got}"

    def test_twelve_cy_months(self, client):
        grid = _grid(client, "opex_hosp_form1")
        assert len(grid["months"]) == 12
        cy = str(grid["cy_year"])
        assert all(m.startswith(cy) for m in grid["months"])

    def test_no_revenue_rows_leaked(self, client):
        rows = _rows(_grid(client, "opex_hosp_form1"))
        for c in ("room_nights", "total_hospitality_revenue", "fnb_revenue", "total_cc"):
            assert c not in rows, f"revenue row {c} leaked into opex grid"

    def test_all_expense_rows_present(self, client):
        rows = _rows(_grid(client, "opex_hosp_form1"))
        for c in EXPENSE_TOTAL_CODES + ["occupancy_rooms", "available_rooms",
                                        "occupancy_rate", "total_hospitality_expense"]:
            assert c in rows, f"{c} missing"

    def test_total_row_equals_sum_of_lines(self, client):
        grid = _grid(client, "opex_hosp_form1")
        rows = _rows(grid)
        for m in grid["months"]:
            expected = round(sum(rows[c]["values"].get(m, 0) for c in EXPENSE_TOTAL_CODES), 2)
            actual = rows["total_hospitality_expense"]["values"].get(m, 0)
            assert abs(actual - expected) < 0.05, f"{m}: total {actual} != sum {expected}"

    def test_non_zero_values_after_seed(self, client):
        grid = _grid(client, "opex_hosp_form1")
        rows = _rows(grid)
        zero_rows = []
        for c in EXPENSE_TOTAL_CODES:
            zeros = [m for m in grid["months"] if not rows[c]["values"].get(m)]
            if zeros:
                zero_rows.append((c, zeros))
        assert not zero_rows, f"rows with zero months after seed: {zero_rows}"

    def test_flat_rows_editable_all_months(self, client):
        grid = _grid(client, "opex_hosp_form1")
        rows = _rows(grid)
        for c in ("occupancy_rooms", "available_rooms"):
            assert set(rows[c]["manual_months"]) == set(grid["months"]), f"{c} not editable in all months"
        actual_months = [m for m in grid["months"] if m <= grid["actuals_through"]]
        for c in ("admin_general_expense", "security_expense", "sales_marketing_expense", "hr_expense"):
            assert set(rows[c]["manual_months"]) == set(actual_months), f"{c} should only be editable in actual months"

    def test_derived_rows_not_editable(self, client):
        rows = _rows(_grid(client, "opex_hosp_form1"))
        for c in ("occupancy_rate", "total_hospitality_expense"):
            assert rows[c]["kind"] == "derived"
            assert rows[c]["manual_months"] == []

    def test_ratio_rows_editable_only_in_actuals(self, client):
        grid = _grid(client, "opex_hosp_form1")
        rows = _rows(grid)
        at = grid["actuals_through"]
        for c in ("rooms_expense", "fnb_expense", "is_expense", "engineering_expense"):
            assert set(rows[c]["manual_months"]) == {m for m in grid["months"] if m <= at}, c

    def test_occupancy_rate_computed(self, client):
        grid = _grid(client, "opex_hosp_form1")
        rows = _rows(grid)
        for m in grid["months"]:
            occ, avail = rows["occupancy_rooms"]["values"][m], rows["available_rooms"]["values"][m]
            exp = round(occ / avail, 4) if avail else 0
            assert abs(rows["occupancy_rate"]["values"][m] - exp) < 0.001, m


# ---- edit / persist ----
class TestEditPersist:
    def test_edit_manual_cell_persists_and_total_recalcs(self, client):
        grid = _grid(client, "opex_hosp_form1")
        rows = _rows(grid)
        month = grid["actuals_through"] if grid["actuals_through"] in grid["months"] else grid["months"][0]
        old = rows["admin_general_expense"]["values"][month]
        old_total = rows["total_hospitality_expense"]["values"][month]
        new = round(old + 1234.0, 2)
        r = client.post(f"{BASE_URL}/api/epbcs/hospitality/line",
                        json={"form": "opex_hosp_form1", "pov": POV, "code": "admin_general_expense",
                              "month": month, "value": new}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        rows2 = _rows(_grid(client, "opex_hosp_form1"))
        assert rows2["admin_general_expense"]["values"][month] == new
        assert abs(rows2["total_hospitality_expense"]["values"][month] - (old_total + 1234.0)) < 0.05
        # restore
        client.post(f"{BASE_URL}/api/epbcs/hospitality/line",
                    json={"form": "opex_hosp_form1", "pov": POV, "code": "admin_general_expense",
                          "month": month, "value": old}, timeout=60)

    def test_negative_value_rejected(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/hospitality/line",
                        json={"form": "opex_hosp_form1", "pov": POV, "code": "security_expense",
                              "month": _grid(client, "opex_hosp_form1")["months"][0], "value": -5}, timeout=60)
        assert r.status_code == 400

    def test_derived_row_edit_rejected(self, client):
        r = client.post(f"{BASE_URL}/api/epbcs/hospitality/line",
                        json={"form": "opex_hosp_form1", "pov": POV, "code": "occupancy_rate",
                              "month": _grid(client, "opex_hosp_form1")["months"][0], "value": 1}, timeout=60)
        assert r.status_code == 400

    def test_forecast_month_ratio_row_edit_rejected(self, client):
        grid = _grid(client, "opex_hosp_form1")
        fut = [m for m in grid["months"] if m > grid["actuals_through"]]
        if not fut:
            pytest.skip("no forecast months")
        r = client.post(f"{BASE_URL}/api/epbcs/hospitality/line",
                        json={"form": "opex_hosp_form1", "pov": POV, "code": "rooms_expense",
                              "month": fut[0], "value": 10}, timeout=60)
        assert r.status_code == 400


# ---- form2 (budget year) ----
class TestOpexHospForm2:
    def test_36_months_and_same_groups(self, client):
        grid = _grid(client, "opex_hosp_form2")
        assert len(grid["months"]) == 12, len(grid["months"])
        assert grid["months"][0].startswith(str(grid["by_year"])), grid["months"]
        assert [(g["key"], g["label"]) for g in grid["groups"]] == EXPECTED_GROUPS_FORM2

    def test_budget_year_total_positive(self, client):
        grid = _grid(client, "opex_hosp_form2")
        rows = _rows(grid)
        by = [m for m in grid["months"] if m.startswith(str(grid["by_year"]))]
        assert len(by) == 12
        zeros = [m for m in by if rows["total_hospitality_expense"]["values"].get(m, 0) <= 0]
        assert not zeros, f"BY months with non-positive total expense: {zeros}"

    def test_budget_year_each_line_positive(self, client):
        """Every expense line should carry forward into BY via CY same-month ratio."""
        grid = _grid(client, "opex_hosp_form2")
        rows = _rows(grid)
        by = [m for m in grid["months"] if m.startswith(str(grid["by_year"]))]
        bad = {c: [m for m in by if rows[c]["values"].get(m, 0) <= 0] for c in EXPENSE_TOTAL_CODES}
        bad = {c: v for c, v in bad.items() if v}
        assert not bad, f"BY zero-valued expense lines: { {c: len(v) for c, v in bad.items()} }"

    def test_total_row_sum_in_all_36_months(self, client):
        grid = _grid(client, "opex_hosp_form2")
        rows = _rows(grid)
        for m in grid["months"]:
            expected = round(sum(rows[c]["values"].get(m, 0) for c in EXPENSE_TOTAL_CODES), 2)
            assert abs(rows["total_hospitality_expense"]["values"].get(m, 0) - expected) < 0.05, m


# ---- revenue regression ----
class TestRevenueRegression:
    @pytest.mark.parametrize("form", ["revenue_hosp_form1", "revenue_hosp_form2"])
    def test_revenue_groups_unchanged(self, client, form):
        grid = _grid(client, form)
        keys = [g["key"] for g in grid["groups"]]
        assert keys == REVENUE_GROUP_KEYS, keys
        rows = _rows(grid)
        for c in EXPENSE_TOTAL_CODES + ["occupancy_rate", "total_hospitality_expense"]:
            assert c not in rows, f"expense row {c} leaked into {form}"

    def test_revenue_total_still_computes(self, client):
        grid = _grid(client, "revenue_hosp_form1")
        rows = _rows(grid)
        for m in grid["months"]:
            tot = rows["total_hospitality_revenue"]["values"][m]
            parts = round(sum(rows[c]["values"][m] for c in
                              ["total_rooms_revenue", "total_fnb_revenue", "total_hv_revenue",
                               "total_hc_revenue", "total_other_revenue"]), 2)
            assert abs(tot - parts) < 0.05, m
            assert tot > 0, f"revenue total zero at {m}"

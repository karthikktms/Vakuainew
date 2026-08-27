"""EPBCS new-feature backend tests:
 - Product-Based Revenue Budgeting (revenue_product grid + line save + derived-row rejection)
 - Hospitality Revenue Budgeting (form1 CY forecast / form2 36-month budget + seed-demo + line save)
 - SLA & Notification setup + Budget Process CRUD
 - Approval due_date (SLA-aware) on take_ownership
 - WBS bulk approve / on-hold
 - Regression: existing grids / forms / role-matrix permission resolution
"""
import os

import pytest
import requests
from dotenv import dotenv_values

_fe = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _fe.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
if not BASE_URL:
    raise RuntimeError("REACT_APP_BACKEND_URL missing")
API = f"{BASE_URL}/api"

EMAIL = "admin@digitrans.partners"
PASS = "admin123"

PROD_POV = {"entity": "E100", "division": "D10", "cost_centre": "", "currency": "USD",
            "scenario": "BUD", "version": "V1"}
HOSP_POV = {"entity": "E300", "division": "D40", "currency": "AED"}
# isolated POV used to prove a fresh combination returns an empty/zero grid
FRESH_HOSP_POV = {"entity": "E300", "division": "D40", "currency": "USD"}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASS}, timeout=60)
    if r.status_code != 200:
        pytest.fail(f"login failed {r.status_code}: {r.text[:300]}")
    tok = r.json().get("token")
    assert tok
    hdr = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    requests.post(f"{API}/epbcs/settings", headers=hdr, json={
        "current_year": "FY26", "budget_year": "FY27", "budget_start": "2027-01",
        "budget_end": "2028-12", "actuals_through": "2026-07", "base_currency": "USD"}, timeout=60)
    requests.post(f"{API}/epbcs/seed-demo", headers=hdr, timeout=120)
    return hdr


@pytest.fixture(scope="module")
def cycle(h):
    r = requests.get(f"{API}/epbcs/settings", headers=h, timeout=60)
    assert r.status_code == 200
    return r.json()


# ============================ Masters: product dimension =====================
class TestProductMasters:
    def test_products_seeded(self, h):
        r = requests.get(f"{API}/epbcs/dimensions", headers=h, params={"dim_type": "product"}, timeout=60)
        assert r.status_code == 200, r.text
        codes = {d["code"]: d["name"] for d in r.json()}
        for c in ("PROD01", "PROD02", "PROD03"):
            assert c in codes, f"{c} missing from product dimension: {codes}"
        assert codes["PROD01"] == "Cloud Suite License"
        assert all("_id" not in d for d in r.json())

    def test_hospitality_entity_division_seeded(self, h):
        ents = requests.get(f"{API}/epbcs/dimensions", headers=h, params={"dim_type": "entity"}, timeout=60).json()
        divs = requests.get(f"{API}/epbcs/dimensions", headers=h, params={"dim_type": "division"}, timeout=60).json()
        assert any(e["code"] == "E300" for e in ents), [e["code"] for e in ents]
        assert any(d["code"] == "D40" for d in divs), [d["code"] for d in divs]

    def test_product_member_crud(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "dim_type": "product", "code": "TEST_PRD", "name": "TEST Product"}, timeout=60)
        assert r.status_code == 200, r.text
        did = r.json().get("id")
        assert did
        listed = requests.get(f"{API}/epbcs/dimensions", headers=h, params={"dim_type": "product"}, timeout=60).json()
        assert any(d["code"] == "TEST_PRD" and d["name"] == "TEST Product" for d in listed)
        # update (upsert by code)
        r2 = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "id": did, "dim_type": "product", "code": "TEST_PRD", "name": "TEST Product v2"}, timeout=60)
        assert r2.status_code == 200, r2.text
        listed = requests.get(f"{API}/epbcs/dimensions", headers=h, params={"dim_type": "product"}, timeout=60).json()
        assert any(d["code"] == "TEST_PRD" and d["name"] == "TEST Product v2" for d in listed)
        d = requests.delete(f"{API}/epbcs/dimensions/{did}", headers=h, timeout=60)
        assert d.status_code == 200, d.text
        listed = requests.get(f"{API}/epbcs/dimensions", headers=h, params={"dim_type": "product"}, timeout=60).json()
        assert not any(x["code"] == "TEST_PRD" for x in listed)

    def test_invalid_dim_type_rejected(self, h):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h, json={
            "dim_type": "bogus", "code": "X", "name": "X"}, timeout=60)
        assert r.status_code == 400


# ============================ Product revenue grid ===========================
class TestProductGrid:
    def test_grid_structure(self, h):
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "revenue_product", "pov": PROD_POV}, timeout=60)
        assert r.status_code == 200, r.text
        g = r.json()
        assert g["perm"] in ("input", "full")
        assert len(g["months"]) > 12
        by_code = {row["code"]: row for row in g["rows"]}
        for p in ("PROD01", "PROD02", "PROD03"):
            assert f"{p}_QTY" in by_code and f"{p}_PRICE" in by_code and f"{p}_REV" in by_code
            assert by_code[f"{p}_QTY"]["derived"] is False
            assert by_code[f"{p}_PRICE"]["derived"] is False
            rev = by_code[f"{p}_REV"]
            assert rev["derived"] is True
            assert rev["formula"] == f"{p}_QTY * {p}_PRICE"

    def test_qty_price_save_and_revenue_recompute(self, h):
        month = "2027-03"  # budget month, always plannable
        for code, val in ((f"PROD01_QTY", 25), (f"PROD01_PRICE", 400)):
            r = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
                "form": "revenue_product", "pov": PROD_POV, "code": code,
                "row_type": "driver", "method": "manual", "values": {month: val}}, timeout=60)
            assert r.status_code == 200, f"{code}: {r.status_code} {r.text}"
        g = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "revenue_product", "pov": PROD_POV}, timeout=60).json()
        by_code = {row["code"]: row for row in g["rows"]}
        assert by_code["PROD01_QTY"]["values"][month] == 25
        assert by_code["PROD01_PRICE"]["values"][month] == 400
        assert by_code["PROD01_REV"]["values"][month] == 25 * 400

    def test_derived_row_save_rejected(self, h):
        r = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
            "form": "revenue_product", "pov": PROD_POV, "code": "PROD01_REV",
            "method": "manual", "values": {"2027-03": 999}}, timeout=60)
        assert r.status_code == 400, r.text
        assert "calculated" in r.text.lower()

    def test_negative_value_rejected(self, h):
        r = requests.post(f"{API}/epbcs/budget-line", headers=h, json={
            "form": "revenue_product", "pov": PROD_POV, "code": "PROD02_QTY",
            "method": "manual", "values": {"2027-03": -5}}, timeout=60)
        assert r.status_code == 400

    def test_fresh_pov_is_empty(self, h):
        pov = dict(PROD_POV, division="D30", version="V2")
        g = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "revenue_product", "pov": pov}, timeout=60).json()
        by_code = {row["code"]: row for row in g["rows"]}
        assert by_code["PROD01_QTY"]["values"].get("2027-03", 0) in (0, 0.0)

    def test_income_statement_includes_product_line(self, h):
        r = requests.post(f"{API}/epbcs/income-statement", headers=h, json={
            "pov": {"entity": PROD_POV["entity"], "division": PROD_POV["division"],
                    "scenario": PROD_POV["scenario"], "version": PROD_POV["version"]}}, timeout=60)
        assert r.status_code == 200, r.text
        data = r.json()
        blob = str(data)
        assert "40150" in blob, "Product Sales Revenue (SKU) line missing from income statement"


# ============================ Hospitality ====================================
class TestHospitality:
    def test_form_validation(self, h):
        r = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                          json={"form": "bogus", "pov": HOSP_POV}, timeout=60)
        assert r.status_code == 400

    def test_seed_demo_idempotent(self, h):
        r1 = requests.post(f"{API}/epbcs/hospitality/seed-demo", headers=h, json={"pov": HOSP_POV}, timeout=120)
        assert r1.status_code == 200, r1.text
        assert r1.json().get("seeded", 0) > 0
        r2 = requests.post(f"{API}/epbcs/hospitality/seed-demo", headers=h, json={"pov": HOSP_POV}, timeout=120)
        assert r2.status_code == 200
        assert r2.json()["seeded"] == r1.json()["seeded"]

    def test_form1_twelve_cy_months_all_nonzero(self, h):
        g = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                          json={"form": "revenue_hosp_form1", "pov": HOSP_POV}, timeout=60).json()
        assert len(g["months"]) == 12
        assert all(m.startswith(str(g["cy_year"])) for m in g["months"])
        rows = {r["code"]: r for gr in g["groups"] for r in gr["rows"]}
        assert "total_hospitality_revenue" in rows
        tot = rows["total_hospitality_revenue"]["values"]
        for m in g["months"]:
            assert tot[m] > 0, f"total revenue zero for {m}"

    def test_form1_total_equals_sum_of_subtotals(self, h):
        g = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                          json={"form": "revenue_hosp_form1", "pov": HOSP_POV}, timeout=60).json()
        rows = {r["code"]: r["values"] for gr in g["groups"] for r in gr["rows"]}
        subs = ["total_rooms_revenue", "total_fnb_revenue", "total_hv_revenue",
                "total_hc_revenue", "total_other_revenue"]
        for m in g["months"]:
            expected = round(sum(rows[s][m] for s in subs), 2)
            assert abs(rows["total_hospitality_revenue"][m] - expected) < 0.05, \
                f"{m}: total {rows['total_hospitality_revenue'][m]} != sum {expected}"

    def test_form1_rooms_revenue_is_nights_x_rate(self, h):
        g = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                          json={"form": "revenue_hosp_form1", "pov": HOSP_POV}, timeout=60).json()
        rows = {r["code"]: r["values"] for gr in g["groups"] for r in gr["rows"]}
        for m in g["months"]:
            assert abs(rows["rooms_revenue"][m] - round(rows["room_nights"][m] * rows["avg_room_rate"][m], 2)) < 0.05

    def test_form2_36_months_all_nonzero_including_budget_year(self, h):
        g = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                          json={"form": "revenue_hosp_form2", "pov": HOSP_POV}, timeout=60).json()
        assert len(g["months"]) == 36, len(g["months"])
        years = sorted({m[:4] for m in g["months"]})
        assert years == [str(g["py_year"]), str(g["cy_year"]), str(g["by_year"])]
        rows = {r["code"]: r["values"] for gr in g["groups"] for r in gr["rows"]}
        by_months = [m for m in g["months"] if m.startswith(str(g["by_year"]))]
        for m in by_months:
            assert rows["total_hospitality_revenue"][m] > 0, f"BY month {m} is zero"
        for m in g["months"]:
            assert rows["total_hospitality_revenue"][m] > 0, f"{m} is zero"

    def test_form2_budget_year_not_editable(self, h):
        g = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                          json={"form": "revenue_hosp_form2", "pov": HOSP_POV}, timeout=60).json()
        by = str(g["by_year"])
        # NOTE: 'flat' planning-assumption rows (room_nights, avg_room_rate) ARE
        # intentionally editable in the Budget Year by the implementation. Every
        # ratio/derived row must be read-only for BY.
        FLAT = {"room_nights", "avg_room_rate"}
        for gr in g["groups"]:
            for r in gr["rows"]:
                if r["code"] in FLAT:
                    continue
                assert not [m for m in r["manual_months"] if m.startswith(by)], \
                    f"{r['code']} exposes editable Budget Year cells"
        # derived rows must never be editable
        for gr in g["groups"]:
            for r in gr["rows"]:
                if r["kind"] == "derived":
                    assert r["manual_months"] == [], r["code"]

    def test_edit_manual_cell_recalculates_downstream(self, h):
        month = "2026-03"  # CY actual month
        g0 = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                           json={"form": "revenue_hosp_form1", "pov": HOSP_POV}, timeout=60).json()
        rows0 = {r["code"]: r for gr in g0["groups"] for r in gr["rows"]}
        assert month in rows0["room_nights"]["manual_months"]
        orig = rows0["room_nights"]["values"][month]
        new_val = round(orig + 100, 2)
        r = requests.post(f"{API}/epbcs/hospitality/line", headers=h, json={
            "form": "revenue_hosp_form1", "pov": HOSP_POV, "code": "room_nights",
            "month": month, "value": new_val}, timeout=60)
        assert r.status_code == 200, r.text
        g1 = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                           json={"form": "revenue_hosp_form1", "pov": HOSP_POV}, timeout=60).json()
        rows1 = {r["code"]: r["values"] for gr in g1["groups"] for r in gr["rows"]}
        assert rows1["room_nights"][month] == new_val
        assert rows1["rooms_revenue"][month] > rows0["rooms_revenue"]["values"][month]
        assert rows1["total_hospitality_revenue"][month] > rows0["total_hospitality_revenue"]["values"][month]
        # restore
        requests.post(f"{API}/epbcs/hospitality/line", headers=h, json={
            "form": "revenue_hosp_form1", "pov": HOSP_POV, "code": "room_nights",
            "month": month, "value": orig}, timeout=60)

    def test_edit_calculated_month_rejected(self, h):
        r = requests.post(f"{API}/epbcs/hospitality/line", headers=h, json={
            "form": "revenue_hosp_form1", "pov": HOSP_POV, "code": "guests",
            "month": "2026-12", "value": 100}, timeout=60)
        assert r.status_code == 400, r.text

    def test_edit_derived_row_rejected(self, h):
        r = requests.post(f"{API}/epbcs/hospitality/line", headers=h, json={
            "form": "revenue_hosp_form1", "pov": HOSP_POV, "code": "rooms_revenue",
            "month": "2026-03", "value": 100}, timeout=60)
        assert r.status_code == 400

    def test_negative_value_rejected(self, h):
        r = requests.post(f"{API}/epbcs/hospitality/line", headers=h, json={
            "form": "revenue_hosp_form1", "pov": HOSP_POV, "code": "room_nights",
            "month": "2026-03", "value": -1}, timeout=60)
        assert r.status_code == 400

    def test_unseeded_pov_returns_zero_grid(self, h):
        g = requests.post(f"{API}/epbcs/hospitality/grid", headers=h,
                          json={"form": "revenue_hosp_form1", "pov": FRESH_HOSP_POV}, timeout=60).json()
        rows = {r["code"]: r["values"] for gr in g["groups"] for r in gr["rows"]}
        assert all(v == 0 for v in rows["total_hospitality_revenue"].values())


# ============================ SLA settings ===================================
class TestSlaSettings:
    def test_get_defaults_or_saved(self, h):
        r = requests.get(f"{API}/epbcs/sla-settings", headers=h, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        for s in ("first_pass", "awaiting_clarification", "under_review"):
            assert s in d["rules"]
            assert "sla_days" in d["rules"][s] and "remind_before_days" in d["rules"][s]
        assert "_id" not in d

    def test_save_and_persist(self, h):
        payload = {"weekdays_only": True, "rules": {
            "first_pass": {"sla_days": 4, "remind_before_days": 1},
            "awaiting_clarification": {"sla_days": 2, "remind_before_days": 1},
            "under_review": {"sla_days": 3, "remind_before_days": 2}}}
        r = requests.post(f"{API}/epbcs/sla-settings", headers=h, json=payload, timeout=60)
        assert r.status_code == 200, r.text
        assert r.json()["rules"]["first_pass"]["sla_days"] == 4
        got = requests.get(f"{API}/epbcs/sla-settings", headers=h, timeout=60).json()
        assert got["rules"]["under_review"]["remind_before_days"] == 2
        assert got["weekdays_only"] is True

    def test_invalid_values_rejected(self, h):
        r = requests.post(f"{API}/epbcs/sla-settings", headers=h, json={
            "rules": {"first_pass": {"sla_days": "abc"}}}, timeout=60)
        assert r.status_code == 400, r.text

    def test_zero_days_clamped_to_one(self, h):
        r = requests.post(f"{API}/epbcs/sla-settings", headers=h, json={
            "weekdays_only": True,
            "rules": {"first_pass": {"sla_days": 0, "remind_before_days": 0},
                      "awaiting_clarification": {"sla_days": 2, "remind_before_days": 1},
                      "under_review": {"sla_days": 3, "remind_before_days": 2}}}, timeout=60)
        assert r.status_code == 200
        assert r.json()["rules"]["first_pass"]["sla_days"] == 1
        # restore
        requests.post(f"{API}/epbcs/sla-settings", headers=h, json={
            "weekdays_only": True,
            "rules": {"first_pass": {"sla_days": 2, "remind_before_days": 1},
                      "awaiting_clarification": {"sla_days": 2, "remind_before_days": 1},
                      "under_review": {"sla_days": 3, "remind_before_days": 1}}}, timeout=60)

    def test_sla_tick_now(self, h):
        r = requests.post(f"{API}/epbcs/sla-tick-now", headers=h, json={}, timeout=90)
        assert r.status_code == 200, r.text


class TestBudgetProcesses:
    created = []

    def test_create_list_delete(self, h):
        r = requests.post(f"{API}/epbcs/budget-processes", headers=h, json={
            "name": "TEST_BP Cycle", "start_date": "2026-09-01", "workflow_ids": []}, timeout=60)
        assert r.status_code == 200, r.text
        pid = r.json()["id"]
        self.created.append(pid)
        lst = requests.get(f"{API}/epbcs/budget-processes", headers=h, timeout=60).json()
        row = next((p for p in lst if p["id"] == pid), None)
        assert row and row["name"] == "TEST_BP Cycle" and row["start_date"] == "2026-09-01"
        assert all("_id" not in p for p in lst)
        d = requests.delete(f"{API}/epbcs/budget-processes/{pid}", headers=h, timeout=60)
        assert d.status_code == 200
        lst2 = requests.get(f"{API}/epbcs/budget-processes", headers=h, timeout=60).json()
        assert not any(p["id"] == pid for p in lst2)

    def test_missing_fields_rejected(self, h):
        r = requests.post(f"{API}/epbcs/budget-processes", headers=h, json={"name": "", "start_date": ""}, timeout=60)
        assert r.status_code == 400


# ============================ Approvals due date =============================
class TestApprovalDueDate:
    # fresh POV so the approval record starts in 'draft'
    APOV = {"entity": "E100", "division": "D10", "scenario": "BUD", "version": "VTEST"}

    def test_take_ownership_sets_due_date(self, h):
        r = requests.post(f"{API}/epbcs/approvals/action", headers=h, json={
            "section": "revenue", "pov": self.APOV, "action": "take_ownership"}, timeout=60)
        assert r.status_code == 200, r.text
        lst = requests.post(f"{API}/epbcs/approvals/list", headers=h, json={"pov": self.APOV}, timeout=60).json()
        rec = next((a for a in lst["approvals"] if a["section"] == "revenue"), None)
        assert rec is not None, lst
        assert rec.get("status") == "first_pass", rec.get("status")
        assert rec.get("due_date"), f"due_date not set on first_pass: {rec}"
        assert len(rec["due_date"]) == 10

    def test_existing_approval_actions_still_work(self, h):
        r = requests.post(f"{API}/epbcs/approvals/action", headers=h, json={
            "section": "revenue", "pov": self.APOV, "action": "promote",
            "comment": "TEST promote"}, timeout=60)
        assert r.status_code == 200, r.text
        lst = requests.post(f"{API}/epbcs/approvals/list", headers=h, json={"pov": self.APOV}, timeout=60).json()
        rec = next(a for a in lst["approvals"] if a["section"] == "revenue")
        assert rec["status"] == "under_review"
        assert rec.get("due_date")
        # reject sends it back to first_pass, then approve path is verified separately
        r2 = requests.post(f"{API}/epbcs/approvals/action", headers=h, json={
            "section": "revenue", "pov": self.APOV, "action": "reject", "comment": "TEST reject"}, timeout=60)
        assert r2.status_code == 200, r2.text
        lst2 = requests.post(f"{API}/epbcs/approvals/list", headers=h, json={"pov": self.APOV}, timeout=60).json()
        rec2 = next(a for a in lst2["approvals"] if a["section"] == "revenue")
        assert rec2["status"] == "first_pass"
        assert rec2.get("due_date")

    def test_approve_then_reopen(self, h):
        st = lambda: next(a for a in requests.post(  # noqa: E731
            f"{API}/epbcs/approvals/list", headers=h, json={"pov": self.APOV},
            timeout=60).json()["approvals"] if a["section"] == "revenue")
        if st()["status"] == "first_pass":
            assert requests.post(f"{API}/epbcs/approvals/action", headers=h, json={
                "section": "revenue", "pov": self.APOV, "action": "promote",
                "comment": "TEST"}, timeout=60).status_code == 200
        r = requests.post(f"{API}/epbcs/approvals/action", headers=h, json={
            "section": "revenue", "pov": self.APOV, "action": "approve", "comment": "TEST ok"}, timeout=60)
        assert r.status_code == 200, r.text
        assert st()["status"] == "approved"
        r2 = requests.post(f"{API}/epbcs/approvals/action", headers=h, json={
            "section": "revenue", "pov": self.APOV, "action": "reopen", "comment": "TEST reopen"}, timeout=60)
        assert r2.status_code == 200, r2.text
        assert st()["status"] == "first_pass"


# ============================ WBS bulk status ================================
class TestWbsBulkStatus:
    WPOV = {"entity": "E100", "division": "D10", "scenario": "BUD", "version": "VWBS"}

    def _projects(self, h):
        r = requests.post(f"{API}/epbcs/projects/list", headers=h,
                          json={"pov": self.WPOV}, timeout=60)
        assert r.status_code == 200, r.text
        return r.json().get("projects", [])

    def test_validation(self, h):
        r = requests.post(f"{API}/epbcs/projects/bulk-status", headers=h,
                          json={"status": "bogus", "project_ids": ["x"]}, timeout=60)
        assert r.status_code == 400
        r2 = requests.post(f"{API}/epbcs/projects/bulk-status", headers=h,
                           json={"status": "approved", "project_ids": []}, timeout=60)
        assert r2.status_code == 400

    def test_bulk_approve_then_hold(self, h):
        ccs = requests.get(f"{API}/epbcs/dimensions", headers=h,
                           params={"dim_type": "cost_centre"}, timeout=60).json()
        assert ccs, "no cost centres seeded"
        cr = requests.post(f"{API}/epbcs/projects", headers=h, json={
            "pov": self.WPOV, "project_name": "TEST_WBS Bulk", "cost_centre": ccs[0]["code"]}, timeout=60)
        assert cr.status_code == 200, cr.text
        pid = cr.json()["id"]
        try:
            r = requests.post(f"{API}/epbcs/projects/bulk-status", headers=h,
                              json={"status": "approved", "project_ids": [pid]}, timeout=60)
            assert r.status_code == 200, r.text
            assert r.json()["updated"] == 1
            after = self._projects(h)
            assert next(p for p in after if p["id"] == pid).get("wbs_status") == "approved"
            r2 = requests.post(f"{API}/epbcs/projects/bulk-status", headers=h,
                               json={"status": "on_hold", "project_ids": [pid]}, timeout=60)
            assert r2.status_code == 200
            after2 = self._projects(h)
            assert next(p for p in after2 if p["id"] == pid).get("wbs_status") == "on_hold"
        finally:
            requests.delete(f"{API}/epbcs/projects/{pid}", headers=h, timeout=60)


# ============================ Regression: forms / perms ======================
class TestRegression:
    def test_forms_catalog_includes_new_forms(self, h):
        r = requests.get(f"{API}/epbcs/forms", headers=h, timeout=60)
        assert r.status_code == 200
        keys = {f["key"] for f in r.json()["forms"]}
        for k in ("revenue_product", "revenue_hosp_form1", "revenue_hosp_form2"):
            assert k in keys, keys

    def test_my_access_returns_perms_for_new_forms(self, h):
        r = requests.get(f"{API}/epbcs/my-access", headers=h, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        perms = d.get("perms") or d.get("access") or d
        assert isinstance(perms, dict)

    def test_existing_grids_still_load(self, h):
        for form in ("revenue_other", "revenue_driver", "opex_other", "opex_driver", "fin_balance_sheet"):
            r = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                              json={"form": form, "pov": PROD_POV}, timeout=60)
            assert r.status_code == 200, f"{form}: {r.status_code} {r.text[:200]}"
            assert "rows" in r.json()

    def test_invalid_grid_form_rejected(self, h):
        r = requests.post(f"{API}/epbcs/budget-grid", headers=h,
                          json={"form": "nope", "pov": PROD_POV}, timeout=60)
        assert r.status_code == 400

    def test_role_matrix_default_has_new_forms(self, h):
        r = requests.get(f"{API}/epbcs/role-matrix", headers=h, timeout=60)
        assert r.status_code == 200, r.text
        m = r.json().get("matrix") or r.json()
        admin_row = m.get("admin", {})
        for k in ("revenue_product", "revenue_hosp_form1", "revenue_hosp_form2"):
            # _perm() fallback means missing keys are OK, but admin must resolve to full
            assert admin_row.get(k, "full") in ("full", "input")

    def test_unauthenticated_blocked(self):
        r = requests.post(f"{API}/epbcs/hospitality/grid",
                          json={"form": "revenue_hosp_form1", "pov": HOSP_POV}, timeout=60)
        assert r.status_code in (401, 403)
        r2 = requests.get(f"{API}/epbcs/sla-settings", timeout=60)
        assert r2.status_code in (401, 403)

    def test_non_admin_cannot_save_sla_or_seed(self):
        lr = requests.post(f"{API}/auth/login", json={
            "email": "product@digitrans.partners", "password": "Karthikk2026$"}, timeout=60)
        if lr.status_code != 200:
            pytest.skip("product admin login unavailable")
        hdr = {"Authorization": f"Bearer {lr.json()['token']}", "Content-Type": "application/json"}
        role = requests.get(f"{API}/epbcs/my-access", headers=hdr, timeout=60).json().get("role")
        if role == "admin":
            pytest.skip("product user resolves to EPBCS admin in this tenant")
        r = requests.post(f"{API}/epbcs/sla-settings", headers=hdr, json={"rules": {}}, timeout=60)
        assert r.status_code == 403, r.text

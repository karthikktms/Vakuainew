"""EPBCS Phase 3 backend tests — CapEx & Depreciation (WBS, Planning, Assets, Valid Combos, Review)."""
import os
import pytest
import requests

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
API = f"{BASE_URL}/api"

PRODUCT_EMAIL = "product@digitrans.partners"
PRODUCT_PASS = "Karthikk2026$"

POV = {"entity": "E100", "division": "D30", "scenario": "BUD", "version": "V1"}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": PRODUCT_EMAIL, "password": PRODUCT_PASS})
    assert r.status_code == 200, f"login: {r.status_code} {r.text}"
    tok = r.json()["token"]
    hdr = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    # Confirm settings on expected window
    requests.post(f"{API}/epbcs/settings", headers=hdr, json={
        "current_year": "FY26", "budget_year": "FY27",
        "budget_start": "2027-01", "budget_end": "2028-12",
        "actuals_through": "2026-07", "base_currency": "USD"})
    requests.post(f"{API}/epbcs/seed-demo", headers=hdr)
    return hdr


@pytest.fixture(scope="module")
def created_ids():
    """Track ids created during tests so we can clean up at the end."""
    ids = {"projects": [], "assets": [], "combos": []}
    yield ids


@pytest.fixture(scope="module", autouse=True)
def _cleanup(h, created_ids):
    yield
    # tear down anything we created (do NOT touch pre-existing seed rows)
    for pid in created_ids["projects"]:
        requests.delete(f"{API}/epbcs/projects/{pid}", headers=h)
    for aid in created_ids["assets"]:
        requests.delete(f"{API}/epbcs/assets/{aid}", headers=h)
    for cc, cat in created_ids["combos"]:
        requests.post(f"{API}/epbcs/valid-combos", headers=h,
                      json={"cost_centre": cc, "asset_category": cat, "valid": False})


# ---------- WBS projects & tasks -------------------------------------------------
def test_project_auto_code_and_list(h, created_ids):
    r = requests.post(f"{API}/epbcs/projects", headers=h, json={
        "pov": POV, "project_name": "TEST_Proj_A", "cost_centre": "CC200"})
    assert r.status_code == 200, r.text
    p = r.json()
    created_ids["projects"].append(p["id"])
    assert p["project_code"].startswith("CC200_27_"), p["project_code"]
    seq = int(p["project_code"].split("_")[-1])
    assert seq >= 2  # seed already used _001

    # second project → sequence increments
    r2 = requests.post(f"{API}/epbcs/projects", headers=h, json={
        "pov": POV, "project_name": "TEST_Proj_B", "cost_centre": "CC200"})
    p2 = r2.json()
    created_ids["projects"].append(p2["id"])
    seq2 = int(p2["project_code"].split("_")[-1])
    assert seq2 == seq + 1

    # list contains both
    lst = requests.post(f"{API}/epbcs/projects/list", headers=h, json={"pov": POV})
    assert lst.status_code == 200
    codes = {x["project_code"] for x in lst.json()["projects"]}
    assert p["project_code"] in codes and p2["project_code"] in codes


def test_task_even_spread_and_useful_life(h, created_ids):
    proj = requests.post(f"{API}/epbcs/projects", headers=h, json={
        "pov": POV, "project_name": "TEST_Proj_Task", "cost_centre": "CC200"}).json()
    created_ids["projects"].append(proj["id"])
    pid = proj["id"]

    body = {"task_name": "TEST_Task1", "asset_category": "IT-HW",
            "start_date": "2027-03-01", "end_date": "2027-08-31",
            "total_budget": 60000, "spread_method": "even", "currency": "USD"}
    t = requests.post(f"{API}/epbcs/projects/{pid}/tasks", headers=h, json=body)
    assert t.status_code == 200, t.text
    task = t.json()
    assert task["task_no"] == 1
    assert task["useful_life_months"] == 36
    alloc = task["allocations"]
    # Even spread across 6 months = 10000 each, all within window
    assert len(alloc) == 6
    assert all(m.startswith("2027-") for m in alloc)
    assert alloc["2027-03"] == 10000.0
    assert round(sum(alloc.values()), 2) == 60000.0

    # Second task → auto increments
    t2 = requests.post(f"{API}/epbcs/projects/{pid}/tasks", headers=h, json={
        **body, "task_name": "TEST_Task2"})
    assert t2.json()["task_no"] == 2

    # Delete task 1
    d = requests.delete(f"{API}/epbcs/projects/{pid}/tasks/1", headers=h)
    assert d.status_code == 200
    # Verify persist: only task 2 remains
    lst = requests.post(f"{API}/epbcs/projects/list", headers=h, json={"pov": POV}).json()
    found = next(p for p in lst["projects"] if p["id"] == pid)
    task_nos = [t["task_no"] for t in found["tasks"]]
    assert task_nos == [2]


def test_task_manual_spread(h, created_ids):
    proj = requests.post(f"{API}/epbcs/projects", headers=h, json={
        "pov": POV, "project_name": "TEST_Proj_Man", "cost_centre": "CC200"}).json()
    created_ids["projects"].append(proj["id"])
    body = {"task_name": "T_manual", "asset_category": "IT-HW",
            "start_date": "2027-01-01", "end_date": "2027-03-31",
            "total_budget": 50000, "spread_method": "manual",
            "allocations": {"2027-01": 10000, "2027-02": 15000, "2027-03": 25000,
                            "2025-12": 999}}  # outside window - drop
    t = requests.post(f"{API}/epbcs/projects/{proj['id']}/tasks", headers=h, json=body).json()
    assert t["allocations"] == {"2027-01": 10000.0, "2027-02": 15000.0, "2027-03": 25000.0}


# ---------- Capital Planning ------------------------------------------------
def test_capital_planning_seed_data(h):
    r = requests.post(f"{API}/epbcs/capital-planning", headers=h, json={"pov": POV})
    assert r.status_code == 200, r.text
    d = r.json()
    # find row for pre-existing CC200_27_001
    target = [x for x in d["rows"] if x["project_code"] == "CC200_27_001"]
    assert target, f"Missing seed project row. rows={[r['project_code'] for r in d['rows']]}"
    row = target[0]
    assert row["asset_category"] == "IT-HW"
    assert row["capitalisation_date"] == "2027-09-30"
    assert row["asset_cost"] == 432000
    assert row["useful_life_months"] == 36
    dep = row["depreciation"]
    # 432000 / 36 = 12000/month starting Sep-27
    assert dep.get("2027-09") == 12000.0
    assert dep.get("2027-10") == 12000.0
    # Before cap month → 0 or not present
    assert dep.get("2027-08", 0) == 0


# ---------- Non-project assets ----------------------------------------------
def test_asset_auto_code_and_derived(h, created_ids):
    r = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "pov": POV, "cost_centre": "CC100", "asset_category": "IT-HW",
        "description": "TEST_Asset", "units": 20, "rate": 1800,
        "salvage_value": 0, "capitalization_start": "2027-01-01",
        "purchase_date": "2027-01-15", "currency": "USD"})
    assert r.status_code == 200, r.text
    a = r.json()
    created_ids["assets"].append(a["id"])
    assert a["asset_code"].startswith("CC100_"), a["asset_code"]
    assert a["asset_cost"] == 36000
    assert a["useful_life_months"] == 36
    dep = a["depreciation"]
    assert dep.get("2027-01") == 1000.0
    assert dep.get("2027-02") == 1000.0

    # Delete round-trip
    d = requests.delete(f"{API}/epbcs/assets/{a['id']}", headers=h)
    assert d.status_code == 200
    created_ids["assets"].remove(a["id"])
    lst = requests.post(f"{API}/epbcs/assets/list", headers=h, json={"pov": POV}).json()
    assert not any(x["id"] == a["id"] for x in lst["assets"])


def test_asset_useful_life_override(h, created_ids):
    r = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "pov": POV, "cost_centre": "CC100", "asset_category": "IT-HW",
        "units": 10, "rate": 1000, "useful_life_months": 60,
        "capitalization_start": "2027-01-01", "currency": "USD"}).json()
    created_ids["assets"].append(r["id"])
    assert r["useful_life_months"] == 60
    # 10000 / 60 = 166.67
    assert r["depreciation"]["2027-01"] == 166.67


# ---------- Valid combinations ----------------------------------------------
def test_valid_combo_restriction(h, created_ids):
    # Restrict CC300 to only OFFICE-EQ (no seed combos on CC300 initially)
    r = requests.post(f"{API}/epbcs/valid-combos", headers=h, json={
        "cost_centre": "CC300", "asset_category": "OFFICE-EQ", "valid": True})
    assert r.status_code == 200
    created_ids["combos"].append(("CC300", "OFFICE-EQ"))

    # asset with different cat → 400
    bad = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "pov": POV, "cost_centre": "CC300", "asset_category": "IT-HW",
        "units": 1, "rate": 100, "capitalization_start": "2027-01-01"})
    assert bad.status_code == 400

    # asset with allowed cat → 200
    ok = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "pov": POV, "cost_centre": "CC300", "asset_category": "OFFICE-EQ",
        "units": 1, "rate": 100, "capitalization_start": "2027-01-01"})
    assert ok.status_code == 200
    created_ids["assets"].append(ok.json()["id"])

    # Remove restriction (valid:false)
    r2 = requests.post(f"{API}/epbcs/valid-combos", headers=h, json={
        "cost_centre": "CC300", "asset_category": "OFFICE-EQ", "valid": False})
    assert r2.status_code == 200
    created_ids["combos"].remove(("CC300", "OFFICE-EQ"))

    # Now IT-HW should work (no combos on CC300 → allow all)
    ok2 = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "pov": POV, "cost_centre": "CC300", "asset_category": "IT-HW",
        "units": 1, "rate": 100, "capitalization_start": "2027-01-01"})
    assert ok2.status_code == 200
    created_ids["assets"].append(ok2.json()["id"])


def test_valid_combos_list(h):
    r = requests.get(f"{API}/epbcs/valid-combos", headers=h)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# ---------- CapEx Review ----------------------------------------------------
def test_capex_review_aggregation(h):
    r = requests.post(f"{API}/epbcs/capex-review", headers=h, json={"pov": POV})
    assert r.status_code == 200, r.text
    d = r.json()
    assert "rows" in d
    # Seed data check: CC200 × IT-HW row must exist with 12000 depreciation Sep-27
    cc200_ithw = [x for x in d["rows"]
                  if x["cost_centre"] == "CC200" and x["asset_category"] == "IT-HW"]
    assert cc200_ithw, f"missing CC200/IT-HW aggregate row"
    row = cc200_ithw[0]
    # NOTE: value >= 12000 because other test projects on CC200/IT-HW created in
    # earlier tests are still present until module cleanup runs.
    assert row["depreciation"].get("2027-09", 0) >= 12000.0
    assert sum(row["capex"].values()) >= 432000

    # CC100 × IT-HW should include seed asset 36000 capex at 2027-01 (purchase month)
    cc100 = [x for x in d["rows"]
             if x["cost_centre"] == "CC100" and x["asset_category"] == "IT-HW"]
    assert cc100
    # Seed asset depreciation shows up somewhere in the window (>=1000 in any month)
    max_dep = max(cc100[0]["depreciation"].values()) if cc100[0]["depreciation"] else 0
    assert max_dep >= 1000.0


# ---------- Missing project on task upsert ----------------------------------
def test_task_on_missing_project_404(h):
    r = requests.post(f"{API}/epbcs/projects/bogus_id/tasks", headers=h, json={
        "task_name": "x", "start_date": "2027-01-01", "end_date": "2027-01-31",
        "total_budget": 100, "spread_method": "even"})
    assert r.status_code == 404


# ---------- Invalid project payload ----------------------------------------
def test_project_missing_required(h):
    r = requests.post(f"{API}/epbcs/projects", headers=h, json={"pov": POV})
    assert r.status_code == 400

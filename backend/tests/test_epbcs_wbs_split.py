"""EPBCS CapEx WBS new/existing split — verifies `is_existing` computation on
POST /api/epbcs/projects/list plus regression on project/task CRUD & bulk status."""
import os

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

POV_EXISTING = {"entity": "E100", "division": "D10", "scenario": "ACT", "version": "V1"}
POV_NEW = {"entity": "E100", "division": "D30", "scenario": "BUD", "version": "V1"}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text[:300]}"
    tok = r.json().get("token")
    assert tok
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def created(h):
    ids = []
    yield ids
    for pid in ids:
        requests.delete(f"{API}/epbcs/projects/{pid}", headers=h)


def _list(h, pov):
    r = requests.post(f"{API}/epbcs/projects/list", headers=h, json={"pov": pov})
    assert r.status_code == 200, r.text
    return r.json()


def _by_code(data, code):
    return next((p for p in data["projects"] if p.get("project_code") == code), None)


# ---------- settings / cycle ------------------------------------------------
def test_actuals_through_setting(h):
    r = requests.get(f"{API}/epbcs/settings", headers=h)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s.get("actuals_through"), s
    print("actuals_through =", s["actuals_through"])


# ---------- is_existing flag ------------------------------------------------
def test_list_returns_is_existing_for_all(h):
    for pov in (POV_EXISTING, POV_NEW):
        data = _list(h, pov)
        assert isinstance(data.get("projects"), list)
        assert isinstance(data.get("months"), list) and data["months"]
        assert data.get("perm") in ("read", "input", "full")
        for p in data["projects"]:
            assert "is_existing" in p, f"missing is_existing on {p.get('project_code')}"
            assert isinstance(p["is_existing"], bool)
            assert "_id" not in p


def test_seed_hq_fitout_is_existing(h):
    data = _list(h, POV_EXISTING)
    p = _by_code(data, "CC100_27_001")
    assert p is not None, [x.get("project_code") for x in data["projects"]]
    assert p["project_name"] == "HQ Fitout Phase 1"
    assert p["is_existing"] is True, p["tasks"]
    assert any((t.get("start_date") or "").startswith("2026-03") for t in p["tasks"])


def test_seed_data_centre_refresh_is_new(h):
    data = _list(h, POV_NEW)
    p = _by_code(data, "CC200_27_001")
    assert p is not None, [x.get("project_code") for x in data["projects"]]
    assert p["project_name"] == "Data Centre Refresh"
    assert p["is_existing"] is False
    assert len(p["tasks"]) >= 2
    assert all((t.get("start_date") or "")[:4] == "2027" for t in p["tasks"])


def test_new_project_reclassifies_after_past_task(h, created):
    # CREATE — no tasks => new
    r = requests.post(f"{API}/epbcs/projects", headers=h, json={
        "pov": POV_EXISTING, "project_name": "TEST_Split_Proj", "cost_centre": "CC100"})
    assert r.status_code == 200, r.text
    proj = r.json()
    pid, code = proj["id"], proj["project_code"]
    created.append(pid)

    data = _list(h, POV_EXISTING)
    p = _by_code(data, code)
    assert p is not None and p["is_existing"] is False

    # ADD a task with a PAST start date => becomes existing
    cyc_at = requests.get(f"{API}/epbcs/settings", headers=h).json()["actuals_through"]
    combos = requests.get(f"{API}/epbcs/valid-combos", headers=h).json()
    cat = next((c["asset_category"] for c in combos if c["cost_centre"] == "CC100"), None)
    assert cat, combos
    rt = requests.post(f"{API}/epbcs/projects/{pid}/tasks", headers=h, json={
        "pov": POV_EXISTING, "task_name": "TEST_PastTask", "supplier": "TEST_Supp",
        "start_date": "2026-01-01", "end_date": "2027-06-30", "asset_category": cat,
        "currency": "USD", "spread_method": "even", "total_budget": 12000})
    assert rt.status_code == 200, rt.text

    data = _list(h, POV_EXISTING)
    p = _by_code(data, code)
    assert p["is_existing"] is True, f"actuals_through={cyc_at} tasks={p['tasks']}"

    # EDIT the task to a FUTURE start date => back to new
    task_no = p["tasks"][0]["task_no"]
    rt2 = requests.post(f"{API}/epbcs/projects/{pid}/tasks", headers=h, json={
        "pov": POV_EXISTING, "task_no": task_no, "task_name": "TEST_PastTask",
        "supplier": "TEST_Supp", "start_date": "2027-05-01", "end_date": "2027-12-31",
        "asset_category": cat, "currency": "USD", "spread_method": "even", "total_budget": 12000})
    assert rt2.status_code == 200, rt2.text
    p = _by_code(_list(h, POV_EXISTING), code)
    assert p["is_existing"] is False, p["tasks"]

    # DELETE the task => still new
    rd = requests.delete(f"{API}/epbcs/projects/{pid}/tasks/{task_no}", headers=h)
    assert rd.status_code == 200, rd.text
    p = _by_code(_list(h, POV_EXISTING), code)
    assert p["is_existing"] is False and len(p["tasks"]) == 0


def test_bulk_status_on_existing_project(h):
    """Bulk approve/on-hold must still work on an already-commenced project."""
    data = _list(h, POV_EXISTING)
    p = _by_code(data, "CC100_27_001")
    prev = p.get("wbs_status")
    r = requests.post(f"{API}/epbcs/projects/bulk-status", headers=h,
                      json={"project_ids": [p["id"]], "status": "on_hold"})
    assert r.status_code == 200, r.text
    assert _by_code(_list(h, POV_EXISTING), "CC100_27_001")["wbs_status"] == "on_hold"
    r = requests.post(f"{API}/epbcs/projects/bulk-status", headers=h,
                      json={"project_ids": [p["id"]], "status": "approved"})
    assert r.status_code == 200, r.text
    assert _by_code(_list(h, POV_EXISTING), "CC100_27_001")["wbs_status"] == "approved"
    if prev:
        requests.post(f"{API}/epbcs/projects/bulk-status", headers=h,
                      json={"project_ids": [p["id"]], "status": prev})


def test_project_update_still_allowed_backend(h, created):
    """Locking of existing projects is UI-only; document backend behaviour."""
    r = requests.post(f"{API}/epbcs/projects", headers=h, json={
        "pov": POV_EXISTING, "project_name": "TEST_Rename_Me", "cost_centre": "CC100"})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    created.append(pid)
    ru = requests.post(f"{API}/epbcs/projects", headers=h,
                       json={"id": pid, "project_name": "TEST_Renamed", "description": "d"})
    assert ru.status_code == 200, ru.text
    p = next(x for x in _list(h, POV_EXISTING)["projects"] if x["id"] == pid)
    assert p["project_name"] == "TEST_Renamed"


def test_unauthenticated_list_rejected():
    r = requests.post(f"{API}/epbcs/projects/list", json={"pov": POV_EXISTING})
    assert r.status_code in (401, 403), r.status_code


# ---------- regression: other capex tabs -----------------------------------
def test_capex_planning_covers_all_projects(h):
    r = requests.post(f"{API}/epbcs/capital-planning", headers=h, json={"pov": POV_NEW})
    assert r.status_code == 200, r.text
    d = r.json()
    assert "rows" in d or "months" in d, list(d)[:10]


def test_valid_combos_and_assets_and_review(h):
    r = requests.get(f"{API}/epbcs/valid-combos", headers=h)
    assert r.status_code == 200 and isinstance(r.json(), list)
    r = requests.post(f"{API}/epbcs/assets/list", headers=h, json={"pov": POV_NEW})
    assert r.status_code == 200, r.text
    r = requests.post(f"{API}/epbcs/capex-review", headers=h, json={"pov": POV_NEW})
    assert r.status_code == 200, r.text

"""EPBCS CapEx — (1) Non-project asset new/existing split + lock enforcement,
(2) bulk Excel import of CapEx WBS Projects & Tasks (template + upload)."""
import io
import os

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

POV = {"entity": "E100", "division": "D30", "scenario": "BUD", "version": "V1"}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text[:300]}"
    tok = r.json().get("token")
    assert tok
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def actuals_through(h):
    r = requests.get(f"{API}/epbcs/settings", headers=h)
    assert r.status_code == 200, r.text
    at = r.json().get("actuals_through")
    assert at, r.json()
    return at


@pytest.fixture(scope="module")
def combo(h):
    r = requests.get(f"{API}/epbcs/valid-combos", headers=h)
    assert r.status_code == 200, r.text
    combos = r.json()
    assert combos, "no valid combos configured"
    c = combos[0]
    return c["cost_centre"], c["asset_category"]


@pytest.fixture(scope="module")
def trash():
    assets, projects = [], []
    yield assets, projects
    hdr = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    hh = {"Authorization": f"Bearer {hdr.json()['token']}"}
    from pymongo import MongoClient  # local cleanup of locked assets
    for aid in assets:
        requests.delete(f"{API}/epbcs/assets/{aid}", headers=hh)
    for pid in projects:
        requests.delete(f"{API}/epbcs/projects/{pid}", headers=hh)
    try:
        cli = MongoClient(os.environ.get("MONGO_URL") or dotenv_values("/app/backend/.env")["MONGO_URL"])
        dbn = os.environ.get("DB_NAME") or dotenv_values("/app/backend/.env")["DB_NAME"]
        if assets:
            cli[dbn].epbcs_assets.delete_many({"id": {"$in": assets}})
        if projects:
            cli[dbn].epbcs_projects.delete_many({"id": {"$in": projects}})
    except Exception as e:  # pragma: no cover
        print("cleanup fallback failed:", e)


def _assets(h):
    r = requests.post(f"{API}/epbcs/assets/list", headers=h, json={"pov": POV})
    assert r.status_code == 200, r.text
    return r.json()


def _new_asset(h, cc, cat, cap_start, desc):
    return requests.post(f"{API}/epbcs/assets", headers=h, json={
        "pov": POV, "cost_centre": cc, "asset_category": cat,
        "description": desc, "purchase_date": "2027-01-15", "supplier": "TEST_Supp",
        "capitalization_start": cap_start, "units": 2, "rate": 5000,
        "currency": "USD", "salvage_value": 0})


# ---------------- Assets: is_existing classification ----------------
def test_assets_list_has_is_existing_and_no_objectid(h):
    d = _assets(h)
    assert isinstance(d.get("assets"), list)
    assert d.get("months")
    for a in d["assets"]:
        assert "is_existing" in a and isinstance(a["is_existing"], bool)
        assert "_id" not in a
        assert "depreciation" in a


def test_future_asset_is_new(h, combo, trash):
    cc, cat = combo
    r = _new_asset(h, cc, cat, "2027-06-01", "TEST_FutureAsset")
    assert r.status_code == 200, r.text
    a = r.json()
    trash[0].append(a["id"])
    assert a["asset_cost"] == 10000
    got = next(x for x in _assets(h)["assets"] if x["id"] == a["id"])
    assert got["is_existing"] is False, got
    assert got["description"] == "TEST_FutureAsset"


def test_future_asset_can_be_edited_and_deleted(h, combo, trash):
    cc, cat = combo
    r = _new_asset(h, cc, cat, "2027-08-01", "TEST_EditMe")
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    trash[0].append(aid)
    ru = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "id": aid, "pov": POV, "cost_centre": cc, "asset_category": cat,
        "description": "TEST_Edited", "purchase_date": "2027-01-15",
        "capitalization_start": "2027-09-01", "units": 3, "rate": 1000, "currency": "USD"})
    assert ru.status_code == 200, ru.text
    got = next(x for x in _assets(h)["assets"] if x["id"] == aid)
    assert got["description"] == "TEST_Edited" and got["asset_cost"] == 3000
    rd = requests.delete(f"{API}/epbcs/assets/{aid}", headers=h)
    assert rd.status_code == 200, rd.text
    assert not [x for x in _assets(h)["assets"] if x["id"] == aid]


def test_past_asset_is_existing_and_locked(h, combo, actuals_through, trash):
    cc, cat = combo
    past = "2026-05-01"
    assert past[:7] <= actuals_through, f"actuals_through={actuals_through}"
    r = _new_asset(h, cc, cat, past, "TEST_ExistingAsset")
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    trash[0].append(aid)
    got = next(x for x in _assets(h)["assets"] if x["id"] == aid)
    assert got["is_existing"] is True, got

    # edit blocked
    ru = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "id": aid, "pov": POV, "cost_centre": cc, "asset_category": cat,
        "description": "TEST_ShouldFail", "purchase_date": "2027-01-15",
        "capitalization_start": past, "units": 1, "rate": 1, "currency": "USD"})
    assert ru.status_code == 400, f"{ru.status_code} {ru.text[:300]}"
    assert "locked for editing" in ru.json().get("detail", "")

    # delete blocked
    rd = requests.delete(f"{API}/epbcs/assets/{aid}", headers=h)
    assert rd.status_code == 400, f"{rd.status_code} {rd.text[:300]}"
    assert "cannot be deleted" in rd.json().get("detail", "")

    # still present & unchanged
    got = next(x for x in _assets(h)["assets"] if x["id"] == aid)
    assert got["description"] == "TEST_ExistingAsset"


def test_asset_invalid_combo_rejected(h):
    r = requests.post(f"{API}/epbcs/assets", headers=h, json={
        "pov": POV, "cost_centre": "CC999", "asset_category": "ZZZ",
        "purchase_date": "2027-01-15", "capitalization_start": "2027-06-01",
        "units": 1, "rate": 100, "currency": "USD"})
    assert r.status_code == 400, r.status_code


# ---------------- CapEx WBS bulk import ----------------
def _template(h):
    r = requests.get(f"{API}/epbcs/upload/template?kind=capex_wbs", headers=h)
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    assert "spreadsheet" in r.headers.get("content-type", ""), r.headers
    return r.content


def test_capex_wbs_template_download(h):
    wb = load_workbook(io.BytesIO(_template(h)))
    ws = wb.worksheets[0]
    hdr = [c.value for c in ws[1]]
    for col in ("Entity", "Cost Centre", "Project Name", "Task Name",
                "Spread Method (even/manual)", "Total Budget"):
        assert col in hdr, hdr
    months = [h_ for h_ in hdr if h_ and len(str(h_)) == 7 and str(h_)[4] == "-"]
    assert months, hdr
    print("template months:", months[0], "->", months[-1])


def _fill(tpl_bytes, rows):
    wb = load_workbook(io.BytesIO(tpl_bytes))
    ws = wb.worksheets[0]
    hdr = [str(c.value or "").strip() for c in ws[1]]
    idx = {h_: i + 1 for i, h_ in enumerate(hdr)}
    for c in range(1, ws.max_column + 1):  # clear shipped sample row
        ws.cell(row=2, column=c).value = None
    for r, data in enumerate(rows, 2):
        for k, v in data.items():
            assert k in idx, f"{k} not in template header"
            ws.cell(row=r, column=idx[k], value=v)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _upload(h, content, name="capex.xlsx"):
    return requests.post(f"{API}/epbcs/upload/capex-wbs",
                         headers={"Authorization": h["Authorization"]},
                         files={"file": (name, content,
                                         "application/vnd.openxmlformats-officedocument."
                                         "spreadsheetml.sheet")})


def _find_project(h, name):
    r = requests.post(f"{API}/epbcs/projects/list", headers=h, json={"pov": POV})
    assert r.status_code == 200, r.text
    return next((p for p in r.json()["projects"] if p.get("project_name") == name), None)


def _template_months(tpl_bytes):
    """Month columns come from the tenant's budget window, which can drift — read them."""
    ws = load_workbook(io.BytesIO(tpl_bytes)).worksheets[0]
    hdr = [str(c.value or "").strip() for c in ws[1]]
    return [h_ for h_ in hdr if len(h_) == 7 and h_[4] == "-" and h_[:4].isdigit()]


def test_bulk_import_two_tasks_even_and_manual(h, combo, trash):
    cc, cat = combo
    tpl = _template(h)
    m = _template_months(tpl)
    assert len(m) >= 3, m
    m1, m2, m3 = m[1], m[2], m[3] if len(m) > 3 else m[2]
    base = {"Entity": "E100", "Division": "D30", "Cost Centre": cc,
            "Scenario": "BUD", "Version": "V1", "Project Name": "TEST_QA Bulk Project",
            "Asset Category": cat, "Currency": "USD"}
    row1 = {**base, "Task Name": "TEST_QA Task 1", "Start Date (YYYY-MM-DD)": f"{m1}-01",
            "End Date (YYYY-MM-DD)": f"{m3}-28", "Spread Method (even/manual)": "even",
            "Total Budget": 90000}
    row2 = {**base, "Task Name": "TEST_QA Task 2", "Start Date (YYYY-MM-DD)": f"{m1}-01",
            "End Date (YYYY-MM-DD)": f"{m3}-28", "Spread Method (even/manual)": "manual",
            m1: 1000, m2: 2000}
    r = _upload(h, _fill(tpl, [row1, row2]))
    assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
    res = r.json()
    assert res.get("failed", 0) == 0, res
    assert res.get("created") == 2, res
    assert res.get("projects_created") == 1, res

    p = _find_project(h, "TEST_QA Bulk Project")
    assert p is not None, "imported project not visible on projects/list"
    trash[1].append(p["id"])
    assert p["cost_centre"] == cc
    assert p["is_existing"] is False, p
    assert len(p["tasks"]) == 2, p["tasks"]
    t1 = next(t for t in p["tasks"] if t["task_name"] == "TEST_QA Task 1")
    t2 = next(t for t in p["tasks"] if t["task_name"] == "TEST_QA Task 2")
    assert round(float(t1["total_budget"]), 2) == 90000.0, t1
    assert round(sum(float(v) for v in (t1.get("allocations") or {}).values()), 2) == 90000.0, t1
    per = {m: round(float(v), 2) for m, v in (t1.get("allocations") or {}).items()}
    assert len(per) == 3 and set(per.values()) == {30000.0}, per
    assert round(float(t2["total_budget"]), 2) == 3000.0, t2
    a2 = {mm: round(float(v), 2) for mm, v in (t2.get("allocations") or {}).items()}
    assert a2.get(m1) == 1000.0 and a2.get(m2) == 2000.0, a2


def test_bulk_import_partial_success_bad_cost_centre(h, combo, trash):
    cc, cat = combo
    tpl = _template(h)
    good = {"Entity": "E100", "Division": "D30", "Cost Centre": cc, "Scenario": "BUD",
            "Version": "V1", "Project Name": "TEST_QA Partial Good",
            "Task Name": "TEST_Good Task", "Start Date (YYYY-MM-DD)": "2027-03-01",
            "End Date (YYYY-MM-DD)": "2027-05-31", "Asset Category": cat,
            "Currency": "USD", "Spread Method (even/manual)": "even", "Total Budget": 30000}
    bad = {**good, "Cost Centre": "CCXXX", "Project Name": "TEST_QA Partial Bad",
           "Task Name": "TEST_Bad Task"}
    r = _upload(h, _fill(tpl, [bad, good]))
    assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
    res = r.json()
    assert res.get("failed") == 1, res
    assert res.get("created") == 1, res
    err = res["errors"][0]
    assert "cost centre" in err["error"].lower() and "CCXXX" in err["error"], err
    assert err["row"] == 2, err
    p = _find_project(h, "TEST_QA Partial Good")
    assert p is not None and len(p["tasks"]) == 1
    trash[1].append(p["id"])
    assert _find_project(h, "TEST_QA Partial Bad") is None


def test_bulk_import_empty_file_rejected(h):
    tpl = _template(h)
    r = _upload(h, _fill(tpl, []))
    assert r.status_code == 400, f"{r.status_code} {r.text[:200]}"
    assert "No data rows" in r.json().get("detail", "")


def test_bulk_import_repeat_upload_does_not_duplicate_project(h, combo, trash):
    """Fix verification: re-uploading the same file must reuse the existing project
    (matched on POV + name + cost centre), not create a second one."""
    cc, cat = combo
    tpl = _template(h)
    m = _template_months(tpl)
    row = {"Entity": "E100", "Division": "D30", "Cost Centre": cc, "Scenario": "BUD",
           "Version": "V1", "Project Name": "TEST_QA Dup Project", "Asset Category": cat,
           "Currency": "USD", "Task Name": "TEST_Dup Task",
           "Start Date (YYYY-MM-DD)": f"{m[0]}-01", "End Date (YYYY-MM-DD)": f"{m[1]}-28",
           "Spread Method (even/manual)": "even", "Total Budget": 20000}
    content = _fill(tpl, [row])
    r1 = _upload(h, content)
    assert r1.status_code == 200, r1.text[:300]
    assert r1.json().get("projects_created") == 1, r1.json()
    r2 = _upload(h, content)
    assert r2.status_code == 200, r2.text[:300]
    assert r2.json().get("projects_created") == 0, f"duplicate project created: {r2.json()}"

    lr = requests.post(f"{API}/epbcs/projects/list", headers=h, json={"pov": POV})
    matches = [p for p in lr.json()["projects"] if p.get("project_name") == "TEST_QA Dup Project"]
    for p in matches:
        trash[1].append(p["id"])
    assert len(matches) == 1, f"{len(matches)} projects named TEST_QA Dup Project"


def test_bulk_import_task_failure_creates_no_orphan_project(h, combo, trash):
    """Fix verification: if the only task row for a brand-new project fails validation,
    no empty orphan project should be left behind."""
    cc, cat = combo
    tpl = _template(h)
    m = _template_months(tpl)
    bad = {"Entity": "E100", "Division": "D30", "Cost Centre": cc, "Scenario": "BUD",
           "Version": "V1", "Project Name": "TEST_QA Orphan Check", "Asset Category": "ZZZBAD",
           "Currency": "USD", "Task Name": "TEST_Orphan Task",
           "Start Date (YYYY-MM-DD)": f"{m[0]}-01", "End Date (YYYY-MM-DD)": f"{m[1]}-28",
           "Spread Method (even/manual)": "even", "Total Budget": 5000}
    r = _upload(h, _fill(tpl, [bad]))
    assert r.status_code == 200, r.text[:300]
    res = r.json()
    assert res.get("failed") == 1 and res.get("created") == 0, res
    p = _find_project(h, "TEST_QA Orphan Check")
    if p:
        trash[1].append(p["id"])
    assert p is None, f"orphan project left behind: {p}"


def test_untouched_template_upload_behaviour(h, trash):
    """After the fix, the blank template ships NO parseable sample row (moved to the
    Instructions sheet), so an unmodified upload must be rejected and create no project."""
    r = _upload(h, _template(h))
    assert r.status_code == 400, f"{r.status_code} {r.text[:300]}"
    assert "No data rows" in r.json().get("detail", ""), r.text[:300]
    p = _find_project(h, "New Fibre Rollout")
    if p:
        trash[1].append(p["id"])
    assert p is None, f"orphan project created from untouched template: {p}"


def test_bulk_import_non_xlsx_rejected(h):
    r = _upload(h, b"not-an-excel-file", name="junk.txt")
    assert r.status_code == 400, f"{r.status_code} {r.text[:200]}"


def test_bulk_import_unauthenticated():
    r = requests.post(f"{API}/epbcs/upload/capex-wbs",
                      files={"file": ("x.xlsx", b"abc", "application/octet-stream")})
    assert r.status_code in (401, 403), r.status_code


# ---------------- regression: other templates & tabs ----------------
@pytest.mark.parametrize("kind", ["masters", "budget"])
def test_other_templates_still_download(h, kind):
    r = requests.get(f"{API}/epbcs/upload/template?kind={kind}", headers=h)
    assert r.status_code == 200, f"{kind}: {r.status_code} {r.text[:200]}"
    assert len(r.content) > 1000


def test_capex_other_tabs_regression(h):
    for path, payload in (("/epbcs/capital-planning", {"pov": POV}),
                          ("/epbcs/capex-review", {"pov": POV}),
                          ("/epbcs/projects/list", {"pov": POV})):
        r = requests.post(f"{API}{path}", headers=h, json=payload)
        assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:200]}"
    r = requests.get(f"{API}/epbcs/valid-combos", headers=h)
    assert r.status_code == 200 and isinstance(r.json(), list)

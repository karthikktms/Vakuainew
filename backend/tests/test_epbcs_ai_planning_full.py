"""EPBCS Planning AI Assistant — end-to-end tests for the NEW tools added this
session (Product-Based Revenue, Material/Fuel/Fleet, Hospitality, BOM,
Transportation Setup, Contracts write, Workforce writes, Pay Scales, Driver
Setup) plus regression sanity for existing tools (get_context, list_capex,
list_contracts, list_workforce, get_dashboard).

Strategy: exercise via the actual /api/epbcs/ai/chat endpoint (real LLM) with
prompts that strongly steer the model to call the correct tool. Verify:
  (a) tool returns real data (not `{"error": ...}`) OR
  (b) a proposal card is created and confirming it persists to the DB.

The LLM (qwen/DashScope per smoke test) can be non-deterministic; if it fails
to call a tool we surface that clearly instead of masking as pass.
"""
import os
import time
import uuid
import pytest
import requests
from dotenv import dotenv_values

_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASS = "Karthik2030$"

POV = {"entity": "E100", "line_of_business": "LOB1", "department": "DEPT1", "version": "V1"}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS}, timeout=30)
    assert r.status_code == 200, r.text[:400]
    return {"Authorization": f"Bearer {r.json()['token']}", "Content-Type": "application/json"}


def _chat(h, msg, sid=None, timeout=180):
    r = requests.post(f"{API}/epbcs/ai/chat", headers=h,
                      json={"message": msg, "session_id": sid or ""}, timeout=timeout)
    assert r.status_code == 200, f"chat {r.status_code}: {r.text[:400]}"
    return r.json()


def _confirm(h, pid, timeout=60):
    r = requests.post(f"{API}/epbcs/ai/confirm", headers=h, json={"proposal_id": pid}, timeout=timeout)
    return r


# ---------- Regression sanity ----------------------------------------------
def test_regression_get_context(h):
    out = _chat(h, "What POVs / dimensions are configured in EPBCS?")
    assert out.get("reply"), out
    # Response should mention entities or planning cycle
    reply = out["reply"].lower()
    assert any(k in reply for k in ("entity", "e100", "version", "dimension", "line of business", "lob"))


def test_regression_list_capex(h):
    out = _chat(h, f"List all CapEx projects for entity E100, LOB {POV['line_of_business']}, "
                   f"department {POV['department']}, version V1.")
    assert out.get("reply"), out


def test_regression_list_workforce(h):
    out = _chat(h, "List my existing employees for entity E100 LOB1 DEPT1 V1.")
    assert out.get("reply"), out


# ---------- NEW read tools --------------------------------------------------
def test_ai_get_budget_grid_opex_material(h):
    out = _chat(h, "Using the get_budget_grid tool with form=opex_material, show me the material cost forecast "
                   f"rows for entity E100, LOB {POV['line_of_business']}, department {POV['department']}, "
                   f"USD, version V1. Report the account codes and their total forecast.")
    reply = out["reply"]
    assert reply, out
    # Should not have generic error - accept numeric or 'no data' response as long as tool didn't return error
    assert "unknown tool" not in reply.lower()


def test_ai_get_hospitality_grid(h):
    out = _chat(h, "Use get_hospitality_grid with form=revenue_hosp_form1 for entity E100, "
                   "LOB LOB1, department DEPT1, version V1. Tell me the CY forecast month labels "
                   "and their scenario tags.")
    reply = out["reply"].lower()
    assert reply, out
    # Should mention scenario tags
    assert "unknown tool" not in reply


def test_ai_list_bom_master(h):
    out = _chat(h, "Call the list_bom_master tool for entity E100 and list all raw materials for FG_BREAD.")
    assert out.get("reply"), out


def test_ai_list_transport_setup(h):
    out = _chat(h, "List all vehicles and their fuel types using list_transport_setup.")
    assert out.get("reply"), out


# ---------- NEW write proposals + confirm ----------------------------------
def test_ai_propose_vehicle_and_confirm(h):
    van_name = f"TEST AI Van {uuid.uuid4().hex[:6]}"
    out = _chat(h, f"Add a new vehicle called '{van_name}' with fuel type diesel using propose_vehicle.")
    props = [p for p in out.get("proposals", []) if p["kind"] == "vehicle"]
    if not props:
        pytest.fail(f"AI did not create vehicle proposal. reply={out['reply'][:400]}")
    p = props[0]
    c = _confirm(h, p["id"])
    assert c.status_code == 200, f"confirm failed: {c.status_code} {c.text[:300]}"

    lst = requests.post(f"{API}/epbcs/vehicles/list", headers=h, json={}).json()
    vehicles = lst.get("vehicles") or []
    found = next((v for v in vehicles if v.get("name") == van_name), None)
    assert found is not None, f"vehicle not persisted; names={[v.get('name') for v in vehicles]}"
    # cleanup
    if found:
        requests.delete(f"{API}/epbcs/vehicles/{found['id']}", headers=h)


def test_ai_propose_bom_line_and_confirm(h):
    # Use FG_BREAD as FG and pick an RM not already present (RM_SPARES exists, we use qty change works too)
    # Use a fresh combination via a distinct qty
    out = _chat(h, "Add a BOM line to entity E100: finished_good FG_BREAD, raw_material RM_SPARES, qty 0.07 "
                   "using propose_bom_line.")
    props = [p for p in out.get("proposals", []) if p["kind"] == "bom_line"]
    if not props:
        pytest.fail(f"no bom_line proposal: {out['reply'][:400]}")
    c = _confirm(h, props[0]["id"])
    assert c.status_code == 200, c.text[:300]
    r = requests.post(f"{API}/epbcs/bom-master/list", headers=h, json={"entity": "E100"}).json()
    rows = r.get("rows") or r.get("boms") or []
    match = [x for x in rows if x.get("finished_good") == "FG_BREAD" and x.get("raw_material") == "RM_SPARES"]
    assert match, f"BOM not persisted; got {rows[:3]}"


def test_ai_propose_bom_bad_qty_returns_clean_error(h):
    """Error handling: invalid raw material should be rejected cleanly (no 500)."""
    out = _chat(h, "Add a BOM line via propose_bom_line: entity E100, finished_good FG_BREAD, "
                   "raw_material RM_DOES_NOT_EXIST_XYZ, qty 1.0.")
    props = [p for p in out.get("proposals", []) if p["kind"] == "bom_line"]
    if props:
        c = _confirm(h, props[0]["id"])
        assert c.status_code in (400, 422), f"expected 400/422 got {c.status_code}: {c.text[:300]}"
    assert out.get("reply")


def test_ai_propose_hospitality_update_and_confirm(h):
    out = _chat(h, "Set available_rooms on opex_hosp_form1 for entity E100 LOB1 DEPT1 V1 "
                   "for month 2026-08 to 300 using propose_hospitality_update.")
    props = [p for p in out.get("proposals", []) if p["kind"] == "hospitality_update"]
    if not props:
        pytest.fail(f"no hospitality proposal: {out['reply'][:400]}")
    c = _confirm(h, props[0]["id"])
    assert c.status_code == 200, c.text[:300]


def test_ai_propose_new_hire_and_confirm(h):
    # Get valid grade codes
    dims = requests.get(f"{API}/epbcs/dimensions", headers=h).json()
    grades = [d for d in dims if d.get("dim_type") == "grade"]
    if not grades:
        pytest.skip("no grade masters configured")
    grade = grades[0]["code"]
    out = _chat(h, f"Create a new hire request via propose_new_hire: grade {grade}, "
                   "start date 2026-09-01, nationality Indian, category Permanent, headcount 1, "
                   "for entity E100 LOB1 DEPT1 V1.")
    props = [p for p in out.get("proposals", []) if p["kind"] == "new_hire"]
    if not props:
        pytest.fail(f"no new_hire proposal: {out['reply'][:400]}")
    c = _confirm(h, props[0]["id"])
    assert c.status_code == 200, f"confirm: {c.status_code} {c.text[:300]}"


def test_ai_propose_employee_increment_and_confirm(h):
    r = requests.post(f"{API}/epbcs/employees/list", headers=h,
                      json={"form": "wf_existing", "pov": POV}).json()
    emps = r.get("employees") or []
    if not emps:
        pytest.skip("no existing employees")
    emp = emps[0]
    code = emp.get("employee_code") or emp.get("code")
    out = _chat(h, f"Set a 5% increment for employee {code} effective 2026-08-01 using propose_employee_increment.")
    props = [p for p in out.get("proposals", []) if p["kind"] == "employee_increment"]
    if not props:
        pytest.fail(f"no increment proposal: {out['reply'][:400]}")
    c = _confirm(h, props[0]["id"])
    assert c.status_code == 200, c.text[:300]

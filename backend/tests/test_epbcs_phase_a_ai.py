"""EPBCS Phase A — AI assistant (Planning chat) must speak `division`, not cost centre,
and create a WBS project + asset purchase end-to-end via proposal→confirm."""
import os
import re

import pytest
import requests
from dotenv import dotenv_values

_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASS = "Karthik2030$"

LOB, DEPT = "TESTLOBAI", "TESTDEPTAI"


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    assert r.status_code == 200, r.text[:300]
    return {"Authorization": f"Bearer {r.json()['token']}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def masters(h):
    ids = []
    for dt, code, name in (("line_of_business", LOB, "TEST AI LOB"),
                           ("department", DEPT, "TEST AI Dept")):
        r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                          json={"dim_type": dt, "code": code, "name": name})
        assert r.status_code == 200, r.text[:300]
        ids.append(r.json()["id"])
    yield
    for i in ids:
        requests.delete(f"{API}/epbcs/dimensions/{i}", headers=h)


def _chat(h, msg, sid=None):
    r = requests.post(f"{API}/epbcs/ai/chat", headers=h,
                      json={"message": msg, "session_id": sid or ""}, timeout=180)
    assert r.status_code == 200, f"ai/chat {r.status_code}: {r.text[:400]}"
    return r.json()


def test_ai_creates_wbs_project_with_division(h, masters):
    pov = f"entity E100, line of business {LOB}, department {DEPT}, version V1"
    out = _chat(h, f"Create a new CapEx WBS project named 'TEST AI Fibre Upgrade' "
                   f"in division D30 for {pov}. Description: TEST AI created. "
                   f"Do not add any tasks to it.")
    print("REPLY:", out["reply"][:600])
    assert "cost centre" not in out["reply"].lower(), "AI still mentions Cost Centre"
    assert out["proposals"], f"no proposal returned: {out['reply'][:500]}"
    p = next((x for x in out["proposals"] if x["kind"] == "project_create"), None)
    assert p is not None, out["proposals"]
    assert "D30" in p["summary"], p["summary"]

    c = requests.post(f"{API}/epbcs/ai/confirm", headers=h, json={"proposal_id": p["id"]}, timeout=120)
    assert c.status_code == 200, f"confirm {c.status_code}: {c.text[:400]}"

    lst = requests.post(f"{API}/epbcs/projects/list", headers=h, json={
        "pov": {"entity": "E100", "line_of_business": LOB, "department": DEPT,
                "version": "V1"}}).json()
    proj = next((x for x in lst["projects"] if "TEST AI Fibre" in x.get("project_name", "")), None)
    assert proj is not None, [x.get("project_name") for x in lst["projects"]]
    assert proj["division"] == "D30", proj
    assert re.fullmatch(r"D30_FY\d{2}_\d{3}", proj["project_code"]), proj["project_code"]
    requests.delete(f"{API}/epbcs/projects/{proj['id']}", headers=h)


def test_ai_asset_purchase_with_division(h, masters):
    cats = [d for d in requests.get(f"{API}/epbcs/dimensions", headers=h).json()
            if d["dim_type"] == "asset_category"]
    combos = requests.get(f"{API}/epbcs/valid-combos", headers=h).json()
    rows = combos if isinstance(combos, list) else combos.get("combos", [])
    valid = next((c for c in rows if c.get("division") == "D30"), None)
    cat = valid["asset_category"] if valid else cats[0]["code"]
    if not valid:
        requests.post(f"{API}/epbcs/valid-combos", headers=h,
                      json={"division": "D30", "asset_category": cat, "valid": True})
    out = _chat(h, f"Record an asset purchase in division D30, asset category {cat}, "
                   f"description 'TEST AI Server', supplier 'TEST Vendor', purchase date "
                   f"2027-03-01, capitalization start 2027-04-01, currency AED, units 2, "
                   f"rate 25000, for entity E100, line of business {LOB}, department {DEPT}, "
                   f"version V1.")
    print("REPLY:", out["reply"][:600])
    assert "cost centre" not in out["reply"].lower(), "AI still mentions Cost Centre"
    p = next((x for x in out["proposals"] if x["kind"] == "asset_create"), None)
    assert p is not None, f"no asset_create proposal: {out['reply'][:500]}"
    c = requests.post(f"{API}/epbcs/ai/confirm", headers=h, json={"proposal_id": p["id"]}, timeout=120)
    assert c.status_code == 200, f"confirm {c.status_code}: {c.text[:400]}"
    lst = requests.post(f"{API}/epbcs/assets/list", headers=h, json={
        "pov": {"entity": "E100", "line_of_business": LOB, "department": DEPT,
                "version": "V1"}}).json()
    arr = lst if isinstance(lst, list) else lst.get("assets", [])
    a = next((x for x in arr if "TEST AI Server" in (x.get("description") or "")), None)
    assert a is not None, [x.get("description") for x in arr]
    assert a["division"] == "D30", a
    assert re.fullmatch(r"D30_FY\d{2}_DP_\d{3}", a["asset_code"]), a["asset_code"]
    requests.delete(f"{API}/epbcs/assets/{a['id']}", headers=h)

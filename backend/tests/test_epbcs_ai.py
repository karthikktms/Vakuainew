"""EPBCS AI Assistant tests — chat, proposals, confirm, dismiss, history."""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://repo-loader-54.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASSWORD = "admin123"
AI_TIMEOUT = 180  # AI calls can take up to 120s


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def hdr(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _chat(hdr, sid, message):
    r = requests.post(f"{BASE_URL}/api/epbcs/ai/chat",
                      json={"session_id": sid, "message": message},
                      headers=hdr, timeout=AI_TIMEOUT)
    assert r.status_code == 200, f"chat failed: {r.status_code} {r.text[:400]}"
    return r.json()


# ---- Read query ----
def test_ai_chat_read_query(hdr):
    r = _chat(hdr, "test_read_1", "What accounts do we have and what is the budget cycle?")
    reply = r.get("reply", "")
    assert reply, "empty reply"
    assert r.get("session_id")
    print("READ REPLY:", reply[:400])
    # Should mention real codes or actuals_through/2026
    low = reply.lower()
    assert any(k in reply for k in ["40100", "E100", "CC100", "49"]) or "account" in low
    assert "2026" in reply or "2027" in reply or "actuals" in low or "cycle" in low


# ---- Multi-turn memory ----
def test_ai_multi_turn_memory(hdr):
    sid = "test_memory_1"
    r1 = _chat(hdr, sid, "List the entities.")
    print("TURN1:", r1["reply"][:300])
    assert "E100" in r1["reply"] and "E200" in r1["reply"]
    r2 = _chat(hdr, sid, "What is the base currency of the second one?")
    print("TURN2:", r2["reply"][:300])
    # E200 base currency is AED per demo data
    assert "AED" in r2["reply"] or "E200" in r2["reply"]


# ---- Write proposal (budget_update) ----
@pytest.fixture(scope="module")
def budget_proposal(hdr):
    sid = "test_write_budget_1"
    msg = ("Set account 50900 to 12000 for March 2027 in the Other Expenses (opex_other) form "
           "for entity E100, division D10, cost centre CC100, currency USD, scenario BUD, version V1.")
    r = _chat(hdr, sid, msg)
    print("PROPOSAL REPLY:", r["reply"][:500])
    props = r.get("proposals") or []
    assert props, f"no proposals returned: {r}"
    p = props[0]
    assert p["kind"] == "budget_update"
    assert p["status"] == "pending"
    reply_low = r["reply"].lower()
    assert "applied" not in reply_low or "will be applied" in reply_low or "await" in reply_low
    return {"session_id": sid, "proposal": p}


def test_ai_budget_proposal_created(budget_proposal):
    p = budget_proposal["proposal"]
    assert p.get("summary"), "proposal has no human-readable summary"


# ---- Confirm proposal ----
def test_ai_confirm_and_persist(hdr, budget_proposal):
    pid = budget_proposal["proposal"]["id"]
    r = requests.post(f"{BASE_URL}/api/epbcs/ai/confirm",
                      json={"proposal_id": pid}, headers=hdr, timeout=60)
    assert r.status_code == 200, r.text
    assert r.json().get("status") == "applied"

    # Verify persistence via budget-grid
    pov = {"entity": "E100", "division": "D10", "cost_centre": "CC100",
           "currency": "USD", "scenario": "BUD", "version": "V1"}
    g = requests.post(f"{BASE_URL}/api/epbcs/budget-grid",
                      json={"form": "opex_other", "pov": pov},
                      headers=hdr, timeout=30)
    assert g.status_code == 200, g.text
    rows = g.json().get("rows") or g.json().get("lines") or []
    # find account 49100
    match = next((row for row in rows if str(row.get("code")) == "50900"), None)
    assert match, f"account 50900 not found in grid rows"
    vals = match.get("values") or {}
    assert float(vals.get("2027-03", 0)) == 12000.0, f"value mismatch: {vals.get('2027-03')}"

    # Second confirm returns 400
    r2 = requests.post(f"{BASE_URL}/api/epbcs/ai/confirm",
                       json={"proposal_id": pid}, headers=hdr, timeout=30)
    assert r2.status_code == 400, r2.text


# ---- Dismiss proposal ----
def test_ai_dismiss(hdr):
    sid = "test_dismiss_1"
    msg = ("Set account 50900 to 5000 for April 2027 in opex_other for entity E100, division D10, "
           "cost centre CC100, currency USD, scenario BUD, version V1.")
    r = _chat(hdr, sid, msg)
    props = r.get("proposals") or []
    assert props, "no proposal to dismiss"
    pid = props[0]["id"]
    d1 = requests.post(f"{BASE_URL}/api/epbcs/ai/dismiss",
                       json={"proposal_id": pid}, headers=hdr, timeout=30)
    assert d1.status_code == 200
    assert d1.json().get("status") == "dismissed"
    d2 = requests.post(f"{BASE_URL}/api/epbcs/ai/dismiss",
                       json={"proposal_id": pid}, headers=hdr, timeout=30)
    assert d2.status_code == 404


# ---- History ----
def test_ai_history(hdr, budget_proposal):
    sid = budget_proposal["session_id"]
    r = requests.get(f"{BASE_URL}/api/epbcs/ai/history",
                     params={"session_id": sid}, headers=hdr, timeout=30)
    assert r.status_code == 200, r.text
    msgs = r.json().get("messages") or []
    assert len(msgs) >= 2
    # Should include applied proposal now
    has_applied = any(
        any(p.get("status") == "applied" for p in (m.get("proposals") or []))
        for m in msgs)
    assert has_applied, "expected an applied proposal in history"


# ---- Validation: closed month ----
def test_ai_validation_closed_month(hdr):
    sid = "test_closed_1"
    msg = ("Set account 49100 to 5000 for June 2026 in opex_other for entity E100, division D10, "
           "cost centre CC100, currency USD, scenario BUD, version V1.")
    r = _chat(hdr, sid, msg)
    print("CLOSED MONTH REPLY:", r["reply"][:400])
    props = r.get("proposals") or []
    # No pending proposal should be created for a closed month
    pending = [p for p in props if p.get("status") == "pending"]
    assert not pending, f"AI created pending proposal for closed month: {pending}"
    low = r["reply"].lower()
    assert any(k in low for k in ["closed", "actuals", "before", "cannot", "after"])

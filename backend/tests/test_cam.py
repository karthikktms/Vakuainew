"""Commodity Asset Management (CAM) — backend API tests."""
import os
import time
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://repo-loader-54.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PW = "admin123"


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PW}, timeout=30)
    assert r.status_code == 200, f"login failed {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def seeded(client):
    r = client.post(f"{API}/cam/seed-demo", timeout=30)
    assert r.status_code == 200
    return r.json()


# ---------- Masters ----------
def test_seed_idempotent(client, seeded):
    r = client.post(f"{API}/cam/seed-demo", timeout=30)
    assert r.status_code == 200
    assert r.json().get("note") == "already seeded"


def test_list_masters(client, seeded):
    r = client.get(f"{API}/cam/masters", timeout=30)
    assert r.status_code == 200
    ms = r.json()
    assert len(ms) >= 19
    kinds = {m["kind"] for m in ms}
    assert kinds >= {"commodity", "location", "counterparty", "transport_mode"}


def test_master_crud_and_duplicate(client, seeded):
    code = f"TESTC{uuid.uuid4().hex[:4].upper()}"
    payload = {"kind": "commodity", "code": code, "name": "Test Commodity",
               "attrs": {"group": "Crude", "uom": "bbl", "market_price": 1.0}}
    r = client.post(f"{API}/cam/masters", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    mid = r.json()["id"]

    # duplicate rejected
    r2 = client.post(f"{API}/cam/masters", json=payload, timeout=30)
    assert r2.status_code == 400

    # missing code
    r3 = client.post(f"{API}/cam/masters",
                     json={"kind": "commodity", "code": "", "name": "X"}, timeout=30)
    assert r3.status_code == 400

    # missing name
    r4 = client.post(f"{API}/cam/masters",
                     json={"kind": "commodity", "code": "XYZAB", "name": ""}, timeout=30)
    assert r4.status_code == 400

    # cleanup
    rd = client.delete(f"{API}/cam/masters/{mid}", timeout=30)
    assert rd.status_code == 200


# ---------- Deals ----------
def test_list_deals(client, seeded):
    r = client.get(f"{API}/cam/deals", timeout=30)
    assert r.status_code == 200
    deals = r.json()
    assert len(deals) >= 8
    assert all("deal_no" in d for d in deals)


def test_deal_validations(client, seeded):
    base = {"side": "buy", "commodity": "WTI", "counterparty": "VITOL",
            "location": "CUSH", "transport_mode": "PIPE",
            "delivery_start": "2026-09-01", "delivery_end": "2026-09-30",
            "volume": 1000, "price": 80.0}
    # unknown commodity
    r = client.post(f"{API}/cam/deals", json={**base, "commodity": "ZZZ"}, timeout=30)
    assert r.status_code == 400
    # negative volume
    r = client.post(f"{API}/cam/deals", json={**base, "volume": -5}, timeout=30)
    assert r.status_code == 400
    # end before start
    r = client.post(f"{API}/cam/deals",
                    json={**base, "delivery_start": "2026-10-01",
                          "delivery_end": "2026-09-01"}, timeout=30)
    assert r.status_code == 400


def test_deal_with_movements_cannot_be_deleted(client, seeded):
    deals = client.get(f"{API}/cam/deals", timeout=30).json()
    d = next(d for d in deals if d["deal_no"] == "D-2026-0001")
    r = client.delete(f"{API}/cam/deals/{d['id']}", timeout=30)
    assert r.status_code == 400


def test_deal_create_and_delete_roundtrip(client, seeded):
    payload = {"side": "buy", "commodity": "WTI", "counterparty": "VITOL",
               "location": "CUSH", "transport_mode": "PIPE",
               "delivery_start": "2026-11-01", "delivery_end": "2026-11-30",
               "volume": 10000, "price": 78.0, "price_type": "fixed",
               "currency": "USD", "status": "open"}
    r = client.post(f"{API}/cam/deals", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    rd = client.delete(f"{API}/cam/deals/{did}", timeout=30)
    assert rd.status_code == 200


# ---------- Movements ----------
def test_movement_validations(client, seeded):
    # unknown deal
    r = client.post(f"{API}/cam/movements",
                    json={"deal_no": "D-NOPE", "mode": "PIPE",
                          "from_location": "CUSH", "to_location": "HOU-T1",
                          "nominated_volume": 100, "scheduled_date": "2026-08-01"},
                    timeout=30)
    assert r.status_code == 400
    # unknown location
    r = client.post(f"{API}/cam/movements",
                    json={"deal_no": "D-2026-0001", "mode": "PIPE",
                          "from_location": "XXXX", "to_location": "HOU-T1",
                          "nominated_volume": 100, "scheduled_date": "2026-08-01"},
                    timeout=30)
    assert r.status_code == 400


def test_movement_create_and_delete(client, seeded):
    r = client.post(f"{API}/cam/movements",
                    json={"deal_no": "D-2026-0001", "mode": "PIPE",
                          "from_location": "HOU-T1", "to_location": "CUSH",
                          "nominated_volume": 5000, "actual_volume": 0,
                          "scheduled_date": "2026-08-05", "status": "nominated"},
                    timeout=30)
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    rd = client.delete(f"{API}/cam/movements/{mid}", timeout=30)
    assert rd.status_code == 200


# ---------- Tickets ----------
def test_ticket_unknown_movement(client, seeded):
    r = client.post(f"{API}/cam/tickets",
                    json={"movement_no": "M-NOPE", "volume": 100, "ticket_date": "2026-08-01"},
                    timeout=30)
    assert r.status_code == 400


# ---------- Inventory ----------
def test_inventory_calc(client, seeded):
    r = client.get(f"{API}/cam/inventory", timeout=30)
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert len(rows) > 0
    for row in rows:
        expected = round(row["opening"] + row["receipts"] - row["deliveries"], 2)
        assert row["closing"] == expected
        assert row["valuation"] == round(row["closing"] * row["market_price"], 2)


# ---------- Reconciliation ----------
def test_reconciliation(client, seeded):
    r = client.get(f"{API}/cam/reconciliation", timeout=30)
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    statuses = {row["match_status"] for row in data["rows"]}
    # From seed: 4 matched, 1 exception expected
    assert data["matched"] >= 3
    assert data["exceptions"] >= 1
    # Check M-2026-0005 is exception (30110 actual vs 29650 ticketed)
    m5 = next((r for r in data["rows"] if r["movement_no"] == "M-2026-0005"), None)
    assert m5 is not None
    assert m5["match_status"] == "exception"
    assert abs(m5["variance"] - (29650 - 30110)) < 0.5


# ---------- Dashboard ----------
def test_dashboard(client, seeded):
    r = client.get(f"{API}/cam/dashboard", timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert "positions" in d and "inventory_value" in d and "recon" in d
    # Net WTI position from seed: buy 50000, sell 30000 => +20000
    wti = next((p for p in d["positions"] if p["commodity"] == "WTI"), None)
    assert wti is not None
    assert wti["net"] == 20000


# ---------- AI ----------
def test_ai_chat_wti_position(client, seeded):
    r = client.post(f"{API}/cam/ai/chat",
                    json={"message": "What is my net WTI position?"}, timeout=90)
    assert r.status_code == 200, r.text
    body = r.json()
    reply = (body.get("reply") or "").lower()
    assert "wti" in reply or "20,000" in reply or "20000" in reply


def test_ai_proposal_and_confirm(client, seeded):
    sid = f"test-{uuid.uuid4().hex[:8]}"
    r = client.post(f"{API}/cam/ai/chat",
                    json={"message": "Update deal D-2026-0003 status to scheduled",
                          "session_id": sid}, timeout=120)
    assert r.status_code == 200, r.text
    props = r.json().get("proposals") or []
    # Some LLM turns may ask for confirmation instead — retry up to 3 nudges
    tries = 0
    while not props and tries < 3:
        r = client.post(f"{API}/cam/ai/chat",
                        json={"message": "Yes please, proceed and create the proposal to update D-2026-0003 status to scheduled",
                              "session_id": sid}, timeout=120)
        assert r.status_code == 200
        props = r.json().get("proposals") or []
        tries += 1
    assert props, f"No proposal returned after nudges. Last reply: {r.json().get('reply')}"
    pid = props[0]["id"]
    rc = client.post(f"{API}/cam/ai/confirm", json={"proposal_id": pid}, timeout=60)
    assert rc.status_code == 200, rc.text
    # verify deal status changed
    deals = client.get(f"{API}/cam/deals", timeout=30).json()
    d3 = next(d for d in deals if d["deal_no"] == "D-2026-0003")
    assert d3["status"] == "scheduled"

    # history contains messages
    rh = client.get(f"{API}/cam/ai/history", params={"session_id": sid}, timeout=30)
    assert rh.status_code == 200
    msgs = rh.json().get("messages", [])
    assert len(msgs) >= 2


# ---------- EPBCS regression ----------
def test_epbcs_ai_still_works(client):
    r = client.post(f"{API}/epbcs/ai/chat",
                    json={"message": "List all entities"}, timeout=90)
    assert r.status_code == 200, r.text
    assert "reply" in r.json()

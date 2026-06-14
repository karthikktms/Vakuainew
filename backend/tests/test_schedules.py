"""Tests for ERP agent schedules (tenant-scoped + due-tick)."""
import os
from datetime import datetime, timezone
from urllib.parse import urljoin

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners", "password": "admin123"})
    assert r.status_code == 200
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_tenant(admin_token):
    r = requests.get(urljoin(BASE + "/", "auth/me"),
                     headers={"Authorization": f"Bearer {admin_token}"})
    u = r.json()
    company = (u.get("company") or "").strip().lower()
    return ("co:" + company) if company else u["id"]


@pytest.fixture
def saved_query(admin_token, admin_tenant):
    h = {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}
    r = requests.post(f"{BASE}/erp-agents/saved-queries", headers=h, json={
        "agent_key": "finance-account-overview",
        "label": "Sched test SQ",
        "prompt": "Show TB",
        "parsed_payload": {"q": "LedgerName='X'", "limit": 25},
    })
    sid = r.json()["id"]
    yield sid
    MONGO.erp_saved_queries.delete_one({"id": sid})


@pytest.fixture(autouse=True)
def wipe_schedules(admin_tenant):
    MONGO.erp_schedules.delete_many({"tenant_id": admin_tenant})
    yield
    MONGO.erp_schedules.delete_many({"tenant_id": admin_tenant})


def _h(t):
    return {"Authorization": f"Bearer {t}", "Content-Type": "application/json"}


def test_schedules_require_auth():
    assert requests.get(f"{BASE}/erp-agents/schedules").status_code == 401
    assert requests.post(f"{BASE}/erp-agents/schedules/run-due").status_code == 401


def test_create_monthly_schedule(admin_token, saved_query):
    r = requests.post(f"{BASE}/erp-agents/schedules", headers=_h(admin_token), json={
        "saved_query_id": saved_query, "cadence": "monthly",
        "day_of_month": 1, "hour_utc": 8,
    })
    assert r.status_code == 200
    s = r.json()
    assert s["cadence"] == "monthly"
    assert s["enabled"] is True
    assert s["run_count"] == 0
    # next_run_at must be on day_of_month at hour_utc and in the future
    nxt = datetime.fromisoformat(s["next_run_at"])
    assert nxt > datetime.now(timezone.utc)
    assert nxt.day == 1
    assert nxt.hour == 8


def test_create_rejects_unknown_saved_query(admin_token):
    r = requests.post(f"{BASE}/erp-agents/schedules", headers=_h(admin_token), json={
        "saved_query_id": "nope", "cadence": "daily", "hour_utc": 9,
    })
    assert r.status_code == 400


def test_toggle_flips_enabled(admin_token, saved_query):
    sid = requests.post(f"{BASE}/erp-agents/schedules", headers=_h(admin_token), json={
        "saved_query_id": saved_query, "cadence": "daily", "hour_utc": 9,
    }).json()["id"]
    r1 = requests.post(f"{BASE}/erp-agents/schedules/{sid}/toggle", headers=_h(admin_token)).json()
    assert r1["enabled"] is False
    r2 = requests.post(f"{BASE}/erp-agents/schedules/{sid}/toggle", headers=_h(admin_token)).json()
    assert r2["enabled"] is True


def test_run_due_advances_schedule(admin_token, saved_query, admin_tenant):
    sid = requests.post(f"{BASE}/erp-agents/schedules", headers=_h(admin_token), json={
        "saved_query_id": saved_query, "cadence": "daily", "hour_utc": 8,
    }).json()["id"]
    # Rewind next_run_at into the past
    MONGO.erp_schedules.update_one({"id": sid},
                                    {"$set": {"next_run_at": "2025-01-01T00:00:00+00:00"}})
    r = requests.post(f"{BASE}/erp-agents/schedules/run-due", headers=_h(admin_token)).json()
    assert r["due_count"] >= 1
    assert any(x["schedule_id"] == sid for x in r["ran"])
    after = MONGO.erp_schedules.find_one({"id": sid})
    assert after["run_count"] >= 1
    assert after["last_status"] is not None
    assert datetime.fromisoformat(after["next_run_at"]) > datetime.now(timezone.utc)


def test_disabled_schedule_not_run(admin_token, saved_query):
    sid = requests.post(f"{BASE}/erp-agents/schedules", headers=_h(admin_token), json={
        "saved_query_id": saved_query, "cadence": "daily", "hour_utc": 8, "enabled": False,
    }).json()["id"]
    MONGO.erp_schedules.update_one({"id": sid},
                                    {"$set": {"next_run_at": "2025-01-01T00:00:00+00:00"}})
    r = requests.post(f"{BASE}/erp-agents/schedules/run-due", headers=_h(admin_token)).json()
    assert all(x["schedule_id"] != sid for x in r["ran"])
    assert MONGO.erp_schedules.find_one({"id": sid})["run_count"] == 0


def test_cross_tenant_delete_blocked(admin_token):
    MONGO.erp_schedules.insert_one({
        "id": "sch-other", "tenant_id": "OTHER-TENANT", "saved_query_id": "x",
        "agent_key": "finance-account-overview", "label": "x", "cadence": "daily",
        "day_of_week": 0, "day_of_month": 1, "hour_utc": 8, "enabled": True,
        "owner_user_id": "x", "owner_email": "x", "last_run_at": None, "last_status": None,
        "next_run_at": "2030-01-01T00:00:00+00:00", "run_count": 0,
        "created_at": "2026-01-01T00:00:00+00:00",
    })
    try:
        r = requests.delete(f"{BASE}/erp-agents/schedules/sch-other", headers=_h(admin_token))
        assert r.status_code == 404
        assert MONGO.erp_schedules.find_one({"id": "sch-other"}) is not None
    finally:
        MONGO.erp_schedules.delete_one({"id": "sch-other"})


def test_run_now_runs_immediately(admin_token, saved_query):
    """run-now must execute even when next_run_at is in the future."""
    sid = requests.post(f"{BASE}/erp-agents/schedules", headers=_h(admin_token), json={
        "saved_query_id": saved_query, "cadence": "monthly",
        "day_of_month": 1, "hour_utc": 8,
    }).json()["id"]
    # next_run_at is in the future, but run-now should still execute
    r = requests.post(f"{BASE}/erp-agents/schedules/{sid}/run-now", headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json()["schedule_id"] == sid
    after = MONGO.erp_schedules.find_one({"id": sid})
    assert after["run_count"] == 1
    assert after["last_status"] is not None


def test_run_now_404_for_unknown_or_cross_tenant(admin_token):
    assert requests.post(f"{BASE}/erp-agents/schedules/nope/run-now",
                        headers=_h(admin_token)).status_code == 404

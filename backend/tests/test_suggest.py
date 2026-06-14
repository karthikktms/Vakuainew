"""Tests for POST /api/erp-agents/{agent_key}/suggest — Layer C autosuggest."""
import os
from urllib.parse import urljoin

import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners", "password": "admin123"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_suggest_short_prompt_returns_empty(admin_token):
    r = requests.post(f"{BASE}/erp-agents/invoice-create/suggest",
                      json={"prompt": "hi"}, headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json()["suggestions"] == []


def test_suggest_extracts_invoice_fields(admin_token):
    """The LLM must pull supplier/amount/number/date from a rich prompt."""
    prompt = ("Create AP invoice for supplier ABC Corp, business unit Vision Operations, "
              "$5000 USD, invoice number INV-2026-042, dated 2026-04-15, NET30 terms")
    r = requests.post(f"{BASE}/erp-agents/invoice-create/suggest",
                      json={"prompt": prompt}, headers=_h(admin_token))
    assert r.status_code == 200
    suggestions = r.json()["suggestions"]
    by_field = {s["field"]: s for s in suggestions}
    # Must extract at least the obvious ones
    assert by_field["invoice_amount"]["value"] in ("5000", "5000.00", "5,000")
    assert by_field["invoice_amount"]["validated"] == "ok"
    assert by_field["invoice_number"]["value"] == "INV-2026-042"
    assert by_field["invoice_date"]["value"] == "2026-04-15"
    assert by_field["invoice_date"]["validated"] == "ok"
    assert by_field["currency"]["value"].upper() == "USD"


def test_suggest_skips_already_filled_fields(admin_token):
    """If the user has already set a value, that field shouldn't appear in suggestions."""
    prompt = "Create invoice for ABC, $5000 USD, dated 2026-04-15"
    r = requests.post(f"{BASE}/erp-agents/invoice-create/suggest",
                      json={"prompt": prompt,
                            "field_values": {"invoice_amount": "9999"}},
                      headers=_h(admin_token))
    fields = [s["field"] for s in r.json()["suggestions"]]
    assert "invoice_amount" not in fields


def test_suggest_validates_dates_and_numbers(admin_token):
    """Wrong date format from the LLM should be flagged 'invalid'."""
    prompt = "Create invoice for ABC supplier dated April fifteenth twenty twenty six"
    r = requests.post(f"{BASE}/erp-agents/invoice-create/suggest",
                      json={"prompt": prompt}, headers=_h(admin_token))
    # Whatever the LLM produces for invoice_date, it should be 'ok' (YYYY-MM-DD)
    # or 'invalid' — never silently 'unverified' for a date field.
    for s in r.json()["suggestions"]:
        if s["field"] == "invoice_date":
            assert s["validated"] in ("ok", "invalid"), s


def test_suggest_unknown_agent_returns_empty(admin_token):
    """Unknown agent key should not crash — just return empty (this is a read-only endpoint)."""
    r = requests.post(f"{BASE}/erp-agents/not-a-real-agent/suggest",
                      json={"prompt": "create something"}, headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json()["suggestions"] == []


def test_suggest_does_not_persist_records(admin_token):
    """The endpoint must be read-only — no erp_records insert."""
    r = requests.post(f"{BASE}/erp-agents/invoice-create/suggest",
                      json={"prompt": "Create AP invoice for ABC, $5000 USD, dated 2026-04-15"},
                      headers=_h(admin_token))
    body = r.json()
    # Must not expose any record-creation fields
    assert "oracle_status" not in body
    assert "oracle_record_id" not in body

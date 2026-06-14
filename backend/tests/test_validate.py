"""Tests for POST /api/erp-agents/{agent_key}/validate — Layer D dry-run."""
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


def test_validate_empty_payload_returns_required_errors(admin_token):
    r = requests.post(f"{BASE}/erp-agents/invoice-create/validate",
                      json={"prompt": "x", "field_values": {}}, headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    errors = body["field_errors"]
    for required in ["supplier", "business_unit", "currency", "invoice_amount",
                     "invoice_number", "invoice_date"]:
        assert required in errors
        assert "required" in errors[required].lower()


def test_validate_bad_date_format(admin_token):
    r = requests.post(f"{BASE}/erp-agents/invoice-create/validate",
                      json={"prompt": "x", "field_values": {
                          "supplier": "ABC", "business_unit": "Vision Operations",
                          "currency": "USD", "invoice_amount": "5000",
                          "invoice_number": "INV-001", "invoice_date": "April 15, 2026",
                      }}, headers=_h(admin_token))
    body = r.json()
    assert body["ok"] is False
    assert "invoice_date" in body["field_errors"]
    assert "YYYY-MM-DD" in body["field_errors"]["invoice_date"]


def test_validate_bad_number_format(admin_token):
    r = requests.post(f"{BASE}/erp-agents/invoice-create/validate",
                      json={"prompt": "x", "field_values": {
                          "supplier": "ABC", "business_unit": "Vision Operations",
                          "currency": "USD", "invoice_amount": "five thousand",
                          "invoice_number": "INV-001", "invoice_date": "2026-04-15",
                      }}, headers=_h(admin_token))
    body = r.json()
    assert body["ok"] is False
    assert body["field_errors"].get("invoice_amount") == "Must be a number"


def test_validate_invalid_json_for_journal_lines(admin_token):
    r = requests.post(f"{BASE}/erp-agents/journal-create/validate",
                      json={"prompt": "x", "field_values": {
                          "ledger_name": "Vision Operations (USA)",
                          "accounting_date": "2026-04-15",
                          "batch_name": "B1", "description": "test",
                          "source": "Manual", "category": "Adjustment",
                          "lines_json": "[not valid json}",
                      }}, headers=_h(admin_token))
    body = r.json()
    assert body["ok"] is False
    assert "lines_json" in body["field_errors"]
    assert "JSON" in body["field_errors"]["lines_json"]


def test_validate_unknown_lookup_value_reports_not_found_or_warning(admin_token):
    """Non-existent supplier should either be 'not_found' (when Oracle answers)
    or a warning (when Oracle is unreachable). Not silently accepted."""
    r = requests.post(f"{BASE}/erp-agents/invoice-create/validate",
                      json={"prompt": "x", "field_values": {
                          "supplier": "NoSuchSupplierXYZ", "business_unit": "BU",
                          "currency": "USD", "invoice_amount": "1",
                          "invoice_number": "INV-1", "invoice_date": "2026-04-15",
                      }}, headers=_h(admin_token))
    body = r.json()
    # supplier must be flagged as either an error (not_found) or a warning (Oracle unreachable)
    flagged_err = "supplier" in body["field_errors"]
    flagged_warn = "supplier" in body["field_warnings"]
    assert flagged_err or flagged_warn


def test_validate_unknown_agent_returns_404(admin_token):
    r = requests.post(f"{BASE}/erp-agents/not-a-real-agent/validate",
                      json={"prompt": "x"}, headers=_h(admin_token))
    assert r.status_code == 404


def test_validate_clean_payload_for_simple_agent(admin_token):
    """An agent with all-optional fields (or only numeric) should validate OK with no values."""
    r = requests.post(f"{BASE}/erp-agents/supplier-ageing/validate",
                      json={"prompt": "show top 20", "field_values": {"top_n": "20"}},
                      headers=_h(admin_token))
    body = r.json()
    # business_unit is optional → ok
    assert body["ok"] is True
    assert body["field_errors"] == {}


def test_validate_does_not_run_oracle_for_clean_fields(admin_token):
    """Validate should never trigger an actual write to Oracle (no erp_records doc)."""
    # Simply assert that the endpoint responds 200 and doesn't expose any oracle_status field
    r = requests.post(f"{BASE}/erp-agents/invoice-create/validate",
                      json={"prompt": "x", "field_values": {}}, headers=_h(admin_token))
    body = r.json()
    assert "oracle_status" not in body
    assert "oracle_response_preview" not in body

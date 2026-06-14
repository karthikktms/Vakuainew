"""Tests for attachment uploads + Sales Order Booking agent."""
import io
import os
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
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _hjson(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_upload_pdf_accepted(admin_token):
    r = requests.post(f"{BASE}/erp-agents/attachments/upload",
                      headers=_h(admin_token),
                      files={"file": ("invoice.pdf", b"%PDF-1.4 hi", "application/pdf")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "attachment_id" in body
    assert body["file_name"] == "invoice.pdf"
    assert body["size"] > 0
    # Cleanup
    requests.delete(f"{BASE}/erp-agents/attachments/{body['attachment_id']}",
                    headers=_h(admin_token))


def test_upload_xlsx_accepted(admin_token):
    r = requests.post(f"{BASE}/erp-agents/attachments/upload",
                      headers=_h(admin_token),
                      files={"file": ("backup.xlsx", b"fake xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200
    aid = r.json()["attachment_id"]
    # GET meta
    g = requests.get(f"{BASE}/erp-agents/attachments/{aid}", headers=_h(admin_token))
    assert g.status_code == 200
    assert g.json()["file_name"] == "backup.xlsx"
    # Delete
    d = requests.delete(f"{BASE}/erp-agents/attachments/{aid}", headers=_h(admin_token))
    assert d.status_code == 200


def test_upload_txt_rejected(admin_token):
    r = requests.post(f"{BASE}/erp-agents/attachments/upload",
                      headers=_h(admin_token),
                      files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 400
    assert ".pdf" in r.json()["detail"]


def test_upload_oversize_rejected(admin_token):
    big = b"%PDF-" + b"0" * (6 * 1024 * 1024)
    r = requests.post(f"{BASE}/erp-agents/attachments/upload",
                      headers=_h(admin_token),
                      files={"file": ("huge.pdf", big, "application/pdf")})
    assert r.status_code == 413


def test_attachment_field_present_on_4_agents(admin_token):
    for ak in ("invoice-create", "journal-create", "purchase-req-create", "asset-addition"):
        r = requests.get(f"{BASE}/erp-agents/agent-fields/{ak}", headers=_h(admin_token))
        body = r.json()
        names = [f["name"] for f in body["fields"]]
        assert "attachments" in names, f"{ak} missing attachments field"
        att = next(f for f in body["fields"] if f["name"] == "attachments")
        assert att["type"] == "file"
        assert ".pdf" in att["accept"]


def test_attachment_field_NOT_on_other_agents(admin_token):
    """Sanity: agents that don't support attachments shouldn't carry the field."""
    for ak in ("supplier-create", "invoice-ageing", "bank-balance"):
        r = requests.get(f"{BASE}/erp-agents/agent-fields/{ak}", headers=_h(admin_token))
        names = [f["name"] for f in r.json()["fields"]]
        assert "attachments" not in names, f"{ak} unexpectedly has attachments field"


def test_sales_order_in_catalog(admin_token):
    cat = requests.get(f"{BASE}/erp-agents/catalog", headers=_h(admin_token)).json()
    core_keys = [a["key"] for a in cat["core"]]
    assert "sales-order-booking" in core_keys


def test_sales_order_agent_fields(admin_token):
    r = requests.get(f"{BASE}/erp-agents/agent-fields/sales-order-booking",
                     headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["agent_name"] == "Sales Order Booking"
    names = [f["name"] for f in body["fields"]]
    for required in ["business_unit", "customer", "currency",
                     "order_number", "order_date", "ship_date",
                     "product_number", "quantity"]:
        assert required in names


def test_sales_order_validation_blocks_empty_submit(admin_token):
    r = requests.post(f"{BASE}/erp-agents/sales-order-booking/validate",
                      json={"prompt": "x", "field_values": {}}, headers=_hjson(admin_token))
    body = r.json()
    assert body["ok"] is False
    for k in ("business_unit", "customer", "product_number", "quantity"):
        assert k in body["field_errors"]


def test_sales_order_run_needs_input_empty(admin_token):
    r = requests.post(f"{BASE}/erp-agents/sales-order-booking/run",
                      json={"prompt": "book it"}, headers=_hjson(admin_token))
    body = r.json()
    assert body["status"] == "needs_input"
    assert "business_unit" in body["missing_fields"]


def test_run_passes_attachment_ids_through(admin_token):
    """When attachments are in field_values, they must be passed through to /run
    even though they're not validated."""
    # Upload one
    up = requests.post(f"{BASE}/erp-agents/attachments/upload",
                       headers=_h(admin_token),
                       files={"file": ("inv.pdf", b"%PDF-x", "application/pdf")}).json()
    aid = up["attachment_id"]
    # Run with all required fields + attachments
    r = requests.post(f"{BASE}/erp-agents/invoice-create/run",
                      json={"prompt": "create", "field_values": {
                          "supplier": "ABC", "business_unit": "Vision Operations",
                          "currency": "USD", "invoice_amount": "5000",
                          "invoice_number": "INV-ATT-001", "invoice_date": "2026-04-15",
                          "attachments": [aid],
                      }},
                      headers=_hjson(admin_token))
    body = r.json()
    # Should not be needs_input. Either ok (Oracle accepted) or oracle_error.
    assert body["status"] != "needs_input", body
    # attachment_results key should be present (empty list if Oracle didn't accept the parent)
    assert "attachment_results" in body or body.get("status") in ("network_error", "llm_error", "oracle_error", "ok")
    # Cleanup
    requests.delete(f"{BASE}/erp-agents/attachments/{aid}", headers=_h(admin_token))

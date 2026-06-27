"""Unit tests for the P2P anomaly detectors.

These tests feed synthetic Fusion-shaped payloads into each detector and
assert the right findings come back. They do not require a running Oracle
instance — they verify the rule logic in isolation.
"""
import os
import sys

import pytest

# Make backend importable when tests run from this folder
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from p2p_detectors import (  # noqa: E402
    DETECTOR_REGISTRY,
    detect_after_hours,
    detect_backdated_contract,
    detect_blanket_po_abuse,
    detect_concentration_of_spend,
    detect_duplicate_invoices,
    detect_duplicate_payments,
    detect_duplicate_suppliers,
    detect_early_payment,
    detect_early_receipt,
    detect_fake_shell_supplier,
    detect_grn_without_po,
    detect_inflated_invoice,
    detect_invoice_without_po,
    detect_over_receipt,
    detect_period_end_spike,
    detect_po_splitting,
    detect_rapid_onboarding,
    detect_round_amount_invoices,
    detect_shared_bank_accounts,
    detect_single_bid,
    detect_split_tenders,
    detect_threshold_skirting,
    detect_unusual_spend_spike,
    run_detector,
)


# ---------------------------------------------------------------------------
# Supplier Management
# ---------------------------------------------------------------------------
def test_duplicate_suppliers_flags_near_identical_names():
    items = [
        {"SupplierId": 1, "SupplierName": "Acme Corp Inc."},
        {"SupplierId": 2, "SupplierName": "acme corporation"},
        {"SupplierId": 3, "SupplierName": "Globex Ltd"},
    ]
    f = detect_duplicate_suppliers(items)
    assert len(f) == 2
    assert all("acme" in x["evidence"]["normalized_name"] for x in f)


def test_fake_shell_supplier_flags_missing_taxpayer_id():
    items = [
        {"SupplierName": "Real Co", "TaxpayerId": "TX-123"},
        {"SupplierName": "Shell LLC", "TaxpayerId": ""},
        {"SupplierName": "Ghost Inc"},
    ]
    f = detect_fake_shell_supplier(items)
    assert len(f) == 2
    assert {x["record"]["SupplierName"] for x in f} == {"Shell LLC", "Ghost Inc"}


def test_shared_bank_accounts_flags_same_iban_across_suppliers():
    items = [
        {"SupplierName": "A", "BankAccountNumber": "DE1234"},
        {"SupplierName": "B", "BankAccountNumber": "DE1234"},
        {"SupplierName": "C", "BankAccountNumber": "FR9999"},
    ]
    f = detect_shared_bank_accounts(items)
    assert len(f) == 2
    assert all(x["severity"] == "Critical" for x in f)


def test_rapid_onboarding_flags_short_window():
    suppliers = [{"SupplierId": "S1", "CreationDate": "2026-01-01T10:00:00"}]
    pos = [{"SupplierId": "S1", "CreationDate": "2026-01-03T10:00:00", "TotalAmount": 50000}]
    f = detect_rapid_onboarding(pos, {"suppliers": suppliers})
    assert len(f) == 1
    assert f[0]["evidence"]["po_creation"].startswith("2026-01-03")


# ---------------------------------------------------------------------------
# Sourcing & Tendering
# ---------------------------------------------------------------------------
def test_single_bid_flags_low_response_count_on_closed_negotiations():
    items = [
        {"NegotiationId": 1, "ActiveResponseCount": 1, "StatusCode": "CLOSED"},
        {"NegotiationId": 2, "ActiveResponseCount": 5, "StatusCode": "CLOSED"},
        {"NegotiationId": 3, "ActiveResponseCount": 2, "StatusCode": "AWARDED"},
    ]
    f = detect_single_bid(items)
    assert len(f) == 2
    assert {x["record"]["NegotiationId"] for x in f} == {1, 3}


def test_split_tenders_flags_same_buyer_within_30_days():
    items = [
        {"Buyer": "alice", "CreationDate": "2026-01-01"},
        {"Buyer": "alice", "CreationDate": "2026-01-20"},
        {"Buyer": "bob", "CreationDate": "2026-01-01"},
    ]
    f = detect_split_tenders(items)
    assert len(f) == 1


# ---------------------------------------------------------------------------
# Purchasing
# ---------------------------------------------------------------------------
def test_po_splitting_flags_two_pos_under_threshold():
    items = [
        {"Supplier": "Acme", "CreationDate": "2026-01-01", "TotalAmount": 9000},
        {"Supplier": "Acme", "CreationDate": "2026-01-05", "TotalAmount": 9500},
        {"Supplier": "Globex", "CreationDate": "2026-01-01", "TotalAmount": 50000},
    ]
    f = detect_po_splitting(items)
    assert len(f) == 1
    assert f[0]["evidence"]["supplier"] == "Acme"


def test_threshold_skirting_flags_within_5pct_of_threshold():
    items = [
        {"TotalAmount": 9800},   # within 5% of 10000
        {"TotalAmount": 9000},   # below
        {"TotalAmount": 24500},  # within 5% of 25000
    ]
    f = detect_threshold_skirting(items)
    assert len(f) == 2
    ths = {x["evidence"]["threshold"] for x in f}
    assert ths == {10000, 25000}


def test_blanket_po_abuse_flags_high_consumption():
    items = [
        {"DocumentStyle": "BLANKET", "AgreementAmount": 100000, "AmountReleased": 95000},
        {"DocumentStyle": "BLANKET", "AgreementAmount": 100000, "AmountReleased": 50000},
        {"DocumentStyle": "STANDARD", "AgreementAmount": 100000, "AmountReleased": 100000},
    ]
    f = detect_blanket_po_abuse(items)
    assert len(f) == 1


def test_invoice_without_po_flags_missing_po_reference():
    items = [
        {"InvoiceNumber": "INV-1", "POHeaderId": 100},
        {"InvoiceNumber": "INV-2"},
        {"InvoiceNumber": "INV-3", "POHeaderId": None, "MatchOption": "RECEIPT"},
    ]
    f = detect_invoice_without_po(items)
    assert len(f) == 1
    assert f[0]["record"]["InvoiceNumber"] == "INV-2"


# ---------------------------------------------------------------------------
# Receiving
# ---------------------------------------------------------------------------
def test_over_receipt_flags_quantity_above_pct():
    items = [
        {"QuantityReceived": 110, "OrderedQuantity": 100},
        {"QuantityReceived": 102, "OrderedQuantity": 100},
        {"QuantityReceived": 95, "OrderedQuantity": 100},
    ]
    f = detect_over_receipt(items)
    assert len(f) == 1
    assert f[0]["evidence"]["received"] == 110


def test_grn_without_po_flags_missing_po():
    items = [{"PONumber": "PO1"}, {"PoNumber": None}, {}]
    f = detect_grn_without_po(items)
    assert len(f) == 2


def test_early_receipt_flags_earlier_than_expected():
    items = [
        {"TransactionDate": "2026-01-01", "ExpectedReceiptDate": "2026-01-10"},
        {"TransactionDate": "2026-01-10", "ExpectedReceiptDate": "2026-01-10"},
    ]
    f = detect_early_receipt(items)
    assert len(f) == 1


# ---------------------------------------------------------------------------
# Invoicing
# ---------------------------------------------------------------------------
def test_duplicate_invoices_flags_same_number_amount_supplier():
    items = [
        {"Supplier": "Acme", "InvoiceNumber": "INV-1", "InvoiceAmount": 5000},
        {"Supplier": "Acme", "InvoiceNumber": "INV-1", "InvoiceAmount": 5000},
        {"Supplier": "Acme", "InvoiceNumber": "INV-2", "InvoiceAmount": 5000},
    ]
    f = detect_duplicate_invoices(items)
    assert len(f) == 2
    assert all(x["severity"] == "Critical" for x in f)


def test_round_amount_invoices_flags_clean_multiples_of_1000():
    items = [
        {"InvoiceAmount": 10000},
        {"InvoiceAmount": 9999.50},
        {"InvoiceAmount": 500},  # below floor
    ]
    f = detect_round_amount_invoices(items)
    assert len(f) == 1
    assert f[0]["evidence"]["amount"] == 10000


def test_inflated_invoice_compares_against_po():
    invs = [{"InvoiceNumber": "I1", "InvoiceAmount": 12000, "POHeaderId": "PO1"}]
    pos = [{"POHeaderId": "PO1", "TotalAmount": 10000}]
    f = detect_inflated_invoice(invs, {"pos": pos})
    assert len(f) == 1
    assert f[0]["evidence"]["po_id"] == "PO1"


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------
def test_after_hours_flags_weekend_and_late_night():
    items = [
        {"CreationDate": "2026-02-07T22:30:00"},  # Saturday + late
        {"CreationDate": "2026-02-02T10:00:00"},  # Monday daytime
        {"CreationDate": "2026-02-02T03:15:00"},  # weekday but early morning
    ]
    f = detect_after_hours(items)
    assert len(f) == 2


def test_duplicate_payments_flags_same_supplier_amount():
    items = [
        {"Supplier": "Acme", "InvoiceAmount": 5000, "PaymentStatusFlag": "Y"},
        {"Supplier": "Acme", "InvoiceAmount": 5000, "PaymentStatusFlag": "Y"},
        {"Supplier": "Acme", "InvoiceAmount": 5000, "PaymentStatusFlag": "N"},
    ]
    f = detect_duplicate_payments(items)
    # Only 2 paid duplicates should be flagged
    assert len(f) == 2


def test_early_payment_flags_paid_before_due():
    items = [
        {"PaymentDate": "2026-01-01", "DueDate": "2026-01-15"},  # 14 days early
        {"PaymentDate": "2026-01-10", "DueDate": "2026-01-12"},  # within window
    ]
    f = detect_early_payment(items)
    assert len(f) == 1


# ---------------------------------------------------------------------------
# Spend Analytics
# ---------------------------------------------------------------------------
def test_concentration_of_spend_flags_dominant_supplier():
    items = [
        {"Supplier": "Acme", "TotalAmount": 80000},
        {"Supplier": "Globex", "TotalAmount": 10000},
        {"Supplier": "Initech", "TotalAmount": 10000},
    ]
    f = detect_concentration_of_spend(items)
    assert len(f) == 1
    assert f[0]["evidence"]["supplier"] == "Acme"
    assert f[0]["evidence"]["pct"] == 80.0


def test_period_end_spike_flags_high_day_vs_average():
    # Mostly low spend, one massive PO on the 30th of a 30-day month
    items = []
    for d in range(1, 27):
        items.append({"CreationDate": f"2026-01-{d:02d}T10:00:00", "TotalAmount": 1000})
    items.append({"CreationDate": "2026-01-30T10:00:00", "TotalAmount": 500000})
    f = detect_period_end_spike(items)
    assert len(f) == 1


def test_unusual_spend_spike_flags_month_over_month_jump():
    items = [
        {"Supplier": "Acme", "CreationDate": "2025-11-01", "TotalAmount": 10000},
        {"Supplier": "Acme", "CreationDate": "2025-12-01", "TotalAmount": 10000},
        {"Supplier": "Acme", "CreationDate": "2026-01-01", "TotalAmount": 50000},
    ]
    f = detect_unusual_spend_spike(items)
    assert len(f) == 1
    assert f[0]["evidence"]["supplier"] == "Acme"


def test_backdated_contract_flags_large_back_date():
    items = [
        {"ContractStartDate": "2025-01-01", "CreationDate": "2026-01-01"},
        {"ContractStartDate": "2026-01-01", "CreationDate": "2026-01-15"},
    ]
    f = detect_backdated_contract(items)
    assert len(f) == 1


# ---------------------------------------------------------------------------
# Registry-level run_detector
# ---------------------------------------------------------------------------
def test_run_detector_returns_findings_with_severity_counts():
    items = [
        {"SupplierName": "Acme Inc"},
        {"SupplierName": "ACME inc."},
    ]
    out = run_detector("p2p-02", items)
    assert out["finding_count"] == 2
    assert out["severity_counts"] == {"High": 2}
    assert out["detector"] == "detect_duplicate_suppliers"


def test_run_detector_handles_use_case_without_detector():
    out = run_detector("p2p-03", [{"x": 1}])
    assert out["finding_count"] == 0
    assert "OAAC" in out["note"]


def test_registry_covers_majority_of_use_cases():
    # We don't expect 100% (some need OAAC / audit data) but at least 26
    assert len(DETECTOR_REGISTRY) >= 26


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))

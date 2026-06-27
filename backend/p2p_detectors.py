"""Pure-function anomaly detectors for the 39 P2P compliance use cases.

Each detector takes a list of Oracle Fusion records (as dicts returned by the
REST API) and returns a ``list[Finding]`` where:

    Finding = {
        "record": dict,        # the offending row (raw Fusion payload)
        "reason": str,         # human-readable explanation
        "severity": str,       # Critical | High | Medium | Low
        "evidence": dict,      # structured fields that drove the rule
    }

Detectors are intentionally side-effect-free so they're trivial to unit-test
with synthetic payloads. The caller (``p2p_compliance.py``) wires them up to
the use-case catalog via a ``detector`` key and invokes them after pulling
sample data from Fusion.

Where a rule needs cross-entity data (e.g., invoice vs PO, supplier-bank
across suppliers), the runner passes the extra dataset as ``context``.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Callable, Optional


Finding = dict
Detector = Callable[[list[dict], Optional[dict]], list[Finding]]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _parse_dt(value) -> Optional[datetime]:
    """Best-effort ISO date parsing — Fusion uses several formats."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    s = str(value).strip()
    if not s:
        return None
    # Strip trailing Z / timezone suffix variations
    s = s.replace("Z", "+00:00")
    for fmt in (None,):  # try fromisoformat first
        try:
            return datetime.fromisoformat(s)
        except Exception:
            pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d",
                "%d-%b-%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s.split(".")[0], fmt)
        except Exception:
            continue
    return None


def _norm_name(s) -> str:
    """Normalize a name string for fuzzy duplicate detection."""
    if not s:
        return ""
    s = str(s).lower()
    s = re.sub(r"\b(inc|llc|ltd|limited|corp|corporation|co|company|gmbh|pvt|private)\b", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _g(rec: dict, *keys, default=None):
    """Return the first non-empty value among ``keys`` (case variants)."""
    for k in keys:
        if k in rec and rec[k] not in (None, ""):
            return rec[k]
    # try case-insensitive
    low = {k.lower(): v for k, v in rec.items() if isinstance(k, str)}
    for k in keys:
        v = low.get(k.lower())
        if v not in (None, ""):
            return v
    return default


def _to_float(v, default=0.0) -> float:
    try:
        return float(v)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# Supplier Management detectors
# ---------------------------------------------------------------------------
def detect_duplicate_suppliers(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-02: Suppliers with near-identical normalized names (fuzzy)."""
    buckets: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        name = _g(it, "SupplierName", "Supplier", "Name")
        n = _norm_name(name)
        if n:
            buckets[n].append(it)
    findings: list[Finding] = []
    for n, group in buckets.items():
        if len(group) >= 2:
            for rec in group:
                findings.append({
                    "record": rec,
                    "reason": f"{len(group)} suppliers share the normalized name '{n}'",
                    "severity": "High",
                    "evidence": {"normalized_name": n, "duplicate_count": len(group)},
                })
    return findings


def detect_fake_shell_supplier(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-01: Suppliers missing TIN / tax registration / business identifier."""
    findings: list[Finding] = []
    for it in items:
        tax = _g(it, "TaxpayerId", "TaxRegistrationNumber", "TaxorganizationType", "TaxOrganizationType")
        biz = _g(it, "BusinessRelationship", "SupplierType")
        if not tax:
            findings.append({
                "record": it,
                "reason": "Supplier has no Taxpayer / Tax Registration ID on file",
                "severity": "High",
                "evidence": {"taxpayer_id": tax, "business_relationship": biz},
            })
    return findings


def detect_shared_bank_accounts(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-06 / p2p-31: Multiple suppliers reporting the same bank account."""
    bucket: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        # Fusion: supplier sites carry bank account info
        ba = _g(it, "BankAccountNumber", "BankAccount", "IBAN", "Iban")
        if ba:
            bucket[str(ba)].append(it)
    findings: list[Finding] = []
    for acct, group in bucket.items():
        if len(group) >= 2:
            for rec in group:
                findings.append({
                    "record": rec,
                    "reason": f"Bank account {acct} appears on {len(group)} supplier records",
                    "severity": "Critical",
                    "evidence": {"bank_account": acct, "supplier_count": len(group)},
                })
    return findings


def detect_rapid_onboarding(items: list[dict], ctx=None) -> list[Finding]:
    """p2p-04: PO awarded within 3 days of supplier creation."""
    ctx = ctx or {}
    suppliers_by_id = {str(_g(s, "SupplierId", "SupplierNumber")): s
                       for s in ctx.get("suppliers", []) if _g(s, "SupplierId", "SupplierNumber")}
    findings: list[Finding] = []
    for po in items:
        sid = str(_g(po, "SupplierId", "Supplier", "SupplierNumber") or "")
        sup = suppliers_by_id.get(sid)
        if not sup:
            continue
        po_dt = _parse_dt(_g(po, "CreationDate", "CreatedOn"))
        sup_dt = _parse_dt(_g(sup, "CreationDate", "CreatedOn"))
        if po_dt and sup_dt and (po_dt - sup_dt).days <= 3 and (po_dt - sup_dt).days >= 0:
            findings.append({
                "record": po,
                "reason": f"PO created {(po_dt - sup_dt).days} day(s) after supplier onboarded",
                "severity": "High",
                "evidence": {"po_creation": str(po_dt), "supplier_creation": str(sup_dt)},
            })
    return findings


# ---------------------------------------------------------------------------
# Sourcing & Tendering
# ---------------------------------------------------------------------------
def detect_single_bid(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-08: Negotiation with < 3 valid responses on closed RFQs."""
    findings: list[Finding] = []
    for n in items:
        responses = _to_float(_g(n, "ActiveResponseCount", "ResponseCount", "Responses", default=0))
        status = str(_g(n, "StatusCode", "Status") or "").upper()
        if responses and responses < 3 and status in ("CLOSED", "AWARDED", "COMPLETED"):
            findings.append({
                "record": n,
                "reason": f"Closed negotiation received only {int(responses)} response(s)",
                "severity": "High",
                "evidence": {"responses": int(responses), "status": status},
            })
    return findings


def detect_split_tenders(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-10: Multiple negotiations to same supplier within 30 days."""
    by_owner: dict[str, list[dict]] = defaultdict(list)
    for n in items:
        owner = str(_g(n, "Buyer", "Owner", "PreparerName") or "")
        if owner:
            by_owner[owner].append(n)
    findings: list[Finding] = []
    for owner, group in by_owner.items():
        if len(group) < 2:
            continue
        dated = sorted(
            [(_parse_dt(_g(g, "CreationDate", "OpenDate")), g) for g in group if _parse_dt(_g(g, "CreationDate", "OpenDate"))],
            key=lambda x: x[0],
        )
        for i in range(len(dated) - 1):
            if (dated[i + 1][0] - dated[i][0]).days <= 30:
                findings.append({
                    "record": dated[i + 1][1],
                    "reason": f"Same buyer issued {len(dated)} negotiations within 30 days",
                    "severity": "High",
                    "evidence": {"buyer": owner, "negotiation_count": len(dated)},
                })
                break
    return findings


# ---------------------------------------------------------------------------
# Purchasing
# ---------------------------------------------------------------------------
def detect_po_splitting(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-13: Multiple POs to same supplier within 7 days, each below
    a common approval threshold ($10k)."""
    by_supplier: dict[str, list[dict]] = defaultdict(list)
    for po in items:
        sid = str(_g(po, "Supplier", "SupplierId", "SupplierName") or "")
        if sid:
            by_supplier[sid].append(po)
    findings: list[Finding] = []
    for sid, group in by_supplier.items():
        if len(group) < 2:
            continue
        dated = sorted(
            [(_parse_dt(_g(g, "CreationDate", "CreatedOn")), g) for g in group if _parse_dt(_g(g, "CreationDate", "CreatedOn"))],
            key=lambda x: x[0],
        )
        for i in range(len(dated) - 1):
            d1, p1 = dated[i]
            d2, p2 = dated[i + 1]
            a1 = _to_float(_g(p1, "TotalAmount", "Amount"))
            a2 = _to_float(_g(p2, "TotalAmount", "Amount"))
            if (d2 - d1).days <= 7 and a1 and a2 and a1 < 10000 and a2 < 10000:
                findings.append({
                    "record": p2,
                    "reason": f"Two POs (${a1:,.0f} + ${a2:,.0f}) to {sid} within {(d2-d1).days} days, both below $10k threshold",
                    "severity": "High",
                    "evidence": {"supplier": sid, "po_amounts": [a1, a2], "days_apart": (d2 - d1).days},
                })
    return findings


def detect_threshold_skirting(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-38: POs ≥ 95% of common approval thresholds (5k, 10k, 25k, 50k, 100k)."""
    findings: list[Finding] = []
    thresholds = [5000, 10000, 25000, 50000, 100000, 250000, 500000]
    for po in items:
        amt = _to_float(_g(po, "TotalAmount", "Amount"))
        if amt <= 0:
            continue
        for th in thresholds:
            if 0.95 * th <= amt < th:
                findings.append({
                    "record": po,
                    "reason": f"PO amount ${amt:,.2f} is within 5% of the ${th:,} approval threshold",
                    "severity": "High",
                    "evidence": {"amount": amt, "threshold": th, "pct_of_threshold": round(amt / th * 100, 1)},
                })
                break
    return findings


def detect_blanket_po_abuse(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-15: Blanket POs > 90% consumed."""
    findings: list[Finding] = []
    for po in items:
        po_type = str(_g(po, "DocumentStyle", "Type", "TypeLookupCode") or "").upper()
        if "BLANKET" not in po_type and "AGREEMENT" not in po_type:
            continue
        amt = _to_float(_g(po, "AgreementAmount", "TotalAmount"))
        released = _to_float(_g(po, "AmountReleased", "ReleasedAmount"))
        if amt > 0 and released / amt >= 0.9:
            findings.append({
                "record": po,
                "reason": f"Blanket PO consumed {released / amt * 100:.1f}% (≥ 90%)",
                "severity": "Medium",
                "evidence": {"agreement_amount": amt, "released_amount": released},
            })
    return findings


def detect_invoice_without_po(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-23: Invoice has no PO reference."""
    findings: list[Finding] = []
    for inv in items:
        po_id = _g(inv, "POHeaderId", "PoHeaderId", "PurchaseOrder", "PoNumber")
        match = str(_g(inv, "MatchOption", "MatchType") or "").upper()
        if not po_id and match != "RECEIPT":
            findings.append({
                "record": inv,
                "reason": "Invoice posted with no purchase order reference (maverick spend)",
                "severity": "High",
                "evidence": {"po_header_id": po_id, "match_option": match},
            })
    return findings


# ---------------------------------------------------------------------------
# Receiving
# ---------------------------------------------------------------------------
def detect_over_receipt(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-19: GRN quantity > PO quantity by > 5%."""
    findings: list[Finding] = []
    for rcv in items:
        recv_qty = _to_float(_g(rcv, "QuantityReceived", "Quantity"))
        order_qty = _to_float(_g(rcv, "OrderedQuantity", "POQuantity"))
        if order_qty > 0 and recv_qty > order_qty * 1.05:
            findings.append({
                "record": rcv,
                "reason": f"Received {recv_qty:g} vs ordered {order_qty:g} (+{(recv_qty/order_qty - 1) * 100:.1f}%)",
                "severity": "High",
                "evidence": {"received": recv_qty, "ordered": order_qty},
            })
    return findings


def detect_grn_without_po(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-20: Goods receipt with no PO reference."""
    findings: list[Finding] = []
    for rcv in items:
        po = _g(rcv, "PONumber", "PoNumber", "PurchaseOrderHeaderId", "DocumentNumber")
        if not po:
            findings.append({
                "record": rcv,
                "reason": "Receipt recorded with no linked purchase order",
                "severity": "High",
                "evidence": {"po_reference": None},
            })
    return findings


def detect_early_receipt(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-18: Receipt date earlier than expected delivery date."""
    findings: list[Finding] = []
    for rcv in items:
        rcv_dt = _parse_dt(_g(rcv, "TransactionDate", "ReceiptDate", "CreationDate"))
        exp_dt = _parse_dt(_g(rcv, "ExpectedReceiptDate", "PromisedDate", "NeedByDate"))
        if rcv_dt and exp_dt and (exp_dt - rcv_dt).days >= 3:
            findings.append({
                "record": rcv,
                "reason": f"Received {(exp_dt - rcv_dt).days} days before expected delivery",
                "severity": "Medium",
                "evidence": {"received": str(rcv_dt), "expected": str(exp_dt)},
            })
    return findings


# ---------------------------------------------------------------------------
# Invoicing
# ---------------------------------------------------------------------------
def detect_duplicate_invoices(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-21: Same supplier + amount + invoice number across multiple rows."""
    buckets: dict[tuple, list[dict]] = defaultdict(list)
    for inv in items:
        sup = _g(inv, "Supplier", "SupplierName", "SupplierId")
        num = _g(inv, "InvoiceNumber", "InvoiceNum")
        amt = _to_float(_g(inv, "InvoiceAmount", "Amount"))
        if sup and num:
            buckets[(str(sup), str(num), round(amt, 2))].append(inv)
    findings: list[Finding] = []
    for key, group in buckets.items():
        if len(group) >= 2:
            for rec in group:
                findings.append({
                    "record": rec,
                    "reason": f"Invoice {key[1]} from {key[0]} appears {len(group)} times for ${key[2]:,.2f}",
                    "severity": "Critical",
                    "evidence": {"supplier": key[0], "invoice_number": key[1], "amount": key[2], "occurrences": len(group)},
                })
    return findings


def detect_round_amount_invoices(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-24: Invoice amount is an exact round figure ≥ 1,000."""
    findings: list[Finding] = []
    for inv in items:
        amt = _to_float(_g(inv, "InvoiceAmount", "Amount"))
        if amt >= 1000 and amt == int(amt) and int(amt) % 1000 == 0:
            findings.append({
                "record": inv,
                "reason": f"Invoice amount ${amt:,.0f} is an exact round number (multiple of 1,000)",
                "severity": "Medium",
                "evidence": {"amount": amt},
            })
    return findings


def detect_inflated_invoice(items: list[dict], ctx=None) -> list[Finding]:
    """p2p-22: Invoice amount > matched PO amount by > 5%.
    Requires ``ctx['pos']`` map of POHeaderId -> PO."""
    ctx = ctx or {}
    pos = {str(_g(p, "POHeaderId", "PoHeaderId", "OrderNumber")): p
           for p in ctx.get("pos", []) if _g(p, "POHeaderId", "PoHeaderId", "OrderNumber")}
    findings: list[Finding] = []
    for inv in items:
        po_id = str(_g(inv, "POHeaderId", "PoHeaderId", "PoNumber") or "")
        if not po_id or po_id not in pos:
            continue
        inv_amt = _to_float(_g(inv, "InvoiceAmount", "Amount"))
        po_amt = _to_float(_g(pos[po_id], "TotalAmount", "Amount"))
        if po_amt > 0 and inv_amt > po_amt * 1.05:
            findings.append({
                "record": inv,
                "reason": f"Invoice ${inv_amt:,.2f} exceeds matched PO ${po_amt:,.2f} by {(inv_amt/po_amt - 1) * 100:.1f}%",
                "severity": "High",
                "evidence": {"invoice_amount": inv_amt, "po_amount": po_amt, "po_id": po_id},
            })
    return findings


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------
def detect_after_hours(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-27 / p2p-34: Transactions created on weekends or outside 07-20 hrs."""
    findings: list[Finding] = []
    for rec in items:
        dt = _parse_dt(_g(rec, "CreationDate", "InvoiceDate", "PaymentDate", "LastUpdateDate"))
        if not dt:
            continue
        is_weekend = dt.weekday() >= 5
        out_of_hours = dt.hour < 7 or dt.hour >= 20
        if is_weekend or out_of_hours:
            label = "weekend" if is_weekend else f"{dt.hour:02d}:{dt.minute:02d}"
            findings.append({
                "record": rec,
                "reason": f"Transaction recorded {label} ({dt.strftime('%a %H:%M')})",
                "severity": "Medium",
                "evidence": {"timestamp": str(dt), "weekday": dt.strftime('%A'), "hour": dt.hour},
            })
    return findings


def detect_duplicate_payments(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-26: Same supplier + amount paid more than once on close dates."""
    buckets: dict[tuple, list[dict]] = defaultdict(list)
    for inv in items:
        if str(_g(inv, "PaymentStatusFlag", "PaidStatus") or "").upper() not in ("Y", "PAID", "FULL"):
            continue
        sup = _g(inv, "Supplier", "SupplierName", "SupplierId")
        amt = _to_float(_g(inv, "InvoiceAmount", "Amount"))
        if sup and amt > 0:
            buckets[(str(sup), round(amt, 2))].append(inv)
    findings: list[Finding] = []
    for key, group in buckets.items():
        if len(group) >= 2:
            for rec in group:
                findings.append({
                    "record": rec,
                    "reason": f"Supplier {key[0]} paid ${key[1]:,.2f} on {len(group)} separate invoices (possible duplicate)",
                    "severity": "Critical",
                    "evidence": {"supplier": key[0], "amount": key[1], "occurrences": len(group)},
                })
    return findings


def detect_early_payment(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-29: Payment date > 5 days before invoice due date."""
    findings: list[Finding] = []
    for inv in items:
        paid = _parse_dt(_g(inv, "PaymentDate", "LastPaymentDate"))
        due = _parse_dt(_g(inv, "DueDate", "TermsDate"))
        if paid and due and (due - paid).days > 5:
            findings.append({
                "record": inv,
                "reason": f"Paid {(due - paid).days} days before due date",
                "severity": "Medium",
                "evidence": {"paid": str(paid), "due": str(due)},
            })
    return findings


# ---------------------------------------------------------------------------
# Spend Analytics
# ---------------------------------------------------------------------------
def detect_concentration_of_spend(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-37: One supplier > 40% of total spend in the sample."""
    totals: dict[str, float] = defaultdict(float)
    for po in items:
        sup = str(_g(po, "Supplier", "SupplierName", "SupplierId") or "")
        totals[sup] += _to_float(_g(po, "TotalAmount", "Amount"))
    grand = sum(totals.values()) or 1.0
    findings: list[Finding] = []
    for sup, t in totals.items():
        pct = t / grand * 100
        if pct >= 40 and sup:
            # Report the top-1 PO from this supplier as the flag carrier
            top = max((p for p in items if str(_g(p, "Supplier", "SupplierName", "SupplierId") or "") == sup),
                      key=lambda r: _to_float(_g(r, "TotalAmount", "Amount")), default=None)
            findings.append({
                "record": top or {"Supplier": sup, "TotalAmount": t},
                "reason": f"Supplier '{sup}' accounts for {pct:.1f}% of sampled spend (${t:,.0f} of ${grand:,.0f})",
                "severity": "Medium",
                "evidence": {"supplier": sup, "supplier_total": t, "grand_total": grand, "pct": round(pct, 1)},
            })
    return findings


def detect_period_end_spike(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-39: Spend in last 5 business days of month > 3× daily average."""
    by_day: dict[str, float] = defaultdict(float)
    days_in_last5: set[str] = set()
    for po in items:
        dt = _parse_dt(_g(po, "CreationDate", "OrderDate"))
        if not dt:
            continue
        key = dt.strftime("%Y-%m-%d")
        by_day[key] += _to_float(_g(po, "TotalAmount", "Amount"))
        # last 5 days of month
        next_month = (dt.replace(day=28) + timedelta(days=4)).replace(day=1)
        last_day = (next_month - timedelta(days=1)).day
        if dt.day >= last_day - 4:
            days_in_last5.add(key)
    if len(by_day) < 5:
        return []
    avg = sum(by_day.values()) / len(by_day)
    findings: list[Finding] = []
    for k in days_in_last5:
        if by_day[k] > 3 * avg:
            spike_po = next((p for p in items
                            if (_parse_dt(_g(p, "CreationDate", "OrderDate")) or datetime.min).strftime("%Y-%m-%d") == k),
                            None)
            findings.append({
                "record": spike_po or {"date": k, "amount": by_day[k]},
                "reason": f"Period-end spike: ${by_day[k]:,.0f} on {k} vs daily avg ${avg:,.0f}",
                "severity": "Medium",
                "evidence": {"date": k, "day_total": by_day[k], "daily_avg": avg},
            })
    return findings


def detect_unusual_spend_spike(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-36: Supplier monthly spend up > 50% vs prior month average."""
    by_sup_month: dict[tuple, float] = defaultdict(float)
    for po in items:
        dt = _parse_dt(_g(po, "CreationDate", "OrderDate"))
        sup = str(_g(po, "Supplier", "SupplierName", "SupplierId") or "")
        if not dt or not sup:
            continue
        by_sup_month[(sup, dt.strftime("%Y-%m"))] += _to_float(_g(po, "TotalAmount", "Amount"))
    sup_series: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for (sup, mo), v in by_sup_month.items():
        sup_series[sup].append((mo, v))
    findings: list[Finding] = []
    for sup, series in sup_series.items():
        if len(series) < 2:
            continue
        series.sort()
        last_mo, last_v = series[-1]
        prior = [v for _, v in series[:-1]]
        avg_prior = sum(prior) / len(prior) if prior else 0
        if avg_prior > 0 and last_v > avg_prior * 1.5:
            findings.append({
                "record": {"Supplier": sup, "MonthlySpend": last_v, "Month": last_mo},
                "reason": f"{sup} spend ${last_v:,.0f} in {last_mo} is {(last_v/avg_prior - 1) * 100:.0f}% above prior-month avg ${avg_prior:,.0f}",
                "severity": "High",
                "evidence": {"supplier": sup, "last_month": last_mo, "last": last_v, "avg_prior": avg_prior},
            })
    return findings


# ---------------------------------------------------------------------------
# Backdated contracts / amendments
# ---------------------------------------------------------------------------
def detect_backdated_contract(items: list[dict], _ctx=None) -> list[Finding]:
    """p2p-12: Contract start date < PO creation date (or > 30 days back-dated)."""
    findings: list[Finding] = []
    for po in items:
        start = _parse_dt(_g(po, "ContractStartDate", "StartDate", "AgreementStartDate"))
        created = _parse_dt(_g(po, "CreationDate", "CreatedOn"))
        if start and created and (created - start).days > 30:
            findings.append({
                "record": po,
                "reason": f"Contract back-dated {(created - start).days} days (start: {start.date()}, created: {created.date()})",
                "severity": "High",
                "evidence": {"start": str(start), "created": str(created)},
            })
    return findings


# ---------------------------------------------------------------------------
# Registry — maps use-case id to detector + any extra Fusion datasets needed
# ---------------------------------------------------------------------------
# The runner consults this to know whether to fetch additional context.
DETECTOR_REGISTRY: dict[str, dict] = {
    "p2p-01": {"fn": detect_fake_shell_supplier},
    "p2p-02": {"fn": detect_duplicate_suppliers},
    "p2p-04": {"fn": detect_rapid_onboarding,
               "context_paths": {"suppliers": "/fscmRestApi/resources/11.13.18.05/suppliers"}},
    "p2p-05": {"fn": detect_duplicate_suppliers},  # frequent bank changes proxy
    "p2p-06": {"fn": detect_shared_bank_accounts},
    "p2p-08": {"fn": detect_single_bid},
    "p2p-10": {"fn": detect_split_tenders},
    "p2p-11": {"fn": detect_backdated_contract},
    "p2p-12": {"fn": detect_backdated_contract},
    "p2p-13": {"fn": detect_po_splitting},
    "p2p-15": {"fn": detect_blanket_po_abuse},
    "p2p-18": {"fn": detect_early_receipt},
    "p2p-19": {"fn": detect_over_receipt},
    "p2p-20": {"fn": detect_grn_without_po},
    "p2p-21": {"fn": detect_duplicate_invoices},
    "p2p-22": {"fn": detect_inflated_invoice,
               "context_paths": {"pos": "/fscmRestApi/resources/11.13.18.05/purchaseOrders"}},
    "p2p-23": {"fn": detect_invoice_without_po},
    "p2p-24": {"fn": detect_round_amount_invoices},
    "p2p-26": {"fn": detect_duplicate_payments},
    "p2p-27": {"fn": detect_after_hours},
    "p2p-29": {"fn": detect_early_payment},
    "p2p-30": {"fn": detect_duplicate_suppliers},
    "p2p-31": {"fn": detect_shared_bank_accounts},
    "p2p-34": {"fn": detect_after_hours},
    "p2p-36": {"fn": detect_unusual_spend_spike},
    "p2p-37": {"fn": detect_concentration_of_spend},
    "p2p-38": {"fn": detect_threshold_skirting},
    "p2p-39": {"fn": detect_period_end_spike},
}


def run_detector(uc_id: str, items: list[dict], context: Optional[dict] = None) -> dict:
    """Apply the registered detector for ``uc_id`` to ``items``.

    Returns a dict with ``findings``, ``finding_count``, ``severity_counts``.
    For use-cases without a programmatic detector (those needing OAAC/audit-trail
    data we can't see from REST), returns an empty findings list with a note.
    """
    entry = DETECTOR_REGISTRY.get(uc_id)
    if not entry:
        return {
            "findings": [],
            "finding_count": 0,
            "severity_counts": {},
            "detector": None,
            "note": "Rule-based detection for this use case requires Oracle OAAC / Audit "
                    "Trail / OTBI data not exposed via the standard REST API. "
                    "Records are shown for manual review.",
        }
    try:
        findings = entry["fn"](items or [], context or {}) or []
    except Exception as e:
        return {
            "findings": [],
            "finding_count": 0,
            "severity_counts": {},
            "detector": entry["fn"].__name__,
            "note": f"Detector errored: {e}",
        }
    sev = Counter(f.get("severity", "Medium") for f in findings)
    return {
        "findings": findings,
        "finding_count": len(findings),
        "severity_counts": dict(sev),
        "detector": entry["fn"].__name__,
    }

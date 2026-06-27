"""Procure-to-Pay Compliance Agent — 39 AI-powered fraud / anomaly use cases
covering the full P2P process on Oracle Fusion.

The catalog is shipped as data (``USE_CASES``) so the frontend renders it
without touching the backend until the user clicks ``Run``. When the user
runs a use case we call the relevant Fusion REST endpoint via the existing
``user_oracle_profile`` credentials (same as the ERP agent layer) and then
apply a deterministic rule-based detector (see ``p2p_detectors.py``) that
flags the offending records and explains why.
"""
import base64
import hashlib
import logging
from typing import Optional

import httpx
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException

from p2p_detectors import DETECTOR_REGISTRY, run_detector

log = logging.getLogger("treasury.p2p")

# ---------------------------------------------------------------------------
# Static catalog — 39 use cases across 8 domains
# ---------------------------------------------------------------------------
# Each entry: id, domain, name, description, risk, feasibility, fusion_module,
# fusion_path (REST endpoint to fetch a sample of relevant data), fusion_query
# (q= filter to bias the sample toward the anomaly we care about), priority.
USE_CASES: list[dict] = [
    # ---- Supplier Management ------------------------------------------------
    {"id": "p2p-01", "domain": "Supplier Management", "name": "Fake / Shell Supplier Detection",
     "description": "Non-existent or fictitious supplier created to divert payments.",
     "trigger": "New supplier + first payment within 7 days; missing TIN/license.",
     "risk": "High", "priority": "P1", "feasibility": "Partial",
     "fusion_module": "Supplier Registration, OTBI Supplier Reports",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/suppliers",
     "fusion_query": "SupplierType='Supplier'"},
    {"id": "p2p-02", "domain": "Supplier Management", "name": "Duplicate Supplier Records",
     "description": "Same supplier onboarded multiple times with slight name/address variation.",
     "trigger": "Similar name, same bank account, same phone across supplier records.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Supplier Hub Duplicate Alerts, OTBI",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/suppliers",
     "fusion_query": ""},
    {"id": "p2p-03", "domain": "Supplier Management", "name": "Conflict of Interest Supplier",
     "description": "Supplier linked to employee (family, personal business, etc.).",
     "trigger": "Supplier director name matches HR employee master data.",
     "risk": "Critical", "priority": "P1", "feasibility": "Partial",
     "fusion_module": "OTBI cross-reference HR & Supplier data",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/suppliers",
     "fusion_query": ""},
    {"id": "p2p-04", "domain": "Supplier Management", "name": "Rapid Supplier Onboarding + Award",
     "description": "New supplier created and immediately awarded high-value contract.",
     "trigger": "Supplier creation-to-PO time < 3 days with value > threshold.",
     "risk": "High", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Procurement Notifications / BPM Alerts",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-05", "domain": "Supplier Management", "name": "Frequent Bank Detail Changes",
     "description": "Supplier bank account changed multiple times before large payments.",
     "trigger": "> 2 bank detail changes in 30 days or change < 48hrs before payment run.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Supplier Profile Change Alerts, Payables Controls",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/suppliers",
     "fusion_query": ""},
    {"id": "p2p-06", "domain": "Supplier Management", "name": "Shared Bank Accounts Across Suppliers",
     "description": "Multiple distinct suppliers sharing the same bank account number.",
     "trigger": "Same IBAN / account number linked to 2+ supplier records.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "OTBI Bank Account Analysis Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/suppliers",
     "fusion_query": ""},

    # ---- Sourcing & Tendering ----------------------------------------------
    {"id": "p2p-07", "domain": "Sourcing & Tendering", "name": "Bid Rigging / Collusion Detection",
     "description": "Suppliers collude to manipulate tender outcomes (rotating winners, identical bids).",
     "trigger": "Same IP address, phone, or address across multiple bidders.",
     "risk": "Critical", "priority": "P1", "feasibility": "Partial",
     "fusion_module": "Sourcing Negotiation OTBI Reports",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/negotiations",
     "fusion_query": ""},
    {"id": "p2p-08", "domain": "Sourcing & Tendering", "name": "Single Bid / No Competition",
     "description": "Contract awarded with only one bid when policy requires multiple quotes.",
     "trigger": "RFQ closed with < 3 valid responses on contracts > threshold.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Sourcing Negotiation Alerts, OTBI",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/negotiations",
     "fusion_query": ""},
    {"id": "p2p-09", "domain": "Sourcing & Tendering", "name": "Tailored Specifications",
     "description": "Requirements crafted to exclude competition and favour specific supplier.",
     "trigger": "Spec changes made by same person who manages winning supplier relationship.",
     "risk": "High", "priority": "P2", "feasibility": "Partial",
     "fusion_module": "OTBI Sourcing + Supplier Relationship cross-report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/negotiations",
     "fusion_query": ""},
    {"id": "p2p-10", "domain": "Sourcing & Tendering", "name": "Split Tenders",
     "description": "Large procurement artificially split into smaller tenders to avoid approval thresholds.",
     "trigger": "Multiple RFQs to same supplier within 30 days with combined value > limit.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Sourcing OTBI, Procurement Controls",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/negotiations",
     "fusion_query": ""},

    # ---- Contracting --------------------------------------------------------
    {"id": "p2p-11", "domain": "Contracting", "name": "Unusual Contract Amendments",
     "description": "Frequent or last-minute contract value/scope changes without justification.",
     "trigger": "> 2 amendments in 60 days or amendment > 20% of original value.",
     "risk": "High", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Contract Management Alerts, OTBI",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-12", "domain": "Contracting", "name": "Backdated Contracts",
     "description": "Contract created/signed after work or spend has already occurred.",
     "trigger": "Contract start date < PO creation date or < goods receipt date.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Contract Management Validation Rules",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},

    # ---- Purchasing ---------------------------------------------------------
    {"id": "p2p-13", "domain": "Purchasing", "name": "PO Splitting",
     "description": "Single large purchase broken into multiple POs to bypass approval limits.",
     "trigger": "Multiple POs to same supplier within 7 days, each below approval threshold.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Approval Limits Configuration, OTBI Spend Reports",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-14", "domain": "Purchasing", "name": "Unauthorized PO Creation",
     "description": "PO raised by user outside their authorized role or spend limit.",
     "trigger": "User creates PO beyond their approval delegation limit.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Purchasing Approval Delegation, SOD Controls",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-15", "domain": "Purchasing", "name": "Blanket PO Abuse",
     "description": "Blanket POs used beyond intended scope, enabling uncontrolled spending.",
     "trigger": "Blanket PO > 90% consumed or release frequency anomaly.",
     "risk": "Medium", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Blanket PO Tolerance Alerts, OTBI",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-16", "domain": "Purchasing", "name": "Manual PO Bypass",
     "description": "Payments or GRN processed without a valid corresponding PO.",
     "trigger": "Invoice matched to no PO; or PO created after GRN date.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "3-Way Match Controls, Payables OTBI",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},

    # ---- Receiving ----------------------------------------------------------
    {"id": "p2p-17", "domain": "Receiving", "name": "False Goods Receipt (GRN)",
     "description": "Goods recorded as received when never physically delivered.",
     "trigger": "GRN raised without delivery evidence; GRN user = PO creator.",
     "risk": "Critical", "priority": "P1", "feasibility": "Partial",
     "fusion_module": "Receiving OTBI, SOD Alerts",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/receivingReceiptRequests",
     "fusion_query": ""},
    {"id": "p2p-18", "domain": "Receiving", "name": "Early Receipt Confirmation",
     "description": "Goods marked received before actual delivery to accelerate payment.",
     "trigger": "GRN date < expected delivery window from PO lead time.",
     "risk": "High", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Receipt Date Validation, Receiving Workflow",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/receivingReceiptRequests",
     "fusion_query": ""},
    {"id": "p2p-19", "domain": "Receiving", "name": "Over-Receipt",
     "description": "Quantity received recorded above PO quantity without amendment.",
     "trigger": "GRN quantity > PO quantity by more than tolerance %.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Receipt Tolerance Controls in Fusion",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/receivingReceiptRequests",
     "fusion_query": ""},
    {"id": "p2p-20", "domain": "Receiving", "name": "GRN Without PO",
     "description": "Goods receipt recorded with no valid linked purchase order.",
     "trigger": "GRN with no PO reference or unmatched PO number.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Receiving Exceptions OTBI, Payables Controls",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/receivingReceiptRequests",
     "fusion_query": ""},

    # ---- Invoicing ----------------------------------------------------------
    {"id": "p2p-21", "domain": "Invoicing", "name": "Duplicate Invoice Detection",
     "description": "Same invoice submitted multiple times with slight variations.",
     "trigger": "Invoice number, amount and supplier match within tolerance across submissions.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Payables Duplicate Invoice Detection",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-22", "domain": "Invoicing", "name": "Inflated Invoice Amounts",
     "description": "Invoice amounts exceed agreed PO or contract value.",
     "trigger": "Invoice amount > PO amount or GRN value by > tolerance %.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Invoice Tolerance Controls, 3-Way Match",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-23", "domain": "Invoicing", "name": "Invoice Without PO",
     "description": "Invoice processed and paid with no valid PO reference (maverick spend).",
     "trigger": "Invoice submitted without PO number or unmatched after 3-way match.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Payables Holds, OTBI Invoice Exception Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-24", "domain": "Invoicing", "name": "Round Amount Invoices",
     "description": "Invoices with suspiciously round numbers indicating possible fabrication.",
     "trigger": "Invoice amounts in exact round numbers (1,000 / 10,000 / 50,000).",
     "risk": "Medium", "priority": "P2", "feasibility": "Partial",
     "fusion_module": "OTBI Invoice Analysis Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},

    # ---- Payments -----------------------------------------------------------
    {"id": "p2p-25", "domain": "Payments", "name": "Payment to Wrong Bank Account",
     "description": "Supplier bank details fraudulently changed to divert payment.",
     "trigger": "Bank detail changed within 48hrs of payment run.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Payables Bank Account Change Alerts",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-26", "domain": "Payments", "name": "Duplicate Payments",
     "description": "Same invoice paid multiple times due to control failure or fraud.",
     "trigger": "Same supplier + amount + invoice ref paid more than once.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Payables Duplicate Payment Controls",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-27", "domain": "Payments", "name": "Unusual Payment Timing",
     "description": "Payments processed outside normal business cycles (weekends/holidays).",
     "trigger": "Payment batch submitted at weekends, holidays, or outside business hours.",
     "risk": "High", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Payables Payment Schedule, OTBI Payment Timing Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-28", "domain": "Payments", "name": "Manual Payment Override",
     "description": "Payments executed by bypassing automated controls and standard approvals.",
     "trigger": "Manual payment without workflow approval or bypassing standard batch.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Manual Payment Approval Workflow, SOD Controls",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-29", "domain": "Payments", "name": "Early Payment Outside Terms",
     "description": "Payments released before due date, potentially linked to kickbacks.",
     "trigger": "Payment date > 5 days before invoice due date.",
     "risk": "Medium", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Payment Terms Controls, OTBI Early Payment Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},

    # ---- Master Data --------------------------------------------------------
    {"id": "p2p-30", "domain": "Master Data", "name": "Frequent Bank Account Changes (Master)",
     "description": "Repeated updates to supplier bank details flagging potential fraud.",
     "trigger": "> 2 bank detail changes in 30-day window on a single supplier.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Supplier Profile Change Workflow Alerts",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/suppliers",
     "fusion_query": ""},
    {"id": "p2p-31", "domain": "Master Data", "name": "Shared Bank Accounts Across Suppliers (Master)",
     "description": "Multiple suppliers linked to same bank account - possible shell or collusion.",
     "trigger": "Same bank account number linked to 2+ active supplier records.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "OTBI Supplier Bank Account Duplication Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/suppliers",
     "fusion_query": ""},

    # ---- User Behavior ------------------------------------------------------
    {"id": "p2p-32", "domain": "User Behavior", "name": "Segregation of Duties (SOD) Conflict",
     "description": "Same user performs incompatible roles (e.g., create supplier + approve payment).",
     "trigger": "User who created supplier also approved PO and/or processed payment.",
     "risk": "Critical", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Oracle Advanced Access Controls (OAAC) / SOD Policies",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-33", "domain": "User Behavior", "name": "Excessive Access Rights",
     "description": "Users with broader system access than their role requires.",
     "trigger": "User holds roles spanning Create / Approve / Pay within same module.",
     "risk": "High", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Access Certification Reports, OAAC Role Analysis",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-34", "domain": "User Behavior", "name": "After-Hours Transactions",
     "description": "Transactions executed at unusual times to avoid monitoring.",
     "trigger": "PO creation, invoice approval or payment outside 07:00-20:00 local time.",
     "risk": "Medium", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Audit Trail Reports, OTBI Transaction Timing Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},
    {"id": "p2p-35", "domain": "User Behavior", "name": "Fast / Auto-Approvals",
     "description": "Approvals completed in seconds suggesting bypassed review.",
     "trigger": "Approval turnaround < 30 seconds on high-value transactions.",
     "risk": "High", "priority": "P2", "feasibility": "Partial",
     "fusion_module": "Approval History OTBI Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/invoices",
     "fusion_query": ""},

    # ---- Spend Analytics ----------------------------------------------------
    {"id": "p2p-36", "domain": "Spend Analytics", "name": "Unusual Spend Spike",
     "description": "Sudden unexplained increase in spend with a specific supplier.",
     "trigger": "Spend with supplier up > 50% vs prior period without corresponding business event.",
     "risk": "High", "priority": "P1", "feasibility": "Partial",
     "fusion_module": "Spend Analytics Cloud, OTBI Spend Reports",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-37", "domain": "Spend Analytics", "name": "Concentration of Spend",
     "description": "Excessive share of total spend directed to a single supplier.",
     "trigger": "Single supplier > 40% of category spend or > 30% of total spend.",
     "risk": "Medium", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Spend Analytics Cloud Concentration Reports, OTBI",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-38", "domain": "Spend Analytics", "name": "Threshold Skirting",
     "description": "Repeated transactions just below approval thresholds to avoid scrutiny.",
     "trigger": "≥ 3 transactions in 30 days to same supplier each within 5% of approval limit.",
     "risk": "High", "priority": "P1", "feasibility": "Yes",
     "fusion_module": "Procurement Approval Controls, OTBI Spend Pattern Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
    {"id": "p2p-39", "domain": "Spend Analytics", "name": "Period-End Spend Spike",
     "description": "Abnormal spike in spend at month/quarter/year end to exhaust budgets.",
     "trigger": "Spend in last 5 business days of period > 3× daily average.",
     "risk": "Medium", "priority": "P2", "feasibility": "Yes",
     "fusion_module": "Budgetary Control Alerts, OTBI Period-End Spend Report",
     "fusion_path": "/fscmRestApi/resources/11.13.18.05/purchaseOrders",
     "fusion_query": ""},
]

DOMAIN_ORDER = ["Supplier Management", "Sourcing & Tendering", "Contracting",
                "Purchasing", "Receiving", "Invoicing", "Payments",
                "Master Data", "User Behavior", "Spend Analytics"]


def register(api: APIRouter, db, get_current_user, *,
             jwt_secret: str,
             oracle_base: str = "", oracle_user: str = "", oracle_pass: str = "") -> None:
    """Wire up P2P compliance routes. ``jwt_secret`` reuses the same key used
    by ``erp_agents.py`` so Oracle credentials encrypted there can be
    decrypted here without any new schema. ``oracle_base/user/pass`` are
    server-wide env fallbacks used when a user hasn't saved a profile."""
    fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(jwt_secret.encode()).digest()))

    def decrypt_token(token: str) -> str:
        if not token:
            return ""
        try:
            return fernet.decrypt(token.encode()).decode()
        except Exception:
            return ""

    @api.get("/p2p-compliance/catalog")
    async def catalog(user: dict = Depends(get_current_user)):
        # Mark which use cases have a programmatic detector so the UI can
        # surface "AI rule" badges.
        ucs = []
        for uc in USE_CASES:
            ucs.append({**uc, "has_detector": uc["id"] in DETECTOR_REGISTRY})
        return {"domains": DOMAIN_ORDER, "use_cases": ucs}

    async def _fetch(client: httpx.AsyncClient, base: str, path: str,
                     username: str, password: str, q: str = "", limit: int = 50):
        params = {"limit": limit, "onlyData": "true"}
        if q:
            params["q"] = q
        r = await client.get(base + path, params=params, auth=(username, password))
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        items = data.get("items", []) if isinstance(data, dict) else []
        return r.status_code, items

    @api.post("/p2p-compliance/{uc_id}/run")
    async def run_use_case(uc_id: str, user: dict = Depends(get_current_user)):
        """Pull a sample of relevant Oracle Fusion records, then apply the
        rule-based anomaly detector for this use case and return both the
        flagged findings and the raw sample for traceability."""
        uc = next((u for u in USE_CASES if u["id"] == uc_id), None)
        if not uc:
            raise HTTPException(404, "Unknown use case")
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}, {"_id": 0}) or {}
        base = (profile.get("oracle_base_url") or oracle_base or "").rstrip("/")
        username = profile.get("oracle_username") or oracle_user or ""
        password = decrypt_token(profile.get("oracle_password", "")) or oracle_pass or ""
        if not base or not username or not password:
            raise HTTPException(
                400,
                "Oracle profile not configured. Visit Settings → Oracle Profile.",
            )
        registry_entry = DETECTOR_REGISTRY.get(uc_id, {}) or {}
        context_paths: dict = registry_entry.get("context_paths", {}) or {}
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                status, items = await _fetch(
                    client, base, uc["fusion_path"], username, password,
                    q=uc.get("fusion_query", ""), limit=100,
                )
                context: dict = {}
                context_status: dict = {}
                for key, path in context_paths.items():
                    try:
                        cst, citems = await _fetch(client, base, path, username, password, limit=100)
                        context[key] = citems
                        context_status[key] = cst
                    except Exception as ce:
                        context_status[key] = f"error: {ce}"
                        context[key] = []
            detection = run_detector(uc_id, items, context)
            return {
                "use_case": uc,
                "oracle_status": status,
                "fetched": len(items),
                "items": items[:25],
                "fusion_url": base + uc["fusion_path"],
                "context_status": context_status,
                **detection,
            }
        except HTTPException:
            raise
        except Exception as e:
            log.warning("p2p run failed (uc=%s): %s", uc_id, e)
            raise HTTPException(502, f"Couldn't reach Oracle: {e}")

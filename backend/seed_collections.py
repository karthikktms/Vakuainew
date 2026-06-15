"""Vakuai-native collection bootstrap.

For every ERP agent in ``AGENT_MAP`` and every Telecom Solution dashboard, we
materialize a dedicated MongoDB collection so it shows up in the Vakuai
Database Explorer with a visible schema. Each collection gets a single
demo row (``_demo: True``) tagged with ``tenant_id="co:vakuai"`` so the
schema panel can sample real fields right after the first deploy.

Real agent runs (via ``_execute_with_payload``) append additional documents to
the same collection alongside the existing aggregated ``erp_records`` log.
"""
from datetime import datetime, timezone
from typing import Any

# Each entry: (collection_name, label, group, sample_doc).
# Sample fields mirror what a real Oracle response payload would carry so the
# schema panel teaches the user what to expect.

TELECOM_COLLECTIONS = [
    ("telecom_finance_bss", "Telecom · Finance × BSS", "Telecom Solution", {
        "kpi": "AR Aging > 60d",
        "period": "Apr-26",
        "amount_usd": 1_240_000,
        "subscribers_impacted": 18_300,
        "service_line": "Postpaid Mobile",
    }),
    ("telecom_revenue_assurance", "Telecom · Revenue Assurance", "Telecom Solution", {
        "leak_type": "Roaming TAP under-billing",
        "period": "Apr-26",
        "amount_usd": 412_500,
        "root_cause": "Late TAP file from partner",
        "status": "Open",
    }),
    ("telecom_spectrum", "Telecom · Spectrum", "Telecom Solution", {
        "band": "n78 (3.5 GHz)",
        "region": "APAC-NORTH",
        "license_expiry": "2032-12-31",
        "utilisation_pct": 72.4,
        "site_count": 318,
    }),
    ("telecom_5g_slicing", "Telecom · 5G Slicing", "Telecom Solution", {
        "slice_id": "eMBB-CONSUMER-01",
        "slice_type": "eMBB",
        "sla_latency_ms": 18,
        "sla_uptime_pct": 99.95,
        "active_subscribers": 412_000,
    }),
]


def _agent_collection_name(agent_key: str) -> str:
    """``invoice-create`` -> ``agent_invoice_create``. Used everywhere.

    Public so the per-agent persistence call in ``_execute_with_payload`` uses
    the exact same naming scheme as the seeder."""
    return "agent_" + agent_key.replace("-", "_")


def _label_for_agent(agent_key: str, cfg: dict) -> str:
    return cfg.get("name") or agent_key.replace("-", " ").title()


def _group_for_agent(cfg: dict) -> str:
    if cfg.get("category") == "finance_efficiency":
        return "Finance Efficiency"
    return "ERP Agents"


def _sample_payload_for(agent_key: str, cfg: dict) -> dict:
    """Return a representative ``parsed_payload`` for the agent so the seed row
    teaches the user which fields to expect. We deliberately keep these short
    — the explorer's schema chip strip is the audience, not full SOX docs."""
    base: dict[str, Any] = {"method": cfg.get("method"), "path": cfg.get("path")}
    samples: dict[str, dict] = {
        "invoice-create":      {"InvoiceNumber": "DEMO-001", "Supplier": "ACME Corp", "InvoiceAmount": 12_500, "InvoiceCurrency": "USD", "InvoiceDate": "2026-04-01"},
        "supplier-create":     {"Supplier": "DEMO Vendor Inc", "SupplierType": "Supplier", "TaxpayerCountry": "US"},
        "invoice-ageing":      {"q": "PaidStatus='N' AND InvoiceDate < '2026-01-01'", "limit": 50},
        "supplier-ageing":     {"q": "Supplier LIKE '%'", "limit": 25},
        "journal-create":      {"JournalSourceName": "Manual", "LedgerName": "Vision Operations (USA)", "JournalBatch": "DEMO-BATCH-001"},
        "receipt-create":      {"ReceiptNumber": "RCP-DEMO-1", "ReceiptAmount": 5_000, "Currency": "USD", "CustomerName": "Demo Corp"},
        "customer-create":     {"OrganizationName": "Demo Customer Inc", "AccountTypeCode": "EXTERNAL"},
        "get-hr":              {"q": "AssignmentStatusType=ACTIVE", "limit": 25},
        "create-hr":           {"FirstName": "Demo", "LastName": "Worker", "WorkerType": "E"},
        "purchase-req-create": {"RequisitioningBUName": "Vision Operations", "lines": 2},
        "purchase-order-create": {"ProcurementBU": "Vision Operations", "Supplier": "ACME Corp", "Currency": "USD"},
        "rfp-create":          {"NegotiationStyle": "RFP", "Title": "Demo RFP", "OpenDate": "2026-04-01"},
        "bank-transfer":       {"SourceBankAccountName": "Corporate USD", "TransferAmount": 100_000, "TransferCurrencyCode": "USD"},
        "bank-balance":        {"q": "BankAccountName='Corporate USD'", "limit": 10},
        "asset-addition":      {"TransactionTypeCode": "ADDITION", "BookTypeCode": "US CORP", "Cost": 25_000, "CurrencyCode": "USD"},
        "asset-transfer":      {"TransactionTypeCode": "TRANSFER", "AssetNumber": "FA-DEMO-1"},
        "asset-reconcile":     {"TransactionTypeCode": "UNIT ADJUSTMENT", "AssetNumber": "FA-DEMO-1"},
        "sales-order-booking": {"SourceTransactionNumber": "SO-DEMO-1", "BuyingPartyName": "Demo Customer Inc"},
        "finance-account-overview": {"q": "LedgerName='Vision Operations (USA)' AND AccountingPeriodName='Apr-26'", "limit": 200},
        "finance-anomaly":     {"q": "AccountedDR > 100000", "limit": 100},
        "finance-variance":    {"q": "AccountingPeriodName IN ('Mar-26','Apr-26')", "limit": 500},
        "finance-future-insight": {"q": "AccountSegmentValue LIKE '4%'", "limit": 500},
        "finance-narrative":   {"q": "Status='Posted'", "limit": 100, "recipient_email": "cfo@example.com"},
        "finance-monthend":    {"q": "LedgerName='Vision Operations (USA)' AND PeriodName='Apr-26'", "limit": 50},
    }
    base.update(samples.get(agent_key, {}))
    return base


async def seed_vakuai_collections(db, agent_map: dict, iso, now_utc) -> dict:
    """Idempotently create per-agent + telecom collections with one demo row.

    Skips collections that already have a non-demo row to avoid clobbering
    real data on subsequent restarts. Returns a summary for logging.
    """
    created, skipped = [], []
    ts = iso(now_utc())

    # Per-agent collections (one per AGENT_MAP key).
    for agent_key, cfg in agent_map.items():
        name = _agent_collection_name(agent_key)
        # Has any real (non-demo) data? Then leave it alone.
        real = await db[name].count_documents({"_demo": {"$ne": True}})
        if real > 0:
            skipped.append(name)
            continue
        # Has a demo row already? Skip too — we only want to seed empty collections.
        demo = await db[name].count_documents({"_demo": True})
        if demo > 0:
            skipped.append(name)
            continue
        await db[name].insert_one({
            "_demo": True,
            "tenant_id": "co:vakuai",
            "agent_key": agent_key,
            "agent_name": _label_for_agent(agent_key, cfg),
            "category": cfg.get("category", "core"),
            "method": cfg.get("method"),
            "path": cfg.get("path"),
            "parsed_payload": _sample_payload_for(agent_key, cfg),
            "oracle_status": None,
            "oracle_record_id": "",
            "summary": "Seed row — replace by running this agent at least once.",
            "source": "seed",
            "created_at": ts,
            "created_by": "system",
        })
        created.append(name)

    # Telecom dashboards (one collection per AI Insights sub-page).
    for name, label, group, sample in TELECOM_COLLECTIONS:
        real = await db[name].count_documents({"_demo": {"$ne": True}})
        if real > 0:
            skipped.append(name)
            continue
        demo = await db[name].count_documents({"_demo": True})
        if demo > 0:
            skipped.append(name)
            continue
        doc = {"_demo": True, "tenant_id": "co:vakuai", "dashboard": label,
                "group": group, "created_at": ts, **sample}
        await db[name].insert_one(doc)
        created.append(name)

    return {"created": created, "skipped": skipped}


def agent_collection_metadata(agent_map: dict) -> dict[str, dict]:
    """Return a mapping ``collection_name -> {group, label}`` for every
    seeded collection. Consumed by ``vakuai_db.COLLECTION_META`` so the
    explorer renders friendly names and the correct sidebar group."""
    out: dict[str, dict] = {}
    for agent_key, cfg in agent_map.items():
        out[_agent_collection_name(agent_key)] = {
            "group": _group_for_agent(cfg),
            "label": _label_for_agent(agent_key, cfg),
        }
    for name, label, group, _ in TELECOM_COLLECTIONS:
        out[name] = {"group": group, "label": label}
    return out

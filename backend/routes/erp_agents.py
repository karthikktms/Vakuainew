"""ERP AI Agents — natural-language → Oracle Fusion REST adapter.

Endpoints:
- GET/POST  /api/erp-agents/defaults       (tenant-wide Oracle defaults)
- GET/POST  /api/erp-agents/my-profile     (per-user Oracle profile + creds)
- POST      /api/erp-agents/{agent_key}/run

Wired in via ``register(api, db, get_current_user, *, jwt_secret, emergent_key,
oracle_base, oracle_user, oracle_pass, new_id, iso, now_utc)``.
"""
import base64
import hashlib
import json as _json
import re as _re
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import httpx
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel


AGENT_MAP = {
    "invoice-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/invoices", "name": "Invoice Creation",
        "required": "InvoiceNumber, InvoiceCurrency (e.g. USD), InvoiceAmount, InvoiceDate (YYYY-MM-DD), Supplier, SupplierSite, BusinessUnit (e.g. 'Vision Operations'), InvoiceType ('Standard'). Include invoiceLines array each with LineNumber, LineAmount, LineType ('Item' or 'Miscellaneous'), DistributionCombination."},
    "supplier-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/suppliers", "name": "Supplier Creation",
        "required": "Supplier (name), SupplierType ('Supplier'), TaxOrganizationType ('Corporation'), BusinessRelationship ('SPEND_AUTHORIZED'), TaxpayerCountry. Include addresses array with Country, AddressLine1, City, State, PostalCode, AddressPurpose ('PURCHASING' or 'ORDERING'). Include sites array with SiteName, ProcurementBU (e.g. 'Vision Operations'), Procurement 'Y', Pay 'Y'."},
    "invoice-ageing": {"method": "GET", "path": "/fscmRestApi/resources/11.13.18.05/invoices", "name": "Invoice Ageing",
        "required": "Build an Oracle 'q' (query) param. Example output: {\"q\": \"PaidStatus='N' AND InvoiceDate < '2025-01-01'\", \"fields\": \"InvoiceNumber,Supplier,InvoiceAmount,InvoiceDate,DueDate,UnpaidAmount\", \"limit\": 50}."},
    "supplier-ageing": {"method": "GET", "path": "/fscmRestApi/resources/11.13.18.05/suppliers", "name": "Supplier Ageing",
        "required": "Build query for suppliers. Example: {\"q\": \"Supplier LIKE '%'\", \"fields\": \"Supplier,SupplierNumber,InactiveDate\", \"limit\": 25}."},
    "journal-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/journals", "name": "Journal Creation",
        "required": "JournalSourceName ('Manual'), JournalCategoryName ('Adjustment'), LedgerName (e.g. 'Vision Operations (USA)'), AccountingDate, JournalBatch (name), Description. Include journalLines array — each line MUST have AccountedCRX/DRX, EnteredCRX/DRX, Currency (e.g. USD), AccountCombination (e.g. '01-000-1110-0000-000'). Lines must balance (sum of debits = sum of credits)."},
    "receipt-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/receivablesStandardReceipts", "name": "Receipt Creation",
        "required": "ReceiptNumber, ReceiptDate (YYYY-MM-DD), ReceiptAmount, Currency (e.g. USD), CustomerName or CustomerAccountNumber, BusinessUnit (e.g. 'Vision Operations'), ReceiptMethod (e.g. 'Manual'), PaymentMethod ('CASH'). Optionally applications array to apply to specific invoices."},
    "customer-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/customers", "name": "Customer Creation",
        "required": "OrganizationName, OrganizationDFF empty, sites array with party site info (Country, AddressLine1, City, State, PostalCode), accounts array with AccountNumber (or auto), AccountTypeCode ('EXTERNAL'), AccountUsageCode ('BILL_TO_CUSTOMER'). Include profile activity classification."},
    "get-hr": {"method": "GET", "path": "/hcmRestApi/resources/11.13.18.05/workers", "name": "Get HR Data",
        "required": "Build query. Example: {\"q\": \"AssignmentStatusType=ACTIVE\", \"fields\": \"PersonNumber,DisplayName,BusinessUnit,Department,JobName\", \"limit\": 25}. For jobs use resource 'jobs'; for applications use 'recruitingJobApplications'."},
    "create-hr": {"method": "POST", "path": "/hcmRestApi/resources/11.13.18.05/workers", "name": "Create HR",
        "required": "PersonNumber (or null for auto), names array with LegalName 'Y', LastName, FirstName, LegalNameLanguage 'US'. Include addresses, workRelationships array with LegalEmployerName, WorkerType 'E', StartDate; assignments array with BusinessUnitName, DepartmentName, JobName, LocationName, AssignmentStatusType 'ACTIVE_PROCESS'."},
    "purchase-req-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/purchaseRequisitions", "name": "Purchase Requisition Creation",
        "required": "RequisitioningBUName (e.g. 'Vision Operations'), PreparerEmail or PreparerName, Description/Justification. Include 'lines' array — each line MUST have LineTypeCode ('Goods' or 'Services'), CategoryName, ItemDescription, Quantity, UOMCode (e.g. 'Ea'), Price, CurrencyCode (e.g. USD), RequestedDeliveryDate (YYYY-MM-DD), DestinationTypeCode ('EXPENSE'), DeliverToLocationCode, DestinationOrganizationCode."},
    "purchase-order-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/draftPurchaseOrders", "name": "Purchase Order Creation",
        "required": "ProcurementBU, RequisitioningBU, Supplier, SupplierSite, Currency (e.g. USD), Buyer. Include 'lines' array — each line MUST have LineType ('Goods'/'Services'), ItemDescription, CategoryName, Quantity, UOM, Price; with nested 'schedules' (ShipToLocation, RequestedDeliveryDate) and 'distributions' (DestinationType 'EXPENSE', PODistributionCcid or charge account)."},
    "rfp-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/supplierNegotiations", "name": "RFP Creation & Publish",
        "required": "ProcurementBUName, NegotiationStyle ('RFP'), NegotiationType, Title, OutcomeType ('Purchase Order'), Synopsis, OpenDate and CloseDate (YYYY-MM-DD). Include 'lines' array (LineType 'Goods', LineDescription, CategoryName, Quantity, UOM, optional TargetPrice) and 'suppliers' (invited supplier names). NOTE: publishing is a follow-up action ValidateAndPublishNegotiation on the created negotiation id; this agent creates/saves the draft RFP."},
    "bank-transfer": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/cashBankAccountTransfers", "name": "Bank Transfers",
        "required": "SourceBankAccountName (or SourceBankAccountNumber), DestinationBankAccountName (or DestinationBankAccountNumber), TransferAmount (number), TransferCurrencyCode (e.g. USD), TransferDate (YYYY-MM-DD), Description. Optionally SettlementPriority and PaymentReason."},
    "bank-balance": {"method": "GET", "path": "/fscmRestApi/resources/11.13.18.05/cashBankStatements", "name": "Bank Balance (Real-time)",
        "required": "Build query to fetch latest bank statement balances. Example: {\"q\": \"BankAccountName='Corporate USD'\", \"fields\": \"BankAccountName,StatementDate,OpeningBalance,ClosingBalance,Currency\", \"orderBy\": \"StatementDate:desc\", \"limit\": 10}. Use the bank account name/number the user mentions."},
    "asset-addition": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/fixedAssets", "name": "Fixed Asset Addition",
        "required": "TransactionTypeCode 'ADDITION', BookTypeCode (e.g. 'US CORP'), AssetCategory (Major-Minor, e.g. 'COMPUTER-PC'), Description, DatePlacedInService (YYYY-MM-DD), Cost (number), CurrencyCode. Include 'assetDistributions' array — each with Units, DepreciationExpenseAccount/DepreciationExpenseCcid, LocationCombination (e.g. 'US-CA-SAN JOSE'), and optionally EmployeeName/EmployeeNumber."},
    "asset-transfer": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/fixedAssets", "name": "Asset Location Transfer",
        "required": "TransactionTypeCode 'TRANSFER', AssetNumber (or AssetId), BookTypeCode, TransactionDate (YYYY-MM-DD). Include 'assetDistributions' array describing the FROM and TO distributions: Units to transfer, new LocationCombination, new DepreciationExpenseAccount/Ccid and/or new EmployeeName. Sum of transferred units must balance."},
    "asset-reconcile": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/fixedAssets", "name": "Asset Reconciliation (Physical Count)",
        "required": "Reconcile assets after a physical count by posting the adjustment. Use TransactionTypeCode 'TRANSFER' (for relocations found during count) or 'UNIT ADJUSTMENT' (for unit/quantity corrections). Provide AssetNumber, BookTypeCode, TransactionDate (YYYY-MM-DD), and 'assetDistributions' with corrected Units and LocationCombination reflecting the physically counted state."},
    "sales-order-booking": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/salesOrdersForOrderHub", "name": "Sales Order Booking",
        "required": "SourceTransactionNumber (unique), SourceTransactionSystem (e.g. 'GPR'), TransactionalCurrencyCode (e.g. 'USD'), BusinessUnitName (e.g. 'Vision Operations'), BuyingPartyName (customer), TransactionTypeCode ('STANDARD'). Include 'lines' array — each line MUST have SourceTransactionLineNumber, SourceTransactionScheduleNumber, ProductNumber (item SKU), OrderedQuantity, OrderedUOMCode (e.g. 'Ea'), RequestedShipDate (YYYY-MM-DD), and PaymentTerms if available. Set BuyingPartySiteName + ShipToPartySiteName where applicable. To trigger booking right after create, set 'SubmitForBooking': 'Yes'."},

    # ============ FINANCE EFFICIENCY AGENTS — read GL Trial Balance + drill to subledgers ============
    "finance-account-overview": {
        "method": "GET",
        "path": "/fscmRestApi/resources/11.13.18.05/ledgerBalances",
        "name": "Financial Account Overview",
        "category": "finance_efficiency",
        "purpose": "Analyzes Chart of Accounts structure and provides account-wise balance summaries across periods. Tracks GL account movements (opening, activity, closing).",
        "required": "Build a query to pull GL trial-balance / ledgerBalances. Example: {\"q\": \"LedgerName='Vision Operations (USA)' AND AccountingPeriodName='Apr-26'\", \"fields\": \"LedgerName,AccountingPeriodName,AccountSegmentValue,AccountDescription,BeginningBalance,PeriodActivity,EndingBalance,Currency\", \"orderBy\": \"AccountSegmentValue:asc\", \"limit\": 200}. Use the LedgerName from defaults when the user did not specify one."
    },
    "finance-anomaly": {
        "method": "GET",
        "path": "/fscmRestApi/resources/11.13.18.05/journals",
        "name": "Anomaly Intelligence",
        "category": "finance_efficiency",
        "purpose": "Scans GL & subledger data to detect unusual patterns and outliers. Performs intelligent drill-down from General Ledger to subledgers (AP, AR, FA) and pinpoints root causes. Returns actionable insights and recommended review areas.",
        "required": "Build a query against GL journals to surface anomalies — e.g. large amount thresholds, weekend/holiday postings, manual sources, reversals. Example: {\"q\": \"LedgerName='Vision Operations (USA)' AND AccountingDate >= '2026-04-01' AND AccountingDate <= '2026-04-30' AND (JournalSourceName='Manual' OR AccountedDR > 100000 OR AccountedCR > 100000)\", \"fields\": \"JournalBatch,JournalName,JournalSourceName,JournalCategoryName,AccountingDate,AccountedDR,AccountedCR,Description,Status\", \"orderBy\": \"AccountedDR:desc\", \"limit\": 100}."
    },
    "finance-variance": {
        "method": "GET",
        "path": "/fscmRestApi/resources/11.13.18.05/ledgerBalances",
        "name": "Variance Review",
        "category": "finance_efficiency",
        "purpose": "Compares Trial Balance (Actuals) vs Budget, analyses period-over-period movements and balance trends, calculates and highlights material variances (absolute & %).",
        "required": "Pull balance scenarios for two periods (current vs prior, or actual vs budget). Example: {\"q\": \"LedgerName='Vision Operations (USA)' AND AccountingPeriodName IN ('Mar-26','Apr-26')\", \"fields\": \"AccountingPeriodName,Scenario,AccountSegmentValue,AccountDescription,EndingBalance,Currency\", \"orderBy\": \"AccountSegmentValue:asc,AccountingPeriodName:asc\", \"limit\": 500}. If the user references 'budget vs actual', include Scenario IN ('Actual','Budget')."
    },
    "finance-future-insight": {
        "method": "GET",
        "path": "/fscmRestApi/resources/11.13.18.05/ledgerBalances",
        "name": "Future Insight",
        "category": "finance_efficiency",
        "purpose": "Forecasts future account balances, expenses and revenues by analysing historical GL data and identifies emerging financial risks.",
        "required": "Fetch the historical balance series needed for a forecast (typically the last 6-12 periods for the requested account/segment). Example: {\"q\": \"LedgerName='Vision Operations (USA)' AND AccountSegmentValue LIKE '4%' AND AccountingPeriodName >= 'Jan-26'\", \"fields\": \"AccountingPeriodName,AccountSegmentValue,AccountDescription,EndingBalance,PeriodActivity,Currency\", \"orderBy\": \"AccountingPeriodName:asc\", \"limit\": 500}. Pull at least 6 periods so a trend can be derived."
    },
    "finance-narrative": {
        "method": "GET",
        "path": "/fscmRestApi/resources/11.13.18.05/journals",
        "name": "Management Narrative",
        "category": "finance_efficiency",
        "purpose": "Generates MIS commentary based on financial results, identifies notable risks and improvement areas. Summaries can be emailed to a specified recipient.",
        "required": "Pull recent posted journals + scenario-level balances that feed the commentary. Example: {\"q\": \"LedgerName='Vision Operations (USA)' AND Status='Posted' AND AccountingDate >= '2026-04-01' AND AccountingDate <= '2026-04-30'\", \"fields\": \"JournalBatch,JournalName,JournalSourceName,JournalCategoryName,AccountingDate,AccountedDR,AccountedCR,Description\", \"orderBy\": \"AccountedDR:desc\", \"limit\": 100}. If the user supplied an email address, also include a top-level key 'recipient_email'."
    },
    "finance-monthend": {
        "method": "GET",
        "path": "/fscmRestApi/resources/11.13.18.05/accountingPeriods",
        "name": "Month End Closure",
        "category": "finance_efficiency",
        "purpose": "Assesses overall month-end close readiness across finance modules (GL, AP, AR, FA, Intercompany). Tracks completion status of key close activities and identifies pending journals, unposted subledger entries and open periods.",
        "required": "Pull period status across the affected modules. Example: {\"q\": \"LedgerName='Vision Operations (USA)' AND PeriodName='Apr-26'\", \"fields\": \"LedgerName,PeriodName,PeriodStatus,PeriodSetName,Module,PeriodYear,StartDate,EndDate\", \"orderBy\": \"Module:asc\", \"limit\": 50}. Module values: 'GL','AP','AR','FA','Intercompany'."
    },
}


DEFAULT_KEYS = ["procurement_bu", "business_unit", "legal_employer", "ledger_name", "default_currency", "default_country"]

# Agents that get a post-Oracle LLM insight pass (turns raw JSON into a CFO-readable summary)
INSIGHT_AGENTS = {"finance-anomaly", "finance-variance", "finance-narrative"}

# Agents that support file attachments to the Oracle parent record. The child
# resource path is appended to the parent path with the returned record id.
# Example: POST {oracle_base}/fscmRestApi/.../invoices/{InvoiceId}/child/attachments
ATTACHMENT_SUPPORT: dict[str, dict] = {
    "invoice-create":      {"id_field": "InvoiceId",      "child": "child/invoiceAttachments"},
    "journal-create":      {"id_field": "JournalBatchId", "child": "child/attachments"},
    "purchase-req-create": {"id_field": "RequisitionHeaderId", "child": "child/attachments"},
    "asset-addition":      {"id_field": "AssetId",        "child": "child/assetAttachments"},
}

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB per file (Mongo doc cap headroom)
ALLOWED_UPLOAD_EXTS = {".pdf", ".xlsx", ".xls"}
ALLOWED_UPLOAD_MIME = {
    "application/pdf",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

# ============ LLM CATALOG ============
# Models available via the Emergent LLM key. ``id`` is the exact string passed to
# ``LlmChat.with_model(provider, id)``; ``label`` is what shows in the dropdown.
LLM_CATALOG: list[dict] = [
    {"provider": "anthropic", "id": "claude-sonnet-4-5-20250929", "label": "Claude Sonnet 4.5", "tier": "balanced"},
    {"provider": "anthropic", "id": "claude-opus-4-5",            "label": "Claude Opus 4.5",   "tier": "premium"},
    {"provider": "anthropic", "id": "claude-haiku-4-5",           "label": "Claude Haiku 4.5",  "tier": "fast"},
    {"provider": "openai",    "id": "gpt-5.2",                    "label": "GPT-5.2",           "tier": "premium"},
    {"provider": "openai",    "id": "gpt-4o",                     "label": "GPT-4o",            "tier": "balanced"},
    {"provider": "openai",    "id": "gpt-4o-mini",                "label": "GPT-4o-mini",       "tier": "fast"},
    {"provider": "google",    "id": "gemini-3-pro",               "label": "Gemini 3 Pro",      "tier": "premium"},
    {"provider": "google",    "id": "gemini-3-flash",             "label": "Gemini 3 Flash",    "tier": "fast"},
]
LLM_CATALOG_INDEX = {f"{m['provider']}/{m['id']}": m for m in LLM_CATALOG}

# Hard-coded fallbacks if the admin never configures the product defaults
LLM_DEFAULTS = {
    "parse":    {"provider": "anthropic", "id": "claude-sonnet-4-5-20250929"},
    "suggest":  {"provider": "openai",    "id": "gpt-4o-mini"},
    "insights": {"provider": "anthropic", "id": "claude-sonnet-4-5-20250929"},
}
LLM_PURPOSES = ("parse", "suggest", "insights")

# ============ LOOKUP CATALOG ============
# Each lookup describes how to fetch a list of validated values from Oracle Fusion REST.
#   path   : Oracle REST resource path
#   q      : the field name to LIKE-search when the user types
#   id     : the field whose value we send back in payloads
#   label  : the human-readable field shown in the dropdown
#   sub    : optional secondary line (e.g. country, number)
#   cache  : "long" (24h Mongo cache, for slow-moving lists) or "short" (60s) or "none" (always live)
LOOKUP_CATALOG: dict[str, dict] = {
    "suppliers":         {"path": "/fscmRestApi/resources/11.13.18.05/suppliers",          "q": "Supplier",       "id": "SupplierNumber",     "label": "Supplier",         "sub": "SupplierNumber",  "cache": "short",  "create_agent": "supplier-create"},
    "business_units":    {"path": "/fscmRestApi/resources/11.13.18.05/businessUnitsLOV",   "q": "BusinessUnitName","id": "BusinessUnitName",  "label": "BusinessUnitName", "sub": "SetIdName",       "cache": "long"},
    "procurement_bus":   {"path": "/fscmRestApi/resources/11.13.18.05/procurementBusinessUnitsLOV","q":"BUName",   "id":"BUName",              "label":"BUName",            "sub":None,                "cache":"long"},
    "ledgers":           {"path": "/fscmRestApi/resources/11.13.18.05/ledgersLOV",         "q": "Name",           "id": "Name",               "label": "Name",             "sub": "CurrencyCode",    "cache": "long"},
    "currencies":        {"path": "/fscmRestApi/resources/11.13.18.05/currenciesLOV",      "q": "CurrencyCode",   "id": "CurrencyCode",       "label": "CurrencyCode",     "sub": "Name",            "cache": "long"},
    "payment_terms":     {"path": "/fscmRestApi/resources/11.13.18.05/paymentTermsLOV",    "q": "Name",           "id": "Name",               "label": "Name",             "sub": "Description",     "cache": "long"},
    "customers":         {"path": "/fscmRestApi/resources/11.13.18.05/customers",          "q": "PartyName",      "id": "AccountNumber",      "label": "PartyName",        "sub": "AccountNumber",   "cache": "short", "create_agent": "customer-create"},
    "bank_accounts":     {"path": "/fscmRestApi/resources/11.13.18.05/cashBankAccounts",   "q": "BankAccountName","id": "BankAccountName",    "label": "BankAccountName",  "sub": "CurrencyCode",    "cache": "long"},
    "legal_employers":   {"path": "/fscmRestApi/resources/11.13.18.05/legalEmployersLOV",  "q": "Name",           "id": "Name",               "label": "Name",             "sub": "Country",         "cache": "long"},
    "departments":       {"path": "/fscmRestApi/resources/11.13.18.05/departmentsLOV",     "q": "Name",           "id": "Name",               "label": "Name",             "sub": "BusinessUnitName","cache": "long"},
    "jobs":              {"path": "/hcmRestApi/resources/11.13.18.05/jobs",                "q": "JobName",        "id": "JobName",            "label": "JobName",          "sub": "JobCode",         "cache": "long"},
    "asset_categories":  {"path": "/fscmRestApi/resources/11.13.18.05/fixedAssetCategoriesLOV","q":"CategoryName","id": "CategoryName",       "label": "CategoryName",     "sub": "BookTypeCode",    "cache": "long"},
    "asset_books":       {"path": "/fscmRestApi/resources/11.13.18.05/fixedAssetBooksLOV", "q": "BookTypeCode",   "id": "BookTypeCode",       "label": "BookTypeCode",     "sub": "Currency",        "cache": "long"},
    "asset_locations":   {"path": "/fscmRestApi/resources/11.13.18.05/fixedAssetLocationsLOV","q":"LocationCombination","id":"LocationCombination","label":"LocationCombination","sub":None,           "cache":"long"},
    "assets":            {"path": "/fscmRestApi/resources/11.13.18.05/fixedAssets",        "q": "AssetNumber",    "id": "AssetNumber",        "label": "Description",      "sub": "AssetNumber",     "cache": "short"},
    "gl_periods":        {"path": "/fscmRestApi/resources/11.13.18.05/accountingPeriods",  "q": "PeriodName",     "id": "PeriodName",         "label": "PeriodName",       "sub": "PeriodStatus",    "cache": "long"},
}


# ============ AGENT FIELD SCHEMAS ============
# Each agent declares the structured fields the wizard collects. Field shape:
#   {name, label, type, required, lookup?, default?, placeholder?}
# When ``lookup`` is set, the wizard renders a searchable Oracle-backed dropdown.
# When ``type=='date'`` it renders a date picker; ``'number'`` a numeric input; default 'text'.
def _f(name, label, **kw):
    return {"name": name, "label": label, **kw}


AGENT_FIELDS: dict[str, list[dict]] = {
    "invoice-create": [
        _f("supplier",       "Supplier",            lookup="suppliers",     required=True),
        _f("business_unit",  "Business Unit",       lookup="business_units",required=True),
        _f("currency",       "Currency",            lookup="currencies",    required=True, default="USD"),
        _f("invoice_amount", "Invoice Amount",      type="number",          required=True),
        _f("invoice_number", "Invoice Number",      type="text",            required=True),
        _f("invoice_date",   "Invoice Date",        type="date",            required=True),
        _f("payment_terms",  "Payment Terms",       lookup="payment_terms", required=False),
        _f("description",    "Description",         type="text",            required=False),
        _f("attachments",    "Attachments (PDF / Excel)", type="file",      required=False,
           accept=".pdf,.xlsx,.xls", multiple=True),
    ],
    "supplier-create": [
        _f("supplier_name",  "Supplier Name",       type="text",            required=True),
        _f("country",        "Country",             type="text",            required=True, default="US"),
        _f("city",           "City",                type="text",            required=True),
        _f("address_line1",  "Address Line 1",      type="text",            required=True),
        _f("procurement_bu", "Procurement BU",      lookup="procurement_bus",required=True),
        _f("supplier_type",  "Supplier Type",       type="text",            default="Supplier"),
    ],
    "invoice-ageing": [
        _f("business_unit",  "Business Unit",       lookup="business_units",required=False),
        _f("days_overdue",   "Days Overdue (>)",    type="number",          default="30"),
        _f("currency",       "Currency Filter",     lookup="currencies",    required=False),
    ],
    "supplier-ageing": [
        _f("business_unit",  "Business Unit",       lookup="business_units",required=False),
        _f("top_n",          "Top N suppliers",     type="number",          default="20"),
    ],
    "journal-create": [
        _f("ledger_name",    "Ledger",              lookup="ledgers",       required=True),
        _f("accounting_date","Accounting Date",     type="date",            required=True),
        _f("batch_name",     "Batch Name",          type="text",            required=True),
        _f("description",    "Description",         type="text",            required=True),
        _f("source",         "Journal Source",      type="text",            default="Manual"),
        _f("category",       "Journal Category",    type="text",            default="Adjustment"),
        _f("lines_json",     "Journal Lines (JSON array of debit/credit lines)", type="textarea", required=True,
           placeholder='[{"AccountCombination":"01-000-1110-0000-000","DR":1000,"CR":0,"Currency":"USD"},{"AccountCombination":"01-000-4000-0000-000","DR":0,"CR":1000,"Currency":"USD"}]'),
        _f("attachments",    "Attachments (PDF / Excel)", type="file",      required=False,
           accept=".pdf,.xlsx,.xls", multiple=True),
    ],
    "receipt-create": [
        _f("customer",       "Customer",            lookup="customers",     required=True),
        _f("business_unit",  "Business Unit",       lookup="business_units",required=True),
        _f("currency",       "Currency",            lookup="currencies",    required=True, default="USD"),
        _f("receipt_amount", "Receipt Amount",      type="number",          required=True),
        _f("receipt_number", "Receipt Number",      type="text",            required=True),
        _f("receipt_date",   "Receipt Date",        type="date",            required=True),
        _f("receipt_method", "Receipt Method",      type="text",            default="Manual"),
    ],
    "customer-create": [
        _f("organization_name","Customer Name",     type="text",            required=True),
        _f("country",        "Country",             type="text",            required=True, default="US"),
        _f("city",           "City",                type="text",            required=True),
        _f("address_line1",  "Address Line 1",      type="text",            required=True),
        _f("billing_currency","Billing Currency",   lookup="currencies",    default="USD"),
    ],
    "get-hr": [
        _f("resource",       "Resource",            type="text",            required=True, default="workers",
           placeholder="workers, jobs, recruitingJobApplications"),
        _f("business_unit",  "Business Unit",       lookup="business_units",required=False),
        _f("department",     "Department",          lookup="departments",   required=False),
    ],
    "create-hr": [
        _f("first_name",     "First Name",          type="text",            required=True),
        _f("last_name",      "Last Name",           type="text",            required=True),
        _f("legal_employer", "Legal Employer",      lookup="legal_employers",required=True),
        _f("business_unit",  "Business Unit",       lookup="business_units",required=True),
        _f("department",     "Department",          lookup="departments",   required=True),
        _f("job",            "Job",                 lookup="jobs",          required=True),
        _f("start_date",     "Start Date",          type="date",            required=True),
    ],
    "purchase-req-create": [
        _f("business_unit",  "Requisitioning BU",   lookup="business_units",required=True),
        _f("preparer_email", "Preparer Email",      type="text",            required=True),
        _f("description",    "Justification",       type="text",            required=True),
        _f("item_description","Item Description",   type="text",            required=True),
        _f("quantity",       "Quantity",            type="number",          required=True),
        _f("price",          "Unit Price",          type="number",          required=True),
        _f("currency",       "Currency",            lookup="currencies",    default="USD"),
        _f("delivery_date",  "Requested Delivery",  type="date",            required=True),
        _f("category",       "Category Name",       type="text",            required=True),
        _f("attachments",    "Attachments (PDF / Excel)", type="file",      required=False,
           accept=".pdf,.xlsx,.xls", multiple=True),
    ],
    "purchase-order-create": [
        _f("procurement_bu", "Procurement BU",      lookup="procurement_bus",required=True),
        _f("supplier",       "Supplier",            lookup="suppliers",     required=True),
        _f("currency",       "Currency",            lookup="currencies",    default="USD"),
        _f("item_description","Item Description",   type="text",            required=True),
        _f("quantity",       "Quantity",            type="number",          required=True),
        _f("price",          "Unit Price",          type="number",          required=True),
        _f("buyer_email",    "Buyer Email",         type="text",            required=True),
        _f("category",       "Category Name",       type="text",            required=True),
    ],
    "rfp-create": [
        _f("procurement_bu", "Procurement BU",      lookup="procurement_bus",required=True),
        _f("title",          "Title",               type="text",            required=True),
        _f("synopsis",       "Synopsis",            type="text",            required=True),
        _f("open_date",      "Open Date",           type="date",            required=True),
        _f("close_date",     "Close Date",          type="date",            required=True),
        _f("invited_suppliers","Invited Suppliers (comma-separated names)", type="text", required=True),
        _f("item_description","Item / Service Description", type="text",    required=True),
        _f("quantity",       "Quantity",            type="number",          required=True),
    ],
    "bank-transfer": [
        _f("source_account", "From Bank Account",   lookup="bank_accounts", required=True),
        _f("dest_account",   "To Bank Account",     lookup="bank_accounts", required=True),
        _f("transfer_amount","Transfer Amount",     type="number",          required=True),
        _f("currency",       "Currency",            lookup="currencies",    default="USD"),
        _f("transfer_date",  "Transfer Date",       type="date",            required=True),
        _f("description",    "Description",         type="text",            required=True),
    ],
    "bank-balance": [
        _f("bank_account",   "Bank Account",        lookup="bank_accounts", required=True),
        _f("statements_limit","Number of statements",type="number",         default="10"),
    ],
    "asset-addition": [
        _f("asset_category", "Asset Category",      lookup="asset_categories",required=True),
        _f("description",    "Description",         type="text",            required=True),
        _f("cost",           "Cost",                type="number",          required=True),
        _f("currency",       "Currency",            lookup="currencies",    default="USD"),
        _f("date_in_service","Date In Service",     type="date",            required=True),
        _f("book_type",      "Asset Book",          lookup="asset_books",   required=True),
        _f("location",       "Location",            lookup="asset_locations",required=True),
        _f("units",          "Units",               type="number",          default="1"),
        _f("attachments",    "Attachments (PDF / Excel)", type="file",      required=False,
           accept=".pdf,.xlsx,.xls", multiple=True),
    ],
    "asset-transfer": [
        _f("asset_number",   "Asset",               lookup="assets",        required=True),
        _f("book_type",      "Asset Book",          lookup="asset_books",   required=True),
        _f("transaction_date","Transaction Date",   type="date",            required=True),
        _f("new_location",   "New Location",        lookup="asset_locations",required=True),
        _f("units",          "Units to Transfer",   type="number",          required=True),
    ],
    "asset-reconcile": [
        _f("asset_number",   "Asset",               lookup="assets",        required=True),
        _f("book_type",      "Asset Book",          lookup="asset_books",   required=True),
        _f("transaction_date","Count Date",         type="date",            required=True),
        _f("counted_units",  "Counted Units",       type="number",          required=True),
        _f("location",       "Counted Location",    lookup="asset_locations",required=True),
    ],
    "finance-account-overview": [
        _f("ledger_name",    "Ledger",              lookup="ledgers",       required=True),
        _f("period",         "Accounting Period",   lookup="gl_periods",    required=True),
        _f("account_pattern","Account Filter (e.g. 4% for revenue)", type="text", required=False),
    ],
    "finance-anomaly": [
        _f("ledger_name",    "Ledger",              lookup="ledgers",       required=True),
        _f("period_start",   "Period Start",        type="date",            required=True),
        _f("period_end",     "Period End",          type="date",            required=True),
        _f("threshold",      "Amount Threshold",    type="number",          default="100000"),
    ],
    "finance-variance": [
        _f("ledger_name",    "Ledger",              lookup="ledgers",       required=True),
        _f("period_current", "Current Period",      lookup="gl_periods",    required=True),
        _f("period_prior",   "Prior Period",        lookup="gl_periods",    required=True),
        _f("scenario",       "Scenario",            type="text",            default="Actual",
           placeholder="Actual, Budget, or 'Actual,Budget'"),
        _f("variance_pct",   "Variance Threshold (%)",type="number",        default="10"),
    ],
    "finance-future-insight": [
        _f("ledger_name",    "Ledger",              lookup="ledgers",       required=True),
        _f("account_pattern","Account Pattern (e.g. 4% for revenue)", type="text", required=True, default="4%"),
        _f("history_periods","# of historical periods to use", type="number", default="6"),
    ],
    "finance-narrative": [
        _f("ledger_name",    "Ledger",              lookup="ledgers",       required=True),
        _f("period_start",   "Period Start",        type="date",            required=True),
        _f("period_end",     "Period End",          type="date",            required=True),
        _f("recipient_email","Email Recipient (optional)", type="text",     required=False),
    ],
    "finance-monthend": [
        _f("ledger_name",    "Ledger",              lookup="ledgers",       required=True),
        _f("period",         "Period",              lookup="gl_periods",    required=True),
    ],
    "sales-order-booking": [
        _f("business_unit",  "Business Unit",       lookup="business_units",required=True),
        _f("customer",       "Customer",            lookup="customers",     required=True),
        _f("currency",       "Currency",            lookup="currencies",    required=True, default="USD"),
        _f("order_number",   "Source Transaction Number", type="text",      required=True,
           placeholder="A unique reference, e.g. SO-2026-0001"),
        _f("order_date",     "Order Date",          type="date",            required=True),
        _f("ship_date",      "Requested Ship Date", type="date",            required=True),
        _f("product_number", "Product / Item Number",type="text",           required=True,
           placeholder="Oracle ProductNumber, e.g. AS54888"),
        _f("quantity",       "Ordered Quantity",    type="number",          required=True),
        _f("uom",            "UOM Code",            type="text",            default="Ea"),
        _f("payment_terms",  "Payment Terms",       lookup="payment_terms", required=False),
        _f("submit_for_booking","Submit for Booking",type="text",           default="Yes",
           placeholder="Yes or No"),
    ],
}

INSIGHT_BRIEFS = {
    "finance-anomaly": (
        "You are auditing GL journals for a CFO. From the Oracle response, identify anomalies: "
        "manual journal sources, postings on weekends/holidays, single-line amounts above a "
        "reasonable materiality threshold, reversals, and clusters by source/category. "
        "Drill from GL to the implied subledger (AP/AR/FA) when a JournalSourceName makes it obvious."
    ),
    "finance-variance": (
        "You are reviewing variances for a CFO. From the Oracle response (typically two scenarios or "
        "two consecutive periods), compute the largest variances in absolute terms and as %, and "
        "flag material movements (>10% or >$100K). Group by account family (4xxx revenue, 5xxx cost, etc.) "
        "where possible."
    ),
    "finance-narrative": (
        "You are drafting MIS commentary for an executive audience. From the Oracle response (recent "
        "posted journals or balance scenarios), write a tight management narrative: what moved, why "
        "(based on visible descriptions/categories), notable risks, and recommended actions. Keep it "
        "factual and grounded in the data."
    ),
}


class ErpAgentIn(BaseModel):
    prompt: str
    resource: Optional[str] = None
    field_values: Optional[dict] = None     # Wizard-collected structured values
    force_run: Optional[bool] = False        # Skip needs_input check (LLM-only fallback)


class OracleDefaultsIn(BaseModel):
    procurement_bu: Optional[str] = ""
    legal_employer: Optional[str] = ""
    ledger_name: Optional[str] = ""
    default_currency: Optional[str] = "USD"
    default_country: Optional[str] = "US"
    business_unit: Optional[str] = ""


class UserOracleProfileIn(BaseModel):
    oracle_username: Optional[str] = ""
    oracle_password: Optional[str] = ""
    oracle_base_url: Optional[str] = ""
    procurement_bu: Optional[str] = ""
    business_unit: Optional[str] = ""
    legal_employer: Optional[str] = ""
    ledger_name: Optional[str] = ""
    default_currency: Optional[str] = "USD"
    default_country: Optional[str] = "US"


class TestConnectionIn(BaseModel):
    """Optional overrides for the live connection test. Any blank field falls back
    to the user's saved Oracle profile (and finally to the server-wide env)."""
    oracle_base_url: Optional[str] = ""
    oracle_username: Optional[str] = ""
    oracle_password: Optional[str] = ""


class TenantAgentConfigIn(BaseModel):
    """Body for upserting a tenant-level agent override (or creating a custom agent).

    For baked-in agents, blank fields mean "keep the baked-in default". For custom
    agents, ``method``/``oracle_path``/``display_name`` are required.
    """
    method: Optional[Literal["GET", "POST"]] = None
    oracle_path: Optional[str] = ""
    display_name: Optional[str] = ""
    required_hint: Optional[str] = ""
    category: Optional[str] = ""
    hint: Optional[str] = ""        # Prompt placeholder shown in the agent run modal
    enabled: Optional[bool] = True


class CustomAgentIn(TenantAgentConfigIn):
    """Body for creating a brand-new tenant-scoped custom agent."""
    agent_key: str
    method: Literal["GET", "POST"]
    oracle_path: str
    display_name: str


class UserAgentOverrideIn(BaseModel):
    enabled: bool


# ---- Main Menu Access Control ------------------------------------------------
# Top-level sidebar groups that can be toggled per user. Keep this in sync with
# AppLayout.jsx where the same keys are used to gate sidebar rendering.
MENU_CATALOG = [
    {"key": "admin",              "label": "Admin Console",        "product_admin_only": True},
    {"key": "vakuai_db",          "label": "Vakuai Database",      "product_admin_only": True},
    {"key": "erp_agents",         "label": "ERP AI Agents",        "product_admin_only": False},
    {"key": "p2p_compliance",     "label": "P2P Compliance",       "product_admin_only": False},
    {"key": "epm",                "label": "EPM",                  "product_admin_only": False},
    {"key": "finance_efficiency", "label": "Finance Efficiency",   "product_admin_only": False},
    {"key": "telecom",            "label": "Telecom Solution",     "product_admin_only": False},
    {"key": "treasury",           "label": "Dashboard & Treasury", "product_admin_only": False},
]
ALL_MENU_KEYS = [m["key"] for m in MENU_CATALOG]
NON_ADMIN_MENU_KEYS = [m["key"] for m in MENU_CATALOG if not m["product_admin_only"]]


def default_menus_for_role(role: str) -> list[str]:
    """Default menu visibility per role. product_admin sees everything; everyone
    else sees everything except the Admin Console."""
    if role == "product_admin":
        return list(ALL_MENU_KEYS)
    return list(NON_ADMIN_MENU_KEYS)


class UserMenusIn(BaseModel):
    menus: list[str]


class UserRoleIn(BaseModel):
    role: Literal["product_admin", "admin", "maker", "checker", "user"]


class InviteUserIn(BaseModel):
    email: str
    name: str
    password: str
    role: Literal["product_admin", "admin", "maker", "checker", "user"] = "user"
    company: Optional[str] = ""


class LlmChoiceIn(BaseModel):
    provider: Literal["anthropic", "openai", "google"]
    id: str


class LlmProductSettingsIn(BaseModel):
    parse:    Optional[LlmChoiceIn] = None
    suggest:  Optional[LlmChoiceIn] = None
    insights: Optional[LlmChoiceIn] = None
    whitelist: Optional[list[str]] = None  # ["anthropic/claude-sonnet-4-5-20250929", ...] — empty/None ⇒ everything allowed


class LlmTenantSettingsIn(BaseModel):
    parse:    Optional[LlmChoiceIn] = None
    suggest:  Optional[LlmChoiceIn] = None
    insights: Optional[LlmChoiceIn] = None
    byok_provider: Optional[Literal["anthropic", "openai", "google", ""]] = ""
    byok_api_key:  Optional[str] = ""    # Fernet-encrypted at rest


class ScheduleIn(BaseModel):
    saved_query_id: str
    cadence: Literal["daily", "weekly", "monthly"]
    day_of_week: Optional[int] = 0    # 0=Mon..6=Sun, used for weekly
    day_of_month: Optional[int] = 1   # 1..28, used for monthly
    hour_utc: int = 8                 # 0..23
    enabled: Optional[bool] = True


def _next_run(cadence: str, day_of_week: int, day_of_month: int, hour_utc: int,
              from_dt: Optional[datetime] = None) -> datetime:
    """Compute the next run timestamp (UTC) for a schedule.

    - daily   : every day at hour_utc:00
    - weekly  : on day_of_week (0=Mon..6=Sun) at hour_utc:00
    - monthly : on day_of_month (capped at 28 to avoid Feb edge cases) at hour_utc:00
    """
    now = from_dt or datetime.now(timezone.utc)
    hour_utc = max(0, min(23, hour_utc))
    if cadence == "daily":
        nxt = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        return nxt
    if cadence == "weekly":
        dow = max(0, min(6, day_of_week))
        anchor = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
        days_ahead = (dow - anchor.weekday()) % 7
        if days_ahead == 0 and anchor <= now:
            days_ahead = 7
        return anchor + timedelta(days=days_ahead)
    # monthly
    dom = max(1, min(28, day_of_month))
    year, month = now.year, now.month
    cand = datetime(year, month, dom, hour_utc, 0, 0, tzinfo=timezone.utc)
    if cand <= now:
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
        cand = datetime(year, month, dom, hour_utc, 0, 0, tzinfo=timezone.utc)
    return cand


def _defaults_text(defaults: dict) -> str:
    labels = {
        "procurement_bu": "ProcurementBU", "business_unit": "BusinessUnit",
        "legal_employer": "LegalEmployerName", "ledger_name": "LedgerName",
        "default_currency": "Currency", "default_country": "Country",
    }
    lines = [f"- {labels[k]}: {defaults[k]}" for k in labels if defaults.get(k)]
    return "\n".join(lines) if lines else "(none provided — infer sensible Oracle Fusion defaults)"


def register(api: APIRouter, db, get_current_user, *,
             jwt_secret: str, emergent_key: str,
             oracle_base: str, oracle_user: str, oracle_pass: str,
             sendgrid_api_key: str = "", sendgrid_sender: str = "",
             new_id, iso, now_utc) -> None:
    fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(jwt_secret.encode()).digest()))

    def enc_secret(plain: str) -> str:
        return fernet.encrypt(plain.encode()).decode() if plain else ""

    def dec_secret(token: str) -> str:
        if not token:
            return ""
        try:
            return fernet.decrypt(token.encode()).decode()
        except Exception:
            return ""

    def _tenant_id(user: dict) -> str:
        """Sub-tenancy key.

        Prefer a company-level tenant_id so all users belonging to the same
        company share the RAG context. Fall back to the user's id for single-user
        accounts or when no company is set on the profile.
        """
        company = (user.get("company") or "").strip().lower()
        if company:
            return "co:" + company
        return user["id"]

    def _require_product_admin(user: dict) -> None:
        if user.get("role") != "product_admin":
            raise HTTPException(403, "Only product_admin can configure the agent catalog")

    async def _resolve_agent_cfg(tenant_id: str, agent_key: str) -> Optional[dict]:
        """Return the merged effective config for an agent in a given tenant.

        Precedence: tenant override (collection ``tenant_agent_config``) > baked-in
        ``AGENT_MAP`` default. Returns ``None`` if neither knows about this key.
        Output shape always includes: ``method, path, name, required, category,
        hint, enabled, is_custom``.
        """
        override = await db.tenant_agent_config.find_one(
            {"tenant_id": tenant_id, "agent_key": agent_key}, {"_id": 0},
        )
        base = AGENT_MAP.get(agent_key)
        if not base and not override:
            return None
        merged = {
            "agent_key": agent_key,
            "method": (override or {}).get("method") or (base or {}).get("method", "GET"),
            "path": (override or {}).get("oracle_path") or (base or {}).get("path", ""),
            "name": (override or {}).get("display_name") or (base or {}).get("name", agent_key),
            "required": (override or {}).get("required_hint") or (base or {}).get("required", ""),
            "category": (override or {}).get("category") or (base or {}).get("category", "core"),
            "hint": (override or {}).get("hint", "") or (base or {}).get("hint", ""),
            "enabled": True if (override or {}).get("enabled", True) else False,
            "is_custom": bool(override and override.get("is_custom")),
            "overridden": bool(override),
        }
        return merged

    async def _user_disabled_keys(user_id: str) -> set:
        rows = await db.user_agent_overrides.find(
            {"user_id": user_id, "enabled": False}, {"_id": 0, "agent_key": 1},
        ).to_list(500)
        return {r["agent_key"] for r in rows}

    async def _all_agent_keys_for_tenant(tenant_id: str) -> list[str]:
        """Union of baked-in + tenant-custom agent keys (de-duped, stable order)."""
        custom_rows = await db.tenant_agent_config.find(
            {"tenant_id": tenant_id, "is_custom": True}, {"_id": 0, "agent_key": 1},
        ).to_list(500)
        custom_keys = [r["agent_key"] for r in custom_rows]
        return list(AGENT_MAP.keys()) + [k for k in custom_keys if k not in AGENT_MAP]

    def _summarize_record(agent_key: str, parsed: dict, oracle_record_id: str = "") -> str:
        """Compact one-line summary of a parsed Oracle payload, used as RAG context."""
        name = AGENT_MAP.get(agent_key, {}).get("name", agent_key)
        if not isinstance(parsed, dict):
            return f"[{name}] {str(parsed)[:140]}"
        parts = []
        for k, v in parsed.items():
            if isinstance(v, (str, int, float, bool)) and v not in ("", None, False):
                parts.append(f"{k}={v}")
            elif isinstance(v, list):
                parts.append(f"{k}=[{len(v)} items]")
            if len(parts) >= 6:
                break
        base = f"[{name}] " + ", ".join(parts)
        if oracle_record_id:
            base += f" (oracle_id={oracle_record_id})"
        return base[:320]

    def _extract_oracle_id(data) -> str:
        """Best-effort extraction of the primary key returned by Oracle Fusion."""
        if not isinstance(data, dict):
            return ""
        # Direct top-level *Id or *Number key wins
        for k, v in data.items():
            if (k.endswith("Id") or k.endswith("Number")) and isinstance(v, (str, int)):
                return str(v)
        # Sometimes Oracle returns a list under "items"
        items = data.get("items")
        if isinstance(items, list) and items and isinstance(items[0], dict):
            return _extract_oracle_id(items[0])
        return ""

    async def _rag_context(tenant_id: str, agent_key: str, limit: int = 5) -> str:
        rows = await db.erp_records.find(
            {"tenant_id": tenant_id, "agent_key": agent_key, "oracle_status": {"$lt": 400}},
            {"_id": 0, "summary": 1, "created_at": 1},
        ).sort("created_at", -1).limit(limit).to_list(limit)
        if not rows:
            return "(no prior records for this tenant + agent)"
        rows.reverse()  # chronological oldest → newest for the LLM
        return "\n".join(f"- [{(r.get('created_at') or '')[:10]}] {r['summary']}" for r in rows)

    async def llm_parse(cfg: dict, prompt: str, defaults: dict, rag_text: str, tid: str = "") -> dict:
        if not emergent_key:
            return {"error": "LLM key not configured"}
        choice = await _resolve_llm_choice(tid, "parse")
        if not choice.get("api_key"):
            return {"error": "LLM key not configured"}
        try:
            from emergentintegrations.llm.chat import LlmChat, UserMessage
            agent_name = cfg["name"]
            required = cfg.get("required", "")
            agent_key = cfg["agent_key"]
            d_text = _defaults_text(defaults)
            sys_msg = (
                f"You are an Oracle Fusion Cloud ERP adapter for the '{agent_name}' agent. "
                "Parse the user's natural-language request into a SINGLE JSON object that exactly matches "
                "the Oracle Fusion REST API payload schema for this resource. Respond with ONLY valid JSON, "
                "no prose, no code fences, no comments.\n\n"
                f"MANDATORY FIELDS / HINTS for this agent:\n{required}\n\n"
                f"TENANT / USER DEFAULTS (use these exact values whenever a mandatory field is not specified by the user):\n{d_text}\n\n"
                f"RECENT TENANT RECORDS (use to keep numbering consistent, resolve references like "
                f"'the same supplier as last time', and avoid duplicates):\n{rag_text}\n\n"
                "Rules:\n"
                "1. ALWAYS include every mandatory field listed above. If the user did not specify a value, "
                "use a sensible default (e.g. BusinessUnit='Vision Operations', Currency='USD', today's date, "
                "Country='US'). NEVER leave a mandatory field null unless explicitly told to.\n"
                "2. Use exact Oracle Fusion field names with correct casing (PascalCase like InvoiceNumber, "
                "camelCase for child arrays like invoiceLines).\n"
                "3. For GET endpoints, output the query params object (q, fields, limit) only — not a record.\n"
                "4. Dates MUST be ISO YYYY-MM-DD. Amounts MUST be numbers, not strings.\n"
                "5. When prior records exist, increment numbering (e.g. if last InvoiceNumber was INV-0007, use INV-0008)."
            )
            chat = LlmChat(api_key=choice["api_key"], session_id=f"erp-{agent_key}-{new_id()}",
                            system_message=sys_msg).with_model(choice["provider"], choice["id"])
            reply = await chat.send_message(UserMessage(text=prompt))
            m = _re.search(r"\{.*\}", reply, _re.S)
            return _json.loads(m.group(0)) if m else {"raw": reply}
        except Exception as e:
            return {"error": f"LLM parse failed: {e}"}

    async def _llm_insights(agent_key: str, prompt: str, oracle_data, tid: str = "") -> dict:
        """Second-pass LLM call that turns raw Oracle JSON into a CFO-readable summary.

        Returns ``{headline, bullets[], top_items[]}`` or ``{"skipped": "reason"}``.
        """
        if not emergent_key:
            return {"skipped": "LLM key not configured"}
        choice = await _resolve_llm_choice(tid, "insights")
        if not choice.get("api_key"):
            return {"skipped": "LLM key not configured"}
        try:
            from emergentintegrations.llm.chat import LlmChat, UserMessage
            brief = INSIGHT_BRIEFS.get(agent_key, "Summarise the Oracle response for a CFO.")
            sys_msg = (
                f"{brief}\n\n"
                "Respond with ONLY a valid JSON object — no prose, no code fences — matching this schema:\n"
                "{\n"
                '  "headline": "one short sentence summarising the key finding (<= 140 chars)",\n'
                '  "bullets": ["3 to 6 short findings"],\n'
                '  "top_items": [{"label": "human-readable label", "value": "amount, date, or %"}]\n'
                "}\n"
                "Use only data visible in the Oracle response. If the response is empty or has no items, "
                "return a headline saying so and bullets=[] and top_items=[]."
            )
            # Trim huge responses
            data_text = _json.dumps(oracle_data, default=str)[:8000]
            user_text = (
                f"USER REQUEST:\n{prompt}\n\n"
                f"ORACLE RESPONSE (JSON, may be truncated):\n{data_text}"
            )
            chat = LlmChat(api_key=choice["api_key"], session_id=f"erp-ins-{agent_key}-{new_id()}",
                           system_message=sys_msg).with_model(choice["provider"], choice["id"])
            reply = await chat.send_message(UserMessage(text=user_text))
            m = _re.search(r"\{.*\}", reply, _re.S)
            if not m:
                return {"skipped": "LLM returned non-JSON", "raw": reply[:500]}
            obj = _json.loads(m.group(0))
            # Normalise shape
            return {
                "headline": str(obj.get("headline", ""))[:280],
                "bullets": [str(b)[:240] for b in (obj.get("bullets") or [])][:8],
                "top_items": [
                    {"label": str(it.get("label", ""))[:160], "value": str(it.get("value", ""))[:80]}
                    for it in (obj.get("top_items") or [])
                ][:8],
            }
        except Exception as e:
            return {"skipped": f"insights LLM failed: {e}"}

    def _send_narrative_email(recipient: str, agent_name: str, prompt: str,
                              insights: dict | None, oracle_data) -> dict:
        """Send the Management Narrative as an email via SendGrid.

        Returns ``{sent: bool, status: str, message: str, recipient: str}``.
        Gracefully returns ``sent: False`` when the API key isn't configured —
        no exception is raised so the agent run still succeeds.
        """
        if not sendgrid_api_key or not sendgrid_sender:
            return {"sent": False, "status": "skipped",
                    "message": "SendGrid not configured (SENDGRID_API_KEY / SENDGRID_SENDER_EMAIL missing in backend/.env).",
                    "recipient": recipient}
        try:
            from sendgrid import SendGridAPIClient
            from sendgrid.helpers.mail import Mail
        except ImportError:
            return {"sent": False, "status": "skipped",
                    "message": "sendgrid SDK not installed.", "recipient": recipient}

        headline = (insights or {}).get("headline") or "Management Narrative"
        bullets = (insights or {}).get("bullets") or []
        top_items = (insights or {}).get("top_items") or []

        bullet_html = "".join(f"<li>{b}</li>" for b in bullets)
        top_html = "".join(
            f"<tr><td style='padding:4px 8px;font-family:monospace;font-size:12px'>{it.get('label','')}</td>"
            f"<td style='padding:4px 8px;font-family:monospace;font-size:12px;text-align:right'>{it.get('value','')}</td></tr>"
            for it in top_items
        )

        html = f"""
        <div style="font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#111;max-width:680px">
          <div style="border-left:4px solid #0020C2;padding:0 0 0 16px;margin-bottom:16px">
            <div style="font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:#555;font-weight:700">
              {agent_name} · Vaku AI
            </div>
            <h2 style="margin:6px 0 0;font-size:20px">{headline}</h2>
          </div>
          <div style="font-size:13px;color:#444;margin-bottom:16px">
            <strong>Requested prompt:</strong> {prompt}
          </div>
          {f"<h3 style='font-size:14px;margin:0 0 6px'>Key findings</h3><ul style='font-size:13px;line-height:1.5'>{bullet_html}</ul>" if bullet_html else ""}
          {f"<h3 style='font-size:14px;margin:16px 0 6px'>Top items</h3><table style='border-collapse:collapse;border-top:1px solid #e5e7eb'>{top_html}</table>" if top_html else ""}
          <div style="margin-top:24px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:11px;color:#888">
            Generated automatically by Vaku AI's Management Narrative agent on top of Oracle Fusion GL data.
            Reply to this thread for follow-ups.
          </div>
        </div>
        """
        plain = (
            f"{agent_name} - Vaku AI\n\n"
            f"{headline}\n\n"
            f"Requested prompt: {prompt}\n\n"
            "Key findings:\n" + "\n".join(f"  - {b}" for b in bullets) + "\n\n"
            "Top items:\n" + "\n".join(f"  - {it.get('label','')}: {it.get('value','')}" for it in top_items)
        )

        try:
            message = Mail(
                from_email=sendgrid_sender,
                to_emails=recipient,
                subject=f"[Vaku AI] {agent_name}: {headline[:120]}",
                html_content=html,
                plain_text_content=plain,
            )
            sg = SendGridAPIClient(sendgrid_api_key)
            resp = sg.send(message)
            ok = 200 <= resp.status_code < 300
            return {"sent": ok, "status": "ok" if ok else "sendgrid_error",
                    "http_status": resp.status_code,
                    "message": "Sent" if ok else f"SendGrid returned {resp.status_code}",
                    "recipient": recipient}
        except Exception as e:
            return {"sent": False, "status": "error",
                    "message": f"SendGrid send failed: {e}", "recipient": recipient}

    @api.get("/erp-agents/catalog")
    async def agent_catalog(user: dict = Depends(get_current_user)):
        """List of agents the *current user* can see, grouped by category.

        Respects (1) per-tenant overrides + custom agents, (2) per-tenant
        ``enabled`` flag, and (3) per-user disable overrides. ``product_admin``
        users see every agent regardless of enabled state (so they can manage
        disabled ones from the setup screen).
        """
        tid = _tenant_id(user)
        is_pa = user.get("role") == "product_admin"
        disabled_for_user = set() if is_pa else await _user_disabled_keys(user["id"])
        keys = await _all_agent_keys_for_tenant(tid)
        out: dict[str, list] = {"core": [], "finance_efficiency": []}
        for k in keys:
            cfg = await _resolve_agent_cfg(tid, k)
            if not cfg:
                continue
            if not is_pa and (not cfg["enabled"] or k in disabled_for_user):
                continue
            cat = cfg["category"]
            out.setdefault(cat, []).append({
                "key": k,
                "name": cfg["name"],
                "method": cfg["method"],
                "category": cat,
                "hint": cfg["hint"],
                "purpose": (AGENT_MAP.get(k) or {}).get("purpose", ""),
                "is_custom": cfg["is_custom"],
            })
        return out

    @api.get("/erp-agents/defaults")
    async def get_defaults(_: dict = Depends(get_current_user)):
        d = await db.oracle_settings.find_one({"_id": "default"}) or {}
        d.pop("_id", None)
        return d

    @api.post("/erp-agents/defaults")
    async def save_defaults(body: OracleDefaultsIn, _: dict = Depends(get_current_user)):
        doc = body.model_dump()
        await db.oracle_settings.update_one({"_id": "default"}, {"$set": doc}, upsert=True)
        return {"ok": True, "defaults": doc}

    @api.get("/erp-agents/my-profile")
    async def get_my_profile(user: dict = Depends(get_current_user)):
        p = await db.user_oracle_profile.find_one({"user_id": user["id"]}, {"_id": 0}) or {}
        has_password = bool(p.get("oracle_password"))
        out = {k: p.get(k, "") for k in DEFAULT_KEYS}
        out["oracle_username"] = p.get("oracle_username", "")
        out["oracle_base_url"] = p.get("oracle_base_url", "")
        # Effective URL = user override or server-wide env fallback (so users see what's live)
        out["effective_base_url"] = p.get("oracle_base_url") or oracle_base
        out["has_password"] = has_password
        out["configured"] = bool(p.get("oracle_username") and (p.get("procurement_bu") or p.get("ledger_name") or p.get("business_unit")))
        return out

    @api.post("/erp-agents/my-profile")
    async def save_my_profile(body: UserOracleProfileIn, user: dict = Depends(get_current_user)):
        existing = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        doc = {k: getattr(body, k) or "" for k in DEFAULT_KEYS}
        doc["oracle_username"] = body.oracle_username or ""
        # Normalise base URL: trim, strip trailing slash, allow blank → fall back to env
        url = (body.oracle_base_url or "").strip().rstrip("/")
        doc["oracle_base_url"] = url
        if body.oracle_password:
            doc["oracle_password"] = enc_secret(body.oracle_password)
        elif existing.get("oracle_password"):
            doc["oracle_password"] = existing["oracle_password"]
        else:
            doc["oracle_password"] = ""
        doc["user_id"] = user["id"]
        doc["updated_at"] = iso(now_utc())
        await db.user_oracle_profile.update_one({"user_id": user["id"]}, {"$set": doc}, upsert=True)
        return {"ok": True,
                "configured": bool(doc["oracle_username"] and (doc["procurement_bu"] or doc["ledger_name"] or doc["business_unit"])),
                "effective_base_url": url or oracle_base}

    @api.post("/erp-agents/test-connection")
    async def test_connection(body: TestConnectionIn, user: dict = Depends(get_current_user)):
        """Probe the user's Oracle Fusion pod with basic auth + a cheap GET.

        Form-level test that lets the user verify their Pod URL + credentials BEFORE
        saving the profile. Any field left blank falls back to the saved profile, and
        finally to the server-wide env. Returns ``{ok, http_status, latency_ms, message,
        base_url, probe_path}``.
        """
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        base_url = ((body.oracle_base_url or "").strip().rstrip("/")
                    or profile.get("oracle_base_url")
                    or oracle_base)
        username = (body.oracle_username or "").strip() or profile.get("oracle_username") or oracle_user
        password = (body.oracle_password or "").strip() or dec_secret(profile.get("oracle_password", "")) or oracle_pass

        if not base_url:
            return {"ok": False, "message": "Oracle Pod URL is empty (no saved profile and no env fallback).",
                    "base_url": "", "http_status": 0, "latency_ms": 0}
        if not username or not password:
            return {"ok": False, "message": "Oracle username or password is empty (provide one or save them in your profile).",
                    "base_url": base_url, "http_status": 0, "latency_ms": 0}

        # Cheap probe: a 1-row invoices GET is light and exists in every Fusion instance.
        probe_path = "/fscmRestApi/resources/11.13.18.05/invoices"
        url = f"{base_url}{probe_path}"
        started = datetime.now(timezone.utc)
        try:
            async with httpx.AsyncClient(timeout=15, verify=False) as cx:
                r = await cx.get(url, auth=(username, password),
                                 params={"limit": 1, "fields": "InvoiceId"},
                                 headers={"Accept": "application/json"})
            latency_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
            if 200 <= r.status_code < 300:
                msg = "Connected. Oracle Fusion responded successfully."
            elif r.status_code == 401:
                msg = "Authentication failed — check your Oracle username and password."
            elif r.status_code == 403:
                msg = "Authenticated but Oracle returned 403 (user lacks REST API access)."
            elif r.status_code == 404:
                msg = "Reached the host but the REST API path returned 404 — verify the Pod URL is correct."
            else:
                msg = f"Oracle responded with HTTP {r.status_code}."
            return {"ok": 200 <= r.status_code < 300, "http_status": r.status_code,
                    "latency_ms": latency_ms, "message": msg, "base_url": base_url,
                    "probe_path": probe_path}
        except httpx.ConnectError as e:
            return {"ok": False, "http_status": 0,
                    "latency_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                    "message": f"Cannot reach the host ({e}). Check the Pod URL and your network.",
                    "base_url": base_url, "probe_path": probe_path}
        except httpx.TimeoutException:
            return {"ok": False, "http_status": 0,
                    "latency_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                    "message": "The request timed out after 15s.",
                    "base_url": base_url, "probe_path": probe_path}
        except Exception as e:
            return {"ok": False, "http_status": 0,
                    "latency_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                    "message": f"Connection test failed: {e}",
                    "base_url": base_url, "probe_path": probe_path}

    # ---------------- Tenant Agent Setup (product_admin only) ----------------
    @api.get("/erp-agents/tenant-config")
    async def get_tenant_config(user: dict = Depends(get_current_user)):
        """List every agent in this tenant — baked-in + custom — with effective config.

        Visible to ``product_admin`` only. Each row shows ``effective`` (the values
        actually used at runtime) and ``override`` (the tenant override doc, if any),
        so the UI can show "Reset to default" for overridden rows.
        """
        _require_product_admin(user)
        tid = _tenant_id(user)
        keys = await _all_agent_keys_for_tenant(tid)
        overrides = {r["agent_key"]: r for r in await db.tenant_agent_config.find(
            {"tenant_id": tid}, {"_id": 0},
        ).to_list(500)}
        out = []
        for k in keys:
            cfg = await _resolve_agent_cfg(tid, k)
            if not cfg:
                continue
            base = AGENT_MAP.get(k) or {}
            out.append({
                "agent_key": k,
                "effective": cfg,
                "override": overrides.get(k),
                "baked_in_default": {
                    "method": base.get("method", ""),
                    "oracle_path": base.get("path", ""),
                    "display_name": base.get("name", ""),
                    "required_hint": base.get("required", ""),
                    "category": base.get("category", "core"),
                } if base else None,
            })
        return out

    @api.put("/erp-agents/tenant-config/{agent_key}")
    async def upsert_tenant_config(agent_key: str, body: TenantAgentConfigIn,
                                    user: dict = Depends(get_current_user)):
        """Upsert a tenant-level override for a baked-in agent. ``product_admin`` only.

        Custom agents are created via ``POST /erp-agents/tenant-config`` instead.
        """
        _require_product_admin(user)
        if agent_key not in AGENT_MAP:
            raise HTTPException(404, "Unknown baked-in agent_key — use POST /erp-agents/tenant-config to create a custom agent.")
        tid = _tenant_id(user)
        doc = body.model_dump(exclude_unset=False)
        doc.update({
            "tenant_id": tid, "agent_key": agent_key,
            "is_custom": False, "updated_at": iso(now_utc()),
            "updated_by": user.get("email", ""),
        })
        await db.tenant_agent_config.update_one(
            {"tenant_id": tid, "agent_key": agent_key},
            {"$set": doc, "$setOnInsert": {"id": new_id(), "created_at": iso(now_utc())}},
            upsert=True,
        )
        return {"ok": True, "effective": await _resolve_agent_cfg(tid, agent_key)}

    @api.post("/erp-agents/tenant-config")
    async def create_custom_agent(body: CustomAgentIn, user: dict = Depends(get_current_user)):
        """Create a brand-new tenant-scoped custom agent. ``product_admin`` only.

        ``agent_key`` must not collide with a baked-in key or an existing custom one
        in this tenant.
        """
        _require_product_admin(user)
        ak = body.agent_key.strip()
        if not ak or not _re.match(r"^[a-z0-9][a-z0-9-]{2,40}$", ak):
            raise HTTPException(400, "agent_key must be 3-40 chars, lowercase letters/digits/hyphens, starting with letter or digit.")
        if ak in AGENT_MAP:
            raise HTTPException(409, "agent_key collides with a baked-in agent.")
        tid = _tenant_id(user)
        if await db.tenant_agent_config.find_one({"tenant_id": tid, "agent_key": ak}):
            raise HTTPException(409, "agent_key already exists for this tenant.")
        doc = body.model_dump()
        doc.update({
            "id": new_id(), "tenant_id": tid, "agent_key": ak,
            "is_custom": True, "category": doc.get("category") or "core",
            "created_at": iso(now_utc()), "updated_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        })
        await db.tenant_agent_config.insert_one(doc)
        return {"ok": True, "effective": await _resolve_agent_cfg(tid, ak)}

    @api.delete("/erp-agents/tenant-config/{agent_key}")
    async def delete_tenant_config(agent_key: str, user: dict = Depends(get_current_user)):
        """Remove a tenant override. For baked-in agents this reverts to defaults;
        for custom agents it deletes the agent entirely."""
        _require_product_admin(user)
        tid = _tenant_id(user)
        res = await db.tenant_agent_config.delete_one({"tenant_id": tid, "agent_key": agent_key})
        if not res.deleted_count:
            raise HTTPException(404, "No tenant override for that agent_key")
        return {"ok": True}

    # ---------------- Per-user agent visibility (product_admin only) ----------------
    @api.get("/erp-agents/admin/users")
    async def list_tenant_users(user: dict = Depends(get_current_user)):
        """List every user in the system (product_admin is the SaaS owner and
        manages all tenants). Includes Oracle profile state, per-user agent
        overrides, and allowed_menus. ``product_admin`` only."""
        _require_product_admin(user)
        users = await db.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", -1).to_list(5000)
        out = []
        for u in users:
            comp = (u.get("company") or "").strip().lower()
            u_tid = "co:" + comp if comp else u["id"]
            profile = await db.user_oracle_profile.find_one({"user_id": u["id"]}, {"_id": 0}) or {}
            overrides = await db.user_agent_overrides.find(
                {"user_id": u["id"]}, {"_id": 0, "agent_key": 1, "enabled": 1},
            ).to_list(500)
            out.append({
                "id": u["id"], "email": u["email"], "name": u.get("name", ""),
                "company": u.get("company", ""), "role": u.get("role", "user"),
                "tenant_id": u_tid,
                "created_at": u.get("created_at"),
                "oracle_profile_configured": bool(profile.get("oracle_username")),
                "oracle_base_url": profile.get("oracle_base_url", ""),
                "agent_overrides": overrides,
                "allowed_menus": u.get("allowed_menus") or default_menus_for_role(u.get("role", "user")),
            })
        return out

    @api.put("/erp-agents/admin/users/{user_id}/agent-overrides/{agent_key}")
    async def set_user_agent_override(user_id: str, agent_key: str, body: UserAgentOverrideIn,
                                       user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        target = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not target:
            raise HTTPException(404, "User not found")
        # Resolve agent config using the target's tenant so the visibility check
        # uses *their* catalog (not the product admin's). product_admin manages
        # all tenants — no cross-tenant guard.
        tcomp = (target.get("company") or "").strip().lower()
        t_tid = "co:" + tcomp if tcomp else target["id"]
        cfg = await _resolve_agent_cfg(t_tid, agent_key)
        if not cfg:
            raise HTTPException(400, "Unknown agent_key")
        await db.user_agent_overrides.update_one(
            {"user_id": user_id, "agent_key": agent_key},
            {"$set": {"enabled": bool(body.enabled), "updated_at": iso(now_utc()),
                      "updated_by": user.get("email", "")}},
            upsert=True,
        )
        return {"ok": True, "enabled": bool(body.enabled)}

    @api.delete("/erp-agents/admin/users/{user_id}/agent-overrides/{agent_key}")
    async def clear_user_agent_override(user_id: str, agent_key: str,
                                         user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        res = await db.user_agent_overrides.delete_one({"user_id": user_id, "agent_key": agent_key})
        if not res.deleted_count:
            raise HTTPException(404, "No override for that user + agent")
        return {"ok": True}

    # ---------------- Main Menu Access Control (product_admin only) ----------------
    @api.get("/erp-agents/menu-catalog")
    async def get_menu_catalog(user: dict = Depends(get_current_user)):
        """Return the list of togglable top-level menu groups + the role-aware
        default selection. Used by the Users & Access drawer."""
        return {"menus": MENU_CATALOG, "defaults_by_role": {
            "product_admin": default_menus_for_role("product_admin"),
            "admin":         default_menus_for_role("admin"),
            "maker":         default_menus_for_role("maker"),
            "checker":       default_menus_for_role("checker"),
            "user":          default_menus_for_role("user"),
        }}

    @api.put("/erp-agents/admin/users/{user_id}/menus")
    async def set_user_menus(user_id: str, body: UserMenusIn,
                              user: dict = Depends(get_current_user)):
        """Replace a user's allowed top-level menus. ``product_admin`` only.
        Validates keys against ``ALL_MENU_KEYS`` to prevent typos."""
        _require_product_admin(user)
        target = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not target:
            raise HTTPException(404, "User not found")
        clean = [m for m in body.menus if m in ALL_MENU_KEYS]
        # If target is a product_admin we never strip the admin console from them;
        # they always retain access to the configuration surface that defines this list.
        if target.get("role") == "product_admin" and "admin" not in clean:
            clean.append("admin")
        await db.users.update_one(
            {"id": user_id},
            {"$set": {"allowed_menus": clean, "menus_updated_at": iso(now_utc()),
                      "menus_updated_by": user.get("email", "")}},
        )
        return {"ok": True, "allowed_menus": clean}

    # ---------------- Role + Invite (product_admin only) ----------------
    @api.put("/erp-agents/admin/users/{user_id}/role")
    async def set_user_role(user_id: str, body: UserRoleIn,
                             user: dict = Depends(get_current_user)):
        """Update a user's role. ``product_admin`` only.

        When promoting to ``product_admin`` we also ensure the admin menu is
        included in their allowed_menus so they don't lock themselves out.
        When demoting from ``product_admin`` we strip the admin menu (unless
        they kept it explicitly via the menu setter)."""
        _require_product_admin(user)
        target = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not target:
            raise HTTPException(404, "User not found")
        if target["id"] == user["id"] and body.role != "product_admin":
            raise HTTPException(400, "Cannot demote yourself")
        new_role = body.role
        update = {"role": new_role, "role_updated_at": iso(now_utc()),
                  "role_updated_by": user.get("email", "")}
        # Keep allowed_menus consistent with role defaults if not already set
        # appropriately (admin menu visibility).
        current_menus = target.get("allowed_menus") or default_menus_for_role(target.get("role", "user"))
        if new_role == "product_admin" and "admin" not in current_menus:
            update["allowed_menus"] = current_menus + ["admin"]
        elif new_role != "product_admin" and "admin" in current_menus:
            update["allowed_menus"] = [m for m in current_menus if m != "admin"]
        await db.users.update_one({"id": user_id}, {"$set": update})
        return {"ok": True, "role": new_role}

    @api.post("/erp-agents/admin/users")
    async def invite_user(body: InviteUserIn, user: dict = Depends(get_current_user)):
        """Create a new user with role, company, and an initial password.
        ``product_admin`` only. Returns the created user (without password hash).
        The product_admin shares the initial password with the invitee manually
        — no email is sent."""
        _require_product_admin(user)
        email = body.email.lower().strip()
        if not email or "@" not in email:
            raise HTTPException(400, "Invalid email")
        if await db.users.find_one({"email": email}):
            raise HTTPException(400, "Email already registered")
        from server import hash_password  # local import to avoid circulars at module load
        role = body.role
        menus = default_menus_for_role(role)
        new_user = {
            "id": new_id(),
            "email": email,
            "name": body.name.strip(),
            "company": (body.company or "").strip(),
            "role": role,
            "allowed_menus": menus,
            "password_hash": hash_password(body.password),
            "created_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        }
        await db.users.insert_one(new_user)
        new_user.pop("password_hash", None)
        new_user.pop("_id", None)
        return {"ok": True, "user": new_user}

    @api.delete("/erp-agents/admin/users/{user_id}")
    async def delete_user(user_id: str, user: dict = Depends(get_current_user)):
        """Delete a user. ``product_admin`` only. Cannot delete yourself."""
        _require_product_admin(user)
        if user_id == user["id"]:
            raise HTTPException(400, "Cannot delete yourself")
        target = await db.users.find_one({"id": user_id}, {"_id": 0, "email": 1})
        if not target:
            raise HTTPException(404, "User not found")
        await db.users.delete_one({"id": user_id})
        # Best-effort cleanup of related data
        await db.user_agent_overrides.delete_many({"user_id": user_id})
        await db.user_oracle_profile.delete_many({"user_id": user_id})
        return {"ok": True, "deleted": target.get("email")}

    # ---------------- LLM Settings (product + tenant, product_admin only) ----------------
    async def _resolve_llm_choice(tid: str, purpose: str) -> dict:
        """Return ``{provider, id, label, api_key}`` for the given purpose.

        Precedence: tenant override > product default > hard-coded LLM_DEFAULTS.
        ``api_key`` is the tenant's BYOK key (Fernet-decrypted) if set, otherwise
        the Emergent universal key. Never raises — always returns *something*
        usable.
        """
        if purpose not in LLM_PURPOSES:
            purpose = "parse"
        tenant = await db.llm_settings.find_one({"_id": f"tenant:{tid}"})
        product = await db.llm_settings.find_one({"_id": "product"})

        choice = (tenant or {}).get(purpose) or (product or {}).get(purpose) or LLM_DEFAULTS[purpose]
        provider, model_id = choice.get("provider"), choice.get("id")
        # Whitelist guard: if product has a whitelist set, and the picked model isn't in it, fall back to defaults
        wl = (product or {}).get("whitelist") or []
        if wl and f"{provider}/{model_id}" not in wl:
            d = LLM_DEFAULTS[purpose]
            provider, model_id = d["provider"], d["id"]

        # BYOK
        api_key = emergent_key
        if tenant and tenant.get("byok_provider") == provider and tenant.get("byok_api_key"):
            api_key = dec_secret(tenant["byok_api_key"]) or emergent_key

        label = (LLM_CATALOG_INDEX.get(f"{provider}/{model_id}") or {}).get("label", model_id)
        return {"provider": provider, "id": model_id, "label": label, "api_key": api_key}

    @api.get("/erp-agents/llm-settings")
    async def get_llm_settings(user: dict = Depends(get_current_user)):
        """Returns product defaults + every tenant override + the model catalog.

        ``product_admin`` only. Tenant overrides carry a ``byok_set`` flag (the
        encrypted key itself is never returned).
        """
        _require_product_admin(user)
        product = await db.llm_settings.find_one({"_id": "product"}) or {}
        tenants = []
        async for t in db.llm_settings.find({"_id": {"$regex": "^tenant:"}}):
            tenants.append({
                "tenant_id": t["_id"].split(":", 1)[1],
                "parse":    t.get("parse"),
                "suggest":  t.get("suggest"),
                "insights": t.get("insights"),
                "byok_provider": t.get("byok_provider", ""),
                "byok_set":      bool(t.get("byok_api_key")),
                "updated_at":    t.get("updated_at"),
            })
        return {
            "catalog": LLM_CATALOG,
            "defaults": LLM_DEFAULTS,
            "product": {
                "parse":    product.get("parse")    or LLM_DEFAULTS["parse"],
                "suggest":  product.get("suggest")  or LLM_DEFAULTS["suggest"],
                "insights": product.get("insights") or LLM_DEFAULTS["insights"],
                "whitelist": product.get("whitelist") or [],
            },
            "tenants": tenants,
        }

    @api.put("/erp-agents/llm-settings/product")
    async def set_product_llm(body: LlmProductSettingsIn,
                                user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        # Validate every provided model exists in the catalog
        for purpose in LLM_PURPOSES:
            choice = getattr(body, purpose)
            if choice and f"{choice.provider}/{choice.id}" not in LLM_CATALOG_INDEX:
                raise HTTPException(400, f"Unknown model for {purpose}: {choice.provider}/{choice.id}")
        if body.whitelist:
            for item in body.whitelist:
                if item not in LLM_CATALOG_INDEX:
                    raise HTTPException(400, f"Unknown whitelist entry: {item}")
        update: dict = {"updated_at": iso(now_utc()), "updated_by": user.get("email", "")}
        for purpose in LLM_PURPOSES:
            c = getattr(body, purpose)
            if c:
                update[purpose] = {"provider": c.provider, "id": c.id}
        if body.whitelist is not None:
            update["whitelist"] = body.whitelist
        await db.llm_settings.update_one({"_id": "product"}, {"$set": update}, upsert=True)
        return {"ok": True}

    @api.put("/erp-agents/llm-settings/tenant/{tenant_id}")
    async def set_tenant_llm(tenant_id: str, body: LlmTenantSettingsIn,
                              user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        for purpose in LLM_PURPOSES:
            choice = getattr(body, purpose)
            if choice and f"{choice.provider}/{choice.id}" not in LLM_CATALOG_INDEX:
                raise HTTPException(400, f"Unknown model for {purpose}: {choice.provider}/{choice.id}")
        update: dict = {"updated_at": iso(now_utc()), "updated_by": user.get("email", "")}
        for purpose in LLM_PURPOSES:
            c = getattr(body, purpose)
            if c:
                update[purpose] = {"provider": c.provider, "id": c.id}
        if body.byok_provider is not None:
            update["byok_provider"] = body.byok_provider
        if body.byok_api_key:
            # Encrypt at rest (reuse the Oracle Fernet helper)
            update["byok_api_key"] = enc_secret(body.byok_api_key)
        elif body.byok_api_key == "":
            # Empty string explicitly clears the stored key
            update["byok_api_key"] = ""
        await db.llm_settings.update_one(
            {"_id": f"tenant:{tenant_id}"}, {"$set": update}, upsert=True,
        )
        return {"ok": True}

    @api.delete("/erp-agents/llm-settings/tenant/{tenant_id}")
    async def clear_tenant_llm(tenant_id: str, user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        res = await db.llm_settings.delete_one({"_id": f"tenant:{tenant_id}"})
        if not res.deleted_count:
            raise HTTPException(404, "No tenant override")
        return {"ok": True}

    # ---------------- Wizard: lookups, agent field schemas, recent values ----------------
    async def _lookup_from_oracle(lookup_key: str, q: str, limit: int,
                                   o_user: str, o_pass: str, o_base: str) -> tuple[list[dict], str]:
        """Hit Oracle Fusion for a lookup. Returns (rows, status). status ∈
        {'ok', 'auth_error', 'network_error', 'oracle_error'}."""
        spec = LOOKUP_CATALOG.get(lookup_key)
        if not spec:
            return [], "oracle_error"
        url = f"{o_base}{spec['path']}"
        params: dict = {"limit": limit, "onlyData": "true"}
        if q:
            params["q"] = f"{spec['q']} LIKE '%{q}%'"
        try:
            async with httpx.AsyncClient(timeout=15, verify=False) as cx:
                r = await cx.get(url, auth=(o_user, o_pass), params=params,
                                 headers={"Accept": "application/json"})
            if r.status_code == 401 or r.status_code == 403:
                return [], "auth_error"
            if r.status_code >= 400:
                return [], "oracle_error"
            data = r.json()
            items = data.get("items") if isinstance(data, dict) else None
            return (items or [])[:limit], "ok"
        except (httpx.ConnectError, httpx.TimeoutException):
            return [], "network_error"
        except Exception:
            return [], "oracle_error"

    async def _lookup_values(lookup_key: str, q: str, limit: int, tid: str,
                              o_user: str, o_pass: str, o_base: str) -> dict:
        """Return ``{rows, source, status}`` where rows is shaped for the UI:
        ``[{value, label, sub}, …]``. Hybrid caching:
          - cache='long'  → 24h Mongo cache (per tenant)
          - cache='short' → 60s Mongo cache (per tenant + q)
        Falls back to cache if Oracle is unreachable.
        """
        spec = LOOKUP_CATALOG.get(lookup_key)
        if not spec:
            raise HTTPException(404, f"Unknown lookup: {lookup_key}")
        ttl_seconds = 86400 if spec["cache"] == "long" else 60
        cache_key = f"{lookup_key}:{tid}:{q.lower()}"
        now = datetime.now(timezone.utc)
        cached = await db.lookup_cache.find_one({"key": cache_key})
        if cached:
            fetched = cached.get("fetched_at")
            # Mongo BSON datetimes come back naive; coerce to UTC for the diff
            if hasattr(fetched, "tzinfo") and fetched.tzinfo is None:
                fetched = fetched.replace(tzinfo=timezone.utc)
            if fetched and (now - fetched).total_seconds() < ttl_seconds:
                return {"rows": cached["rows"], "source": "cache", "status": "ok"}

        items, status = await _lookup_from_oracle(lookup_key, q, limit, o_user, o_pass, o_base)
        rows = [{
            "value": (it.get(spec["id"]) if it.get(spec["id"]) is not None else it.get(spec["label"])),
            "label": str(it.get(spec["label"], "")),
            "sub":   str(it.get(spec["sub"], "")) if spec.get("sub") else "",
        } for it in items if it.get(spec["label"]) is not None]
        if status == "ok":
            await db.lookup_cache.update_one(
                {"key": cache_key},
                {"$set": {"key": cache_key, "lookup_key": lookup_key, "tenant_id": tid,
                          "q": q, "rows": rows, "fetched_at": now}},
                upsert=True,
            )
            return {"rows": rows, "source": "oracle", "status": "ok"}

        # Fallback to stale cache if Oracle is down
        if cached:
            return {"rows": cached["rows"], "source": "stale_cache", "status": status}
        return {"rows": [], "source": "none", "status": status}

    async def _validate_lookup_value(lookup_key: str, value: str, tid: str,
                                       o_user: str, o_pass: str, o_base: str) -> tuple[str, str]:
        """Validate that ``value`` exists in the Oracle lookup.

        Returns ``(status, message)`` where status ∈ {'ok', 'not_found', 'unknown'}.
        Order of checks:
          1. Hit the cache — if exact match, ``ok``
          2. Live Oracle exact-match query — if found, ``ok``; if not, ``not_found``
          3. If Oracle is unreachable → ``unknown`` (treated as warning, not error)
        """
        spec = LOOKUP_CATALOG.get(lookup_key)
        if not spec:
            return "unknown", "Unknown lookup"
        v = str(value).strip()
        if not v:
            return "ok", ""

        # 1. Cache-fast path
        cache_rows = []
        async for c in db.lookup_cache.find({"lookup_key": lookup_key, "tenant_id": tid}, {"_id": 0, "rows": 1}):
            cache_rows.extend(c.get("rows", []))
        if any(r.get("value") == v or str(r.get("label", "")).lower() == v.lower() for r in cache_rows):
            return "ok", ""

        # 2. Live Oracle exact match
        items, status = await _lookup_from_oracle(lookup_key, v, 10, o_user, o_pass, o_base)
        if status == "ok":
            for it in items:
                if it.get(spec["id"]) == v or str(it.get(spec["label"], "")).strip().lower() == v.lower():
                    return "ok", ""
            return "not_found", f"Value not found in Oracle ({lookup_key})"
        return "unknown", f"Could not verify against Oracle ({status})"

    def _validate_field_format(field: dict, value) -> str:
        """Return an error message for format issues, or '' if clean."""
        if value in (None, ""):
            return "This field is required" if field.get("required") else ""
        if field.get("type") == "date":
            if not isinstance(value, str) or not _re.match(r"^\d{4}-\d{2}-\d{2}$", value):
                return "Use date format YYYY-MM-DD"
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                return "Invalid calendar date"
        if field.get("type") == "number":
            try:
                float(str(value).replace(",", ""))
            except (TypeError, ValueError):
                return "Must be a number"
        if field.get("type") == "textarea" and field["name"].endswith("_json"):
            try:
                _json.loads(value) if isinstance(value, str) else value
            except _json.JSONDecodeError as e:
                return f"Invalid JSON: {e.msg}"
        return ""

    @api.post("/erp-agents/attachments/upload")
    async def upload_attachment(file: UploadFile = File(...),
                                 user: dict = Depends(get_current_user)):
        """Upload a PDF or Excel file. Returns ``attachment_id`` to embed in the
        wizard's ``field_values.attachments`` array. The file is held server-side
        until the next agent run, then POSTed to Oracle as a child attachment."""
        fname = file.filename or "unnamed"
        ext = "." + fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext not in ALLOWED_UPLOAD_EXTS:
            raise HTTPException(400, f"Only {sorted(ALLOWED_UPLOAD_EXTS)} files are accepted.")
        content = await file.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File exceeds {MAX_UPLOAD_BYTES // (1024*1024)} MB limit.")
        if file.content_type and file.content_type not in ALLOWED_UPLOAD_MIME:
            # Accept extension-validated files even if browser sent a generic mime
            pass
        doc = {
            "id": new_id(),
            "user_id": user["id"],
            "tenant_id": _tenant_id(user),
            "file_name": fname,
            "content_type": file.content_type or "application/octet-stream",
            "size": len(content),
            "content_b64": base64.b64encode(content).decode("ascii"),
            "created_at": iso(now_utc()),
            "consumed_at": None,
        }
        await db.erp_attachments.insert_one(doc)
        return {
            "attachment_id": doc["id"], "file_name": fname,
            "content_type": doc["content_type"], "size": len(content),
        }

    @api.get("/erp-agents/attachments/{attachment_id}")
    async def get_attachment_meta(attachment_id: str, user: dict = Depends(get_current_user)):
        doc = await db.erp_attachments.find_one(
            {"id": attachment_id, "user_id": user["id"]},
            {"_id": 0, "content_b64": 0},
        )
        if not doc:
            raise HTTPException(404, "Attachment not found")
        return doc

    @api.delete("/erp-agents/attachments/{attachment_id}")
    async def delete_attachment(attachment_id: str, user: dict = Depends(get_current_user)):
        res = await db.erp_attachments.delete_one(
            {"id": attachment_id, "user_id": user["id"]},
        )
        if not res.deleted_count:
            raise HTTPException(404, "Attachment not found")
        return {"ok": True}

    @api.post("/erp-agents/{agent_key}/suggest")
    async def suggest_fields(agent_key: str, body: ErpAgentIn,
                              user: dict = Depends(get_current_user)):
        """Inline autosuggest: parse the free-text prompt with the LLM, extract
        candidate values for the agent's wizard fields, and validate each against
        the live Oracle lookup. Returns ``{suggestions: [{field, label, value,
        validated, source}]}``. Empty when the prompt is too short or no schema.

        Read-only — never writes anything, safe to call on every debounced keystroke.
        """
        if not body.prompt or len(body.prompt.strip()) < 8:
            return {"suggestions": [], "message": ""}
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            return {"suggestions": [], "message": ""}
        schema = AGENT_FIELDS.get(agent_key, [])
        if not schema:
            return {"suggestions": [], "message": ""}

        current = body.field_values or {}
        # Only suggest for fields that are still empty (don't overwrite user picks)
        candidates = [
            f for f in schema
            if f.get("type") != "file" and not current.get(f["name"])
        ]
        if not candidates:
            return {"suggestions": [], "message": ""}

        # Build a compact "schema hint" for the LLM
        if not emergent_key:
            return {"suggestions": [], "message": ""}
        choice = await _resolve_llm_choice(tid, "suggest")
        if not choice.get("api_key"):
            return {"suggestions": [], "message": ""}

        from emergentintegrations.llm.chat import LlmChat, UserMessage
        field_list = "\n".join(
            f"- {f['name']} ({f.get('type','text')}{', lookup=' + f['lookup'] if f.get('lookup') else ''}): {f['label']}"
            for f in candidates
        )
        try:
            session_id = f"suggest-{user['id']}-{agent_key}"
            chat = LlmChat(api_key=choice["api_key"], session_id=session_id,
                           system_message=(
                               "You extract structured field values from a user's free-text prompt for an Oracle Fusion ERP wizard. "
                               "Output ONLY a JSON object: {\"suggestions\": [{\"field\": \"<name>\", \"value\": \"<value>\"}, ...]}. "
                               "Skip fields you can't confidently extract. Dates MUST be YYYY-MM-DD. Numbers MUST be plain digits. "
                               "Don't invent values — only extract what the user actually wrote."
                           )).with_model(choice["provider"], choice["id"])
            user_msg = (
                f"Agent: {cfg['name']}\n"
                f"Empty fields:\n{field_list}\n\n"
                f"User prompt:\n{body.prompt}"
            )
            raw = await chat.send_message(UserMessage(text=user_msg))
            # Strip markdown code fences if present
            txt = (raw or "").strip()
            if txt.startswith("```"):
                txt = _re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=_re.IGNORECASE | _re.DOTALL)
            try:
                parsed = _json.loads(txt)
            except _json.JSONDecodeError:
                # Find the first { ... last } pair as a fallback
                m = _re.search(r"\{.*\}", txt, _re.DOTALL)
                parsed = _json.loads(m.group(0)) if m else {"suggestions": []}
            llm_sugs = parsed.get("suggestions", []) if isinstance(parsed, dict) else []
        except Exception:
            return {"suggestions": [], "message": ""}

        # Validate each suggestion: lookups go through Oracle exact-match;
        # date/number go through the format check.
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base

        out = []
        candidate_map = {f["name"]: f for f in candidates}
        for s in llm_sugs[:10]:
            name = s.get("field"); value = s.get("value")
            if not name or value in (None, "") or name not in candidate_map:
                continue
            f = candidate_map[name]
            validated = "unvalidated"
            if f.get("lookup") and o_base and o_user:
                status, _ = await _validate_lookup_value(f["lookup"], str(value), tid, o_user, o_pass, o_base)
                validated = "ok" if status == "ok" else ("not_found" if status == "not_found" else "unverified")
            elif f.get("type") in ("date", "number"):
                err = _validate_field_format(f, value)
                validated = "ok" if not err else "invalid"
            else:
                validated = "ok"
            out.append({
                "field": name, "label": f["label"], "value": str(value),
                "validated": validated, "type": f.get("type", "text"),
                "lookup": f.get("lookup", ""),
            })
        return {"suggestions": out, "message": ""}

    @api.post("/erp-agents/{agent_key}/validate")
    async def validate_run(agent_key: str, body: ErpAgentIn, user: dict = Depends(get_current_user)):
        """Pre-flight validation of the wizard payload.

        Returns ``{ok, field_errors, field_warnings}`` — main agent doesn't fire the
        Oracle call. Errors block submission; warnings (e.g. "Oracle unreachable")
        only display. Frontend chains: validate → on errors show inline, on
        clean continue to /run.
        """
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            raise HTTPException(404, "Unknown agent")
        schema = AGENT_FIELDS.get(agent_key, [])
        field_values = body.field_values or {}

        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base

        field_errors: dict[str, str] = {}
        field_warnings: dict[str, str] = {}

        for f in schema:
            name = f["name"]
            value = field_values.get(name, "")
            # File-upload fields are validated client-side; backend just trusts the IDs
            if f.get("type") == "file":
                continue
            # 1. Format / required
            fmt_err = _validate_field_format(f, value)
            if fmt_err:
                field_errors[name] = fmt_err
                continue
            # 2. Lookup membership (skip if Oracle is unconfigured)
            if f.get("lookup") and value and o_base and o_user:
                status, msg = await _validate_lookup_value(f["lookup"], value, tid, o_user, o_pass, o_base)
                if status == "not_found":
                    field_errors[name] = msg
                elif status == "unknown":
                    field_warnings[name] = msg

        return {
            "ok": len(field_errors) == 0,
            "field_errors": field_errors,
            "field_warnings": field_warnings,
            "agent_key": agent_key,
        }

    async def _record_recent_value(user_id: str, field_name: str, value, label: str = ""):
        """Append a value to the user's recent list (max 5, most-recent first)."""
        if value in (None, ""):
            return
        doc = await db.user_recent_values.find_one({"user_id": user_id, "field_name": field_name})
        items = (doc or {}).get("items", [])
        items = [i for i in items if i.get("value") != value]
        items.insert(0, {"value": value, "label": label or str(value),
                          "used_at": iso(now_utc())})
        items = items[:5]
        await db.user_recent_values.update_one(
            {"user_id": user_id, "field_name": field_name},
            {"$set": {"user_id": user_id, "field_name": field_name, "items": items}},
            upsert=True,
        )

    @api.get("/erp-agents/agent-fields/{agent_key}")
    async def get_agent_fields(agent_key: str, user: dict = Depends(get_current_user)):
        """Return the wizard field schema for an agent plus user-defaults + recent values."""
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            raise HTTPException(404, "Unknown agent")
        fields = AGENT_FIELDS.get(agent_key, [])
        # Per-user recent values for any field that appears
        recent_docs = await db.user_recent_values.find(
            {"user_id": user["id"], "field_name": {"$in": [f["name"] for f in fields]}},
            {"_id": 0},
        ).to_list(50)
        recent_map = {d["field_name"]: d["items"][:5] for d in recent_docs}
        # Tenant default seeds (BU, Ledger, Currency, etc.)
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        tenant = await db.oracle_settings.find_one({"_id": "default"}) or {}
        default_for = {
            "business_unit":  profile.get("business_unit") or tenant.get("business_unit") or "",
            "procurement_bu": profile.get("procurement_bu") or tenant.get("procurement_bu") or "",
            "legal_employer": profile.get("legal_employer") or tenant.get("legal_employer") or "",
            "ledger_name":    profile.get("ledger_name") or tenant.get("ledger_name") or "",
            "currency":       profile.get("default_currency") or tenant.get("default_currency") or "USD",
            "country":        profile.get("default_country") or tenant.get("default_country") or "US",
        }
        enriched = []
        for f in fields:
            seed = default_for.get(f["name"])  # Match on field NAME
            enriched.append({
                **f,
                "recent": recent_map.get(f["name"], []),
                "tenant_default": seed or f.get("default", ""),
            })
        return {
            "agent_key": agent_key, "agent_name": cfg["name"],
            "fields": enriched,
            "lookup_specs": {k: {"create_agent": v.get("create_agent")} for k, v in LOOKUP_CATALOG.items()},
        }

    @api.get("/erp-agents/lookups/{lookup_key}")
    async def lookup_values_endpoint(lookup_key: str, q: str = "", limit: int = 20,
                                      user: dict = Depends(get_current_user)):
        """Searchable Oracle-backed dropdown source. Falls back to stale cache when
        Oracle is unreachable."""
        if lookup_key not in LOOKUP_CATALOG:
            raise HTTPException(404, f"Unknown lookup: {lookup_key}")
        tid = _tenant_id(user)
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        if not o_base or not o_user:
            return {"rows": [], "source": "unconfigured", "status": "unconfigured",
                    "message": "Set up your Oracle profile to enable live lookups."}
        return await _lookup_values(lookup_key, q.strip(), min(limit, 50), tid, o_user, o_pass, o_base)

    @api.get("/erp-agents/recent-values/{field_name}")
    async def get_recent_values(field_name: str, user: dict = Depends(get_current_user)):
        doc = await db.user_recent_values.find_one(
            {"user_id": user["id"], "field_name": field_name}, {"_id": 0},
        )
        return {"items": (doc or {}).get("items", [])[:5]}

    @api.post("/erp-agents/{agent_key}/run")
    async def run_agent(agent_key: str, body: ErpAgentIn, user: dict = Depends(get_current_user)):
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            raise HTTPException(404, f"Unknown agent: {agent_key}")
        if not cfg["enabled"] and user.get("role") != "product_admin":
            raise HTTPException(403, "This agent is disabled for your tenant.")
        if user.get("role") != "product_admin":
            disabled = await _user_disabled_keys(user["id"])
            if agent_key in disabled:
                raise HTTPException(403, "This agent is disabled for your user account.")

        tenant = await db.oracle_settings.find_one({"_id": "default"}) or {}
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        defaults = {k: (profile.get(k) or tenant.get(k) or "") for k in DEFAULT_KEYS}

        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        if not o_base or not o_user:
            return {"status": "unconfigured", "message": "Oracle Fusion credentials not configured. Set up your Oracle profile or backend/.env."}

        # ============ Wizard: structured field collection ============
        schema = AGENT_FIELDS.get(agent_key, [])
        field_values = body.field_values or {}
        if schema and not body.force_run:
            # Missing required fields → ask the user for them
            missing = []
            for f in schema:
                if f.get("type") == "file":
                    continue  # File uploads are optional + validated client-side
                v = field_values.get(f["name"], "")
                if f.get("required") and (v in (None, "")):
                    missing.append(f["name"])
            if missing:
                return {
                    "status": "needs_input",
                    "agent_key": agent_key,
                    "agent_name": cfg["name"],
                    "missing_fields": missing,
                    "field_values": field_values,
                    "message": f"Please provide {len(missing)} more field(s) to run this agent.",
                }

        # If the wizard supplied structured values, persist them as 'recent' for next time.
        for name, val in field_values.items():
            await _record_recent_value(user["id"], name, val)

        # Build the LLM prompt: original free-text + structured values (helps the LLM produce
        # a precise Oracle payload).
        merged_prompt = body.prompt or ""
        if field_values:
            extra = "\n".join(f"  - {k}: {v}" for k, v in field_values.items() if v not in (None, ""))
            if extra:
                merged_prompt = (merged_prompt + "\n\nStructured field values:\n" + extra).strip()

        rag_text = await _rag_context(tid, agent_key)
        parsed = await llm_parse(cfg, merged_prompt, defaults, rag_text, tid=tid)
        if "error" in parsed:
            return {"status": "llm_error", "message": parsed["error"], "parsed": parsed}
        # Pass any uploaded attachments through to the Oracle child-attachment step.
        att_ids = field_values.get("attachments") if field_values else None
        if att_ids:
            if isinstance(att_ids, str):
                att_ids = [att_ids]
            parsed["attachment_ids"] = att_ids
        return await _execute_with_payload(agent_key, cfg, merged_prompt, parsed, user,
                                            o_user, o_pass, tid, o_base=o_base, source="prompt")

    async def _post_attachments_to_oracle(agent_key: str, parent_id: str,
                                            attachment_ids: list, user: dict,
                                            o_user: str, o_pass: str, base_url: str,
                                            parent_path: str) -> list:
        """For agents that support file attachments, POST each uploaded file to
        Oracle's child attachments resource. Returns a list of per-file results.
        """
        spec = ATTACHMENT_SUPPORT.get(agent_key)
        if not spec or not parent_id or not attachment_ids:
            return []
        results = []
        url = f"{base_url}{parent_path}/{parent_id}/{spec['child']}"
        headers = {"Content-Type": "application/vnd.oracle.adf.resourceitem+json", "Accept": "application/json"}
        async with httpx.AsyncClient(timeout=60, verify=False) as cx:
            for aid in attachment_ids:
                doc = await db.erp_attachments.find_one(
                    {"id": aid, "user_id": user["id"]},
                )
                if not doc:
                    results.append({"attachment_id": aid, "status": "missing"})
                    continue
                payload = {
                    "FileName": doc["file_name"],
                    "Title": doc["file_name"],
                    "DatatypeCode": "FILE",
                    "CategoryName": "MISC",
                    "FileContents": doc["content_b64"],
                    "ContentType": doc["content_type"],
                }
                try:
                    r = await cx.post(url, auth=(o_user, o_pass), headers=headers, json=payload)
                    results.append({
                        "attachment_id": aid, "file_name": doc["file_name"],
                        "http_status": r.status_code,
                        "status": "ok" if 200 <= r.status_code < 300 else "oracle_error",
                        "preview": r.text[:300],
                    })
                    if 200 <= r.status_code < 300:
                        await db.erp_attachments.update_one(
                            {"id": aid},
                            {"$set": {"consumed_at": iso(now_utc()),
                                      "parent_agent_key": agent_key,
                                      "parent_record_id": parent_id}},
                        )
                except Exception as e:
                    results.append({"attachment_id": aid, "file_name": doc["file_name"],
                                    "status": "network_error", "message": str(e)})
        return results

    async def _execute_with_payload(agent_key: str, cfg: dict, prompt: str,
                                     parsed: dict, user: dict,
                                     o_user: str, o_pass: str, tid: str,
                                     o_base: str = "", source: str = "prompt") -> dict:
        """Send a parsed Oracle payload to Fusion, persist the result + run insights + email.

        Shared by ``run_agent`` (LLM-parsed) and ``replay_saved_query`` (cached payload).
        ``o_base`` is the effective Fusion base URL (per-user override or env fallback).
        """
        base_url = o_base or oracle_base
        url = f"{base_url}{cfg['path']}"
        auth = (o_user, o_pass)
        headers = {"Content-Type": "application/vnd.oracle.adf.resourceitem+json", "Accept": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=30, verify=False) as cx:
                if cfg["method"] == "GET":
                    params = {k: v for k, v in parsed.items() if k in ("q", "fields", "limit", "offset", "orderBy") and v}
                    if "limit" not in params:
                        params["limit"] = 25
                    r = await cx.get(url, auth=auth, params=params)
                else:
                    r = await cx.post(url, auth=auth, headers=headers, json=parsed)
            body_text = r.text[:4000]
            try:
                data = r.json()
            except Exception:
                data = {"raw": body_text}

            oracle_record_id = _extract_oracle_id(data) if r.status_code < 400 else ""
            summary = _summarize_record(agent_key, parsed, oracle_record_id)

            # Push file attachments to the Oracle child resource for supported agents.
            attachment_ids = parsed.pop("attachment_ids", None) if isinstance(parsed, dict) else None
            attachment_results = []
            if (r.status_code < 400 and oracle_record_id and attachment_ids
                    and agent_key in ATTACHMENT_SUPPORT):
                attachment_results = await _post_attachments_to_oracle(
                    agent_key, oracle_record_id, attachment_ids, user,
                    o_user, o_pass, base_url, cfg["path"],
                )

            insights = None
            if r.status_code < 400 and agent_key in INSIGHT_AGENTS:
                insights = await _llm_insights(agent_key, prompt, data, tid=tid)

            email_result = None
            if (
                r.status_code < 400
                and agent_key == "finance-narrative"
                and isinstance(parsed, dict)
                and isinstance(parsed.get("recipient_email"), str)
                and "@" in parsed["recipient_email"]
            ):
                email_result = _send_narrative_email(
                    parsed["recipient_email"], cfg["name"], prompt, insights, data
                )

            await db.erp_records.insert_one({
                "id": new_id(),
                "tenant_id": tid,
                "agent_key": agent_key,
                "agent_name": cfg["name"],
                "method": cfg["method"],
                "prompt": prompt,
                "parsed_payload": parsed,
                "oracle_status": r.status_code,
                "oracle_record_id": oracle_record_id,
                "oracle_response_preview": body_text[:1000],
                "insights": insights,
                "email_result": email_result,
                "summary": summary,
                "source": source,
                "created_at": iso(now_utc()),
                "created_by": user.get("email", ""),
            })
            # Also persist to the per-agent collection so the Vakuai Database
            # Explorer surfaces a dedicated table for each agent. Best-effort —
            # never fail the user-facing request on a logging issue.
            try:
                from seed_collections import _agent_collection_name
                await db[_agent_collection_name(agent_key)].insert_one({
                    "id": new_id(),
                    "tenant_id": tid,
                    "agent_key": agent_key,
                    "agent_name": cfg["name"],
                    "category": cfg.get("category", "core"),
                    "method": cfg["method"],
                    "path": cfg["path"],
                    "prompt": prompt,
                    "parsed_payload": parsed,
                    "oracle_status": r.status_code,
                    "oracle_record_id": oracle_record_id,
                    "oracle_response_preview": body_text[:1000],
                    "insights": insights,
                    "summary": summary,
                    "source": source,
                    "_demo": False,
                    "created_at": iso(now_utc()),
                    "created_by": user.get("email", ""),
                })
            except Exception:
                pass
            return {"status": "ok" if r.status_code < 400 else "oracle_error",
                    "http_status": r.status_code, "parsed_payload": parsed, "oracle_response": data,
                    "insights": insights,
                    "email_result": email_result,
                    "attachment_results": attachment_results,
                    "summary": summary, "oracle_record_id": oracle_record_id}
        except Exception as e:
            return {"status": "network_error", "message": str(e), "parsed_payload": parsed}

    @api.get("/erp-agents/records")
    async def list_records(agent_key: Optional[str] = None, limit: int = 50,
                           user: dict = Depends(get_current_user)):
        """List ERP records for the current tenant (company-level if set on the user, else user.id).

        Returns the data captured from prior agent runs — used for history UIs and
        as the source for the RAG context injected on subsequent runs.
        """
        q = {"tenant_id": _tenant_id(user)}
        if agent_key:
            tid = _tenant_id(user)
            cfg = await _resolve_agent_cfg(tid, agent_key)
            if not cfg:
                raise HTTPException(400, "Unknown agent_key")
            q["agent_key"] = agent_key
        return await db.erp_records.find(q, {"_id": 0}).sort("created_at", -1).limit(min(limit, 500)).to_list(min(limit, 500))

    @api.delete("/erp-agents/records/{rid}")
    async def delete_record(rid: str, user: dict = Depends(get_current_user)):
        res = await db.erp_records.delete_one({"id": rid, "tenant_id": _tenant_id(user)})
        if not res.deleted_count:
            raise HTTPException(404, "Record not found")
        return {"ok": True}

    # ---------------- Saved Queries ----------------
    @api.post("/erp-agents/saved-queries")
    async def save_query(body: dict, user: dict = Depends(get_current_user)):
        """Star a successful run as a saved query for one-click replay.

        Expects ``{agent_key, label, prompt, parsed_payload}``. Tenant-scoped.
        Replay later via POST /api/erp-agents/saved-queries/{id}/replay.
        """
        agent_key = body.get("agent_key")
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key) if agent_key else None
        if not cfg:
            raise HTTPException(400, "Unknown agent_key")
        label = (body.get("label") or "").strip()[:120]
        prompt = (body.get("prompt") or "").strip()
        parsed = body.get("parsed_payload")
        if not label or not prompt or not isinstance(parsed, dict):
            raise HTTPException(400, "label, prompt, and parsed_payload (object) are required")
        doc = {
            "id": new_id(),
            "tenant_id": tid,
            "agent_key": agent_key,
            "agent_name": cfg["name"],
            "label": label,
            "prompt": prompt,
            "parsed_payload": parsed,
            "run_count": 0,
            "last_run_at": None,
            "created_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        }
        await db.erp_saved_queries.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.get("/erp-agents/saved-queries")
    async def list_saved_queries(agent_key: Optional[str] = None,
                                 user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tenant_id(user)}
        if agent_key:
            cfg = await _resolve_agent_cfg(q["tenant_id"], agent_key)
            if not cfg:
                raise HTTPException(400, "Unknown agent_key")
            q["agent_key"] = agent_key
        return await db.erp_saved_queries.find(q, {"_id": 0}).sort("created_at", -1).limit(200).to_list(200)

    @api.delete("/erp-agents/saved-queries/{sid}")
    async def delete_saved_query(sid: str, user: dict = Depends(get_current_user)):
        res = await db.erp_saved_queries.delete_one({"id": sid, "tenant_id": _tenant_id(user)})
        if not res.deleted_count:
            raise HTTPException(404, "Saved query not found")
        return {"ok": True}

    @api.post("/erp-agents/saved-queries/{sid}/replay")
    async def replay_saved_query(sid: str, user: dict = Depends(get_current_user)):
        """Replay a saved query using its cached parsed_payload (skips the LLM parse step)."""
        tid = _tenant_id(user)
        saved = await db.erp_saved_queries.find_one({"id": sid, "tenant_id": tid})
        if not saved:
            raise HTTPException(404, "Saved query not found")

        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        if not o_base or not o_user:
            return {"status": "unconfigured",
                    "message": "Oracle Fusion credentials not configured."}

        cfg = await _resolve_agent_cfg(tid, saved["agent_key"])
        if not cfg:
            raise HTTPException(400, "Saved query references an unknown agent.")
        result = await _execute_with_payload(
            saved["agent_key"], cfg, saved["prompt"], saved["parsed_payload"],
            user, o_user, o_pass, tid, o_base=o_base, source=f"saved_query:{sid}",
        )
        await db.erp_saved_queries.update_one(
            {"id": sid, "tenant_id": tid},
            {"$set": {"last_run_at": iso(now_utc())}, "$inc": {"run_count": 1}},
        )
        return {**result, "saved_query_id": sid, "replayed": True}

    # ---------------- Schedules ----------------
    @api.post("/erp-agents/schedules")
    async def create_schedule(body: ScheduleIn, user: dict = Depends(get_current_user)):
        """Create a schedule that will replay a saved query on a daily/weekly/monthly cadence."""
        tid = _tenant_id(user)
        saved = await db.erp_saved_queries.find_one({"id": body.saved_query_id, "tenant_id": tid})
        if not saved:
            raise HTTPException(400, "saved_query_id not found for this tenant")
        nxt = _next_run(body.cadence, body.day_of_week or 0, body.day_of_month or 1, body.hour_utc)
        doc = {
            "id": new_id(),
            "tenant_id": tid,
            "saved_query_id": body.saved_query_id,
            "agent_key": saved["agent_key"],
            "label": saved["label"],
            "cadence": body.cadence,
            "day_of_week": body.day_of_week or 0,
            "day_of_month": body.day_of_month or 1,
            "hour_utc": body.hour_utc,
            "enabled": bool(body.enabled),
            "owner_user_id": user["id"],
            "owner_email": user.get("email", ""),
            "last_run_at": None,
            "last_status": None,
            "next_run_at": iso(nxt),
            "run_count": 0,
            "created_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        }
        await db.erp_schedules.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.get("/erp-agents/schedules")
    async def list_schedules(saved_query_id: Optional[str] = None,
                              user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tenant_id(user)}
        if saved_query_id:
            q["saved_query_id"] = saved_query_id
        return await db.erp_schedules.find(q, {"_id": 0}).sort("next_run_at", 1).to_list(500)

    @api.delete("/erp-agents/schedules/{sid}")
    async def delete_schedule(sid: str, user: dict = Depends(get_current_user)):
        res = await db.erp_schedules.delete_one({"id": sid, "tenant_id": _tenant_id(user)})
        if not res.deleted_count:
            raise HTTPException(404, "Schedule not found")
        return {"ok": True}

    @api.post("/erp-agents/schedules/{sid}/toggle")
    async def toggle_schedule(sid: str, user: dict = Depends(get_current_user)):
        sched = await db.erp_schedules.find_one({"id": sid, "tenant_id": _tenant_id(user)})
        if not sched:
            raise HTTPException(404, "Schedule not found")
        new_enabled = not bool(sched.get("enabled"))
        await db.erp_schedules.update_one(
            {"id": sid}, {"$set": {"enabled": new_enabled}},
        )
        return {"ok": True, "enabled": new_enabled}

    async def _run_one_schedule(s: dict, now: datetime) -> dict:
        """Execute a single schedule doc and advance its bookkeeping fields.

        Returns ``{schedule_id, status, next_run_at?}``. Idempotent at the
        schedule level — even if called twice, ``next_run_at`` is recomputed
        from "now", so subsequent ticks won't double-fire.
        """
        saved = await db.erp_saved_queries.find_one(
            {"id": s["saved_query_id"], "tenant_id": s["tenant_id"]}, {"_id": 0},
        )
        if not saved:
            await db.erp_schedules.update_one(
                {"id": s["id"]},
                {"$set": {"last_status": "saved_query_missing", "last_run_at": iso(now)}},
            )
            return {"schedule_id": s["id"], "status": "saved_query_missing"}
        owner = await db.users.find_one({"id": s["owner_user_id"]}, {"_id": 0})
        if not owner:
            await db.erp_schedules.update_one(
                {"id": s["id"]},
                {"$set": {"last_status": "owner_missing", "last_run_at": iso(now)}},
            )
            return {"schedule_id": s["id"], "status": "owner_missing"}

        profile = await db.user_oracle_profile.find_one({"user_id": owner["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        status = "unconfigured"
        if o_base and o_user:
            cfg = await _resolve_agent_cfg(s["tenant_id"], saved["agent_key"])
            if cfg:
                result = await _execute_with_payload(
                    saved["agent_key"], cfg, saved["prompt"], saved["parsed_payload"],
                    owner, o_user, o_pass, s["tenant_id"], o_base=o_base, source=f"schedule:{s['id']}",
                )
                status = result.get("status", "unknown")
                await db.erp_saved_queries.update_one(
                    {"id": s["saved_query_id"], "tenant_id": s["tenant_id"]},
                    {"$set": {"last_run_at": iso(now)}, "$inc": {"run_count": 1}},
                )
            else:
                status = "unknown_agent"

        nxt = _next_run(s["cadence"], s.get("day_of_week", 0),
                        s.get("day_of_month", 1), s.get("hour_utc", 8), from_dt=now)
        await db.erp_schedules.update_one(
            {"id": s["id"]},
            {
                "$set": {"last_run_at": iso(now), "last_status": status, "next_run_at": iso(nxt)},
                "$inc": {"run_count": 1},
            },
        )
        return {"schedule_id": s["id"], "status": status, "next_run_at": iso(nxt)}

    async def _run_due_schedules_impl() -> dict:
        """Find every enabled schedule whose ``next_run_at`` is in the past and replay it."""
        now = datetime.now(timezone.utc)
        cutoff = iso(now)
        due = await db.erp_schedules.find(
            {"enabled": True, "next_run_at": {"$lte": cutoff}},
            {"_id": 0},
        ).limit(50).to_list(50)
        ran = [await _run_one_schedule(s, now) for s in due]
        return {"scanned_at": iso(now), "due_count": len(due), "ran": ran}

    @api.post("/erp-agents/schedules/run-due")
    async def run_due_schedules(_: dict = Depends(get_current_user)):
        """HTTP-callable trigger for the same tick the background task runs every 60s."""
        return await _run_due_schedules_impl()

    @api.post("/erp-agents/schedules/{sid}/run-now")
    async def run_schedule_now(sid: str, user: dict = Depends(get_current_user)):
        """Replay one specific schedule immediately, regardless of ``next_run_at``.

        Tenant-scoped: 404 if the schedule isn't owned by the caller's tenant.
        """
        s = await db.erp_schedules.find_one(
            {"id": sid, "tenant_id": _tenant_id(user)}, {"_id": 0},
        )
        if not s:
            raise HTTPException(404, "Schedule not found")
        return await _run_one_schedule(s, datetime.now(timezone.utc))

    return _run_due_schedules_impl


"""Static catalogs for the ERP AI agents — agent definitions, field schemas,
LLM model catalog, lookup configurations, attachment metadata, and menu access
control. Pure data and small helpers, no FastAPI / Mongo dependencies."""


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
    {"provider": "watsonx",   "id": "allam-1-13b-instruct",       "label": "ALLaM 13B (Arabic)", "tier": "balanced", "model_id": "sdaia/allam-1-13b-instruct"},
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
    "inventory_orgs":    {"path": "/fscmRestApi/resources/11.13.18.05/inventoryOrganizations", "q": "OrganizationName", "id": "OrganizationCode", "label": "OrganizationName", "sub": "OrganizationCode", "cache": "long"},
    "subinventories":    {"path": "/fscmRestApi/resources/11.13.18.05/subinventories",         "q": "SecondaryInventoryName", "id": "SecondaryInventoryName", "label": "SecondaryInventoryName", "sub": "OrganizationCode", "cache": "long"},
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


# ---- Main Menu Access Control ------------------------------------------------
# Top-level sidebar groups that can be toggled per user. Keep this in sync with
# AppLayout.jsx where the same keys are used to gate sidebar rendering.
MENU_CATALOG = [
    {"key": "admin",              "label": "Admin Console",        "product_admin_only": True},
    {"key": "vakuai_db",          "label": "Vakuai Database",      "product_admin_only": True},
    {"key": "erp_agents",         "label": "ERP AI Agents",        "product_admin_only": False},
    {"key": "p2p_compliance",     "label": "P2P Compliance",       "product_admin_only": False},
    {"key": "epm",                "label": "EPM",                  "product_admin_only": False},
    {"key": "consolidation",      "label": "Financial Consolidation",    "product_admin_only": False},
    {"key": "epbcs",              "label": "Planning & Budgeting (EPBCS)", "product_admin_only": False},
    {"key": "reporting_agent",    "label": "Reporting Agent",      "product_admin_only": False},
    {"key": "commodity",          "label": "Commodity Asset Management", "product_admin_only": False},
    {"key": "fin_analyzer",       "label": "Financial Analyzer",   "product_admin_only": False},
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


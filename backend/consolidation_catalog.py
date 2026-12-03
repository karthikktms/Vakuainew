"""Static catalog for the Consolidation module: dimension seeds, the 67 Balance
Sheet/Income Statement line items, BS/IS structure, JV & approval-workflow
status tables, and the generic Notes/Dataform templates (opening/movement/
closing engine) used by every DF-xx and Note screen."""

# ---- Standard dimension members (seeded once, not user "entities") --------
STANDARD_SCENARIOS = [("ACT", "Actual"), ("BUD", "Budget")]
STANDARD_VERSIONS = [("WKG", "Working"), ("SUB", "Submitted"), ("APP", "Approved")]
STANDARD_DATA_SOURCES = {
    "parent": ("TOTAL_DS", "Total Data Source"),
    "children": [("SRC_DATA", "Source Data"), ("DATA_INPUT", "Data Input"), ("JOURNAL_INPUT", "Journal Input")],
}
STANDARD_MOVEMENTS = {
    "parent": ("MOVEMENT", "Movement"),
    "children": [("OPENING_BAL", "Opening Balance"), ("CLOSING_BAL", "Closing Balance")],
}
ACCOUNT_TYPES = ["Asset", "Liability", "Equity", "Income", "Expense"]

PERIODS_12 = ["Year", "H1", "Q1", "Jan", "Feb", "Mar", "Q2", "Apr", "May", "Jun",
              "H2", "Q3", "Jul", "Aug", "Sep", "Q4", "Oct", "Nov", "Dec", "Year Total"]
PERIODS_13 = ["Year", "H1", "Q1", "Jan", "Feb", "Mar", "Q2", "Apr", "May", "Jun",
              "H2", "Q3", "Jul", "Aug", "Sep", "Q4", "Oct", "Nov", "Dec", "Adj"]
MONTH_PERIODS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

JV_ACTIONS_BY_STATUS = {
    "new": ["save", "print"],
    "saved": ["submit", "delete", "history", "print"],
    "submitted": ["approve", "reject", "history", "print"],
    "approved": ["post", "reject", "history", "print"],
    "posted": ["unpost", "history", "print"],
    "rejected": ["edit", "submit", "delete", "history", "print"],
    "unposted": ["edit", "submit", "delete", "history", "print"],
}

CONS_SLA_STATUSES = ["not_started", "working", "submitted", "under_review",
                      "rejected", "request_clarification", "approved"]
CONS_WORKFLOW_ACTIONS_BY_STATUS = {
    "not_started": ["take_ownership", "submit"],
    "working": ["submit", "take_ownership"],
    "submitted": ["approve", "reject", "request_clarification", "reassign"],
    "under_review": ["approve", "reject", "request_clarification", "reassign"],
    "rejected": ["submit", "reassign", "take_ownership"],
    "request_clarification": ["submit", "reassign"],
    "approved": ["promote"],
}

# ---- 67 Balance Sheet / Income Statement line items (Account Mapping LOV) --
FS_LINE_ITEMS = [
    (1, "Property, plant and equipment"), (2, "Intangible assets"), (3, "Right of use of assets"),
    (4, "Investment properties"), (5, "Goodwill"), (6, "Investment in equity at fair value"),
    (7, "Investment in Subsidiaries"), (8, "Investment in Associate & Joint Venture"),
    (9, "Investment securities"), (10, "Islamic financing assets"), (11, "Biological assets"),
    (12, "Retention receivable"), (13, "Inventories"), (14, "Trade and other receivables"),
    (15, "Due from related parties"), (16, "Investment securities"), (17, "Islamic financing assets – current"),
    (18, "Wakala deposits with islamic financial institutions"), (19, "Cash and bank balances"),
    (20, "Assets held for sale"), (21, "Share capital"), (22, "Statutory reserve"), (23, "Restricted reserve"),
    (24, "Shareholders' account"), (25, "Contributed capital"),
    (26, "Property, plant and equipment revaluation reserve"), (27, "Investment Revaluation Reserve"),
    (28, "General reserve"), (29, "Owners' subordinated loan"), (30, "Currency translation reserve"),
    (31, "Reserves of a disposal group held for sale"), (32, "Retained earnings"),
    (33, "Provisions for employees' end of service benefit"), (34, "Bank borrowings"),
    (35, "Derivative financial instruments"), (36, "Lease liabilities - Non Current"),
    (37, "Bank borrowings – current"), (38, "Lease liabilities – current"), (39, "Contract liability"),
    (40, "Due to related parties"), (41, "Margins against letter of guarantees"),
    (42, "Derivative financial instruments"), (43, "Trade and other payables"), (44, "Liabilities held for sale"),
    (45, "Revenue"), (46, "Direct costs"),
    (47, "Profit income on investments, deposits, bank balances and Islamic financing assets"),
    (48, "Net fees and commission income"), (49, "Income from investment securities"),
    (50, "Net gain/(loss) on reversal/provision of impairment of financial assets"),
    (51, "General and administrative expenses"), (52, "Other income"), (53, "Finance income"),
    (54, "Finance costs on loans"), (55, "Finance costs on leases"), (56, "Government grant income"),
    (57, "Fair value gain on biological assets"), (58, "Net measurement of derivative financial instrument"),
    (59, "Impairment of goodwill"), (60, "Impairment of PPE"), (61, "Impairment of Intangibles"),
    (62, "Loss on disposal of subsidiary"), (63, "Loss on fair valuation of investment properties"),
    (64, "Depositors share of profit"), (65, "Share of profit/(loss) from associate and JV"),
    (66, "Income Tax"), (67, "Zakat"),
]
FS_LINE_ITEM_LABELS = {n: lbl for n, lbl in FS_LINE_ITEMS}

BS_STRUCTURE = [
    {"key": "noncurrent_assets", "label": "Non-current Assets", "items": list(range(1, 13))},
    {"key": "current_assets", "label": "Current Assets", "items": list(range(13, 21))},
    {"key": "capital_reserves", "label": "Capital and Reserves", "items": list(range(21, 33))},
    {"key": "noncurrent_liabilities", "label": "Non-current Liabilities", "items": [33, 34, 35, 36]},
    {"key": "current_liabilities", "label": "Current Liabilities", "items": list(range(37, 45))},
]
IS_STRUCTURE = [
    {"key": "profit_or_loss", "label": "Profit or Loss", "items": [45, 46]},
    {"key": "other_income_expense", "label": "Other Income and Expenses", "items": list(range(47, 66))},
]

# ============================================================================
# Generic Notes / Dataform engine
#
# Each row: (key, label, type, direction, formula, block)
#   type      : MI | FU | JN | SC | ST | HEADING
#   direction : "increase" | "decrease" | "either" | None
#   formula   : None (manual input) | "OPENING" | "CLOSING"
#               | ("SUM", ["key", "-key", ...])   (+ = add, - = subtract)
#   block     : logical block id — OPENING/CLOSING pairs roll within one block
#
# Columns: either a flat category matrix (``categories``, auto "Total" column)
# or year-comparison (``current`` + read-only ``comparative`` looked up from
# the prior fiscal year's ``current`` column for the same row/period).
# ============================================================================


def _row(key, label, type_, direction=None, formula=None, block="main"):
    return {"key": key, "label": label, "type": type_, "direction": direction, "formula": formula, "block": block}


def _related_party_rows(prefix):
    names = [
        "Private Department of H.H Sheikh Mansour", "Wahat Al Bustan Farms", "Dentro For Investment L.L.C.",
        "Al Bustan Zoological Centre", "Al Bustan Poultry Farms LLC", "Al Bustan Farms LDA Mozambique",
        "Aqua Mart Aquariums Trading", "Al Bustan Farms", "IMCC Investment L.L.C.",
        "Khalidia International Shipping", "Al Bustan Butchery L.L.C", "Nimrod FZE",
        "Pure C S Investments LLC", "Bunya Enterprises - LLC", "Viola Communication LLC",
        "Due from Shareholder - Farhan Malik", "Private office of H.H Sheikh Hazza", "United Food LLC",
        "Al Bustan Goat Farm", "Umniah Facilities Management Services LLC", "Al Bustan Farms Co. L.L.C.",
        "Mangrove Wildlife LLC", "Black Shield Security Services", "Pure Health Medical Supplies L.L.C.",
        "Zaman Lawal Heritage Village", "Al Bustan Sheep Farm", "Al Bustan Farm - Majlis",
        "Stone Wings Fodders L.L.C.", "Almaha Modular Industries LLC.", "Magenta Real Estate Management L.L.C.",
        "Fence International L.L.C.", "Zee Stores LLC.", "Khalidiya International Shipping L.L.C.",
        "Safeer Integrated Systems Company L.L.C.", "Support Services Catering Company L.L.C.",
        "Dar Al Ummah Printing, Publishing and Distribution and Advertising", "Khalidia Intersystem L.L.C",
    ]
    rows = []
    keys = []
    for i, name in enumerate(names):
        k = f"{prefix}_{i}"
        keys.append(k)
        rows.append(_row(k, name, "FU", "increase"))
    rows.append(_row(f"{prefix}_total", "Total", "SC", None, ("SUM", keys)))
    return rows


def _cat_cols(*pairs):
    return [{"key": k, "label": l} for k, l in pairs]


YEAR_COMPARE_COLS = [{"key": "current", "label": "Current Year"}, {"key": "comparative", "label": "Comparative Year", "readonly": True}]

NOTE_TEMPLATES = {
    "DF-04": {
        "title": "Statement of changes in Equity", "note_no": "4",
        "columns": _cat_cols(("share_capital", "Share Capital"), ("statutory_reserve", "Statutory reserve"),
                              ("shareholders_account", "Shareholders Account"), ("restricted_reserves", "Restricted reserves"),
                              ("contributed_capital", "Contributed Capital"), ("ppe_revaluation", "PPE Revaluation Reserve"),
                              ("investment_revaluation", "Investment Revaluation Reserve"), ("general_reserve", "General reserve"),
                              ("owners_subordinated_loan", "Owners' subordinated loan"), ("ctr", "Currency translation reserve"),
                              ("reserves_disposal_group", "Reserves of disposal group held for sale"),
                              ("retained_earnings", "Retained earnings")),
        "add_total": True,
        "rows": [
            _row("balance_1jan", "Balance at 1-Jan", "SC", None, "OPENING"),
            _row("restatement_impact", "Impact of restatement", "MI", "either"),
            _row("restated_balance", "Restated Balance", "SC", None, ("SUM", ["balance_1jan", "restatement_impact"])),
            _row("profit_for_year", "Profit for the year", "FU", "increase"),
            _row("oci", "Other comprehensive income", "FU", "increase"),
            _row("total_comprehensive_income", "Total Comprehensive Income", "SC", None, ("SUM", ["profit_for_year", "oci"])),
            _row("transfer_general_reserve", "Transfer to general reserve", "MI", "either"),
            _row("realized_gain_fvtoci", "Realized gain on sale of FVTOCI investments", "MI", "either"),
            _row("eliminated_disposal_sub", "Eliminated on Disposal of Subsidiary", "MI", "either"),
            _row("dividends_paid", "Dividends paid", "MI", "decrease"),
            _row("nci_new_company", "Non Controlling interest due to formation of new company", "MI", "increase"),
            _row("nci_increase_acquisition", "Increase in NCI due to acquisition of additional shares", "MI", "either"),
            _row("acquisition_additional_interest", "Acquisition of additional interest in subsidiary", "MI", "either"),
            _row("acquisition_rights_issue", "Acquisition of additional interest through right issue", "MI", "either"),
            _row("movement_subordinated_loan", "Net movement in owners' subordinated loan", "MI", "either"),
            _row("transfer_legal_reserve", "Transfer to Legal Reserve", "MI", "either"),
            _row("movement_contributed_capital", "Net Movement in Contributed Capital", "MI", "either"),
            _row("movement_shareholders_account", "Net Movement in Shareholder's Account", "MI", "either"),
            _row("transfer_restricted_reserves", "Transfer To Restricted Reserves Of Subsidiary", "MI", "either"),
            _row("discontinued_operations", "Discontinued operations", "MI", "either"),
            _row("balance_closing", "Balance at the end of the period", "SC", None, "CLOSING"),
        ],
    },
    "DF-05": {
        "title": "Property, plant and equipment", "note_no": "5",
        "columns": _cat_cols(("buildings", "Buildings"), ("leasehold_improvement", "Leasehold improvement"),
                              ("plant_machinery", "Plant and machinery"), ("furniture_fixtures", "Furniture, fixtures & office equipment"),
                              ("motor_vehicles", "Motor vehicles"), ("computers", "Computers"), ("land", "Land"),
                              ("other_assets", "Other assets"), ("asset_under_development", "Asset under development")),
        "add_total": True,
        "rows": [
            _row("heading_cost", "Cost", "HEADING"),
            _row("cost_opening", "At 1 January", "SC", None, "OPENING", "cost"),
            _row("cost_restatement", "Impact of restatement", "MI", "either", None, "cost"),
            _row("cost_additions", "Additions", "MI", "increase", None, "cost"),
            _row("cost_additions_acq", "Additions Due To Acquisition of Subsidiary", "MI", "increase", None, "cost"),
            _row("cost_additions_continued", "Additions From Continued Operations", "MI", "increase", None, "cost"),
            _row("cost_additions_disposal_group", "Additions From Disposal Group", "MI", "increase", None, "cost"),
            _row("cost_disposals", "Disposals", "MI", "decrease", None, "cost"),
            _row("cost_eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease", None, "cost"),
            _row("cost_fx", "Foreign Currency Translation Adjustment", "MI", "either", None, "cost"),
            _row("cost_reclass", "Reclassification", "MI", "either", None, "cost"),
            _row("cost_transfers", "Transfers", "MI", "either", None, "cost"),
            _row("cost_revaluation", "Revaluation during the Year", "MI", "either", None, "cost"),
            _row("cost_writeoff", "Write Off", "MI", "decrease", None, "cost"),
            _row("cost_impairment", "Impairment", "MI", "decrease", None, "cost"),
            _row("cost_held_for_sale", "Assets Held For Sale", "MI", "decrease", None, "cost"),
            _row("cost_related_party", "Net transfer to related parties", "MI", "either", None, "cost"),
            _row("cost_reversal_impairment", "Reversal of impairment", "MI", "increase", None, "cost"),
            _row("cost_closing", "As at period end", "SC", None, "CLOSING", "cost"),
            _row("heading_dep", "Accumulated depreciation", "HEADING"),
            _row("dep_opening", "At 1 January", "SC", None, "OPENING", "dep"),
            _row("dep_restatement", "Impact of restatement", "MI", "either", None, "dep"),
            _row("dep_charge", "Charge For The Year", "MI", "increase", None, "dep"),
            _row("dep_charge_acq", "Charge For The Year Due To Acquisition", "MI", "increase", None, "dep"),
            _row("dep_related_party", "Net Transfer To Related Parties", "MI", "either", None, "dep"),
            _row("dep_charge_continued", "Charge For The Year From Continued Operations", "MI", "increase", None, "dep"),
            _row("dep_charge_disposal_group", "Charge For The Year From Disposal Group", "MI", "increase", None, "dep"),
            _row("dep_eliminated_disposals", "Eliminated On Disposals", "MI", "decrease", None, "dep"),
            _row("dep_eliminated_disposal_sub", "Eliminated On Disposals Of Subsidiary", "MI", "decrease", None, "dep"),
            _row("dep_reclass", "Reclassification", "MI", "either", None, "dep"),
            _row("dep_impairment", "Impairment", "MI", "increase", None, "dep"),
            _row("dep_fx", "Foreign Currency Translation Adjustment", "MI", "either", None, "dep"),
            _row("dep_held_for_sale", "Assets Held For Sale", "MI", "decrease", None, "dep"),
            _row("dep_reversal_impairment", "Reversal of impairment", "MI", "decrease", None, "dep"),
            _row("dep_closing", "As at period end", "SC", None, "CLOSING", "dep"),
            _row("heading_carry", "Carrying amount", "HEADING"),
            _row("carrying_current", "Carrying amount at period end", "SC", None, ("SUM", ["cost_closing", "-dep_closing"]), "carry"),
            _row("carrying_prior", "Carrying amount at prior year end", "SC", None, None, "carry"),
        ],
    },
    "DF-06": {
        "title": "Intangible assets", "note_no": "6",
        "columns": _cat_cols(("software", "Software"), ("other_intangible", "Other Intangible assets")),
        "add_total": True,
        "rows": [
            _row("heading_cost", "Cost", "HEADING"),
            _row("cost_opening", "At 01-Jan", "SC", None, "OPENING", "cost"),
            _row("cost_additions", "Additions", "MI", "increase", None, "cost"),
            _row("cost_additions_acq", "Additions Due To Acquisition Of A Subsidiary", "MI", "increase", None, "cost"),
            _row("cost_impairment", "Impairment", "MI", "decrease", None, "cost"),
            _row("cost_disposals", "Disposals", "MI", "decrease", None, "cost"),
            _row("cost_disposal_sub", "Disposal Of Subsidiary", "MI", "decrease", None, "cost"),
            _row("cost_transfers", "Transfers", "MI", "either", None, "cost"),
            _row("cost_fx", "Foreign Currency Translation Adjustment", "MI", "either", None, "cost"),
            _row("cost_closing", "At period end", "SC", None, "CLOSING", "cost"),
            _row("heading_amort", "Accumulated Amortization", "HEADING"),
            _row("amort_opening", "At 01-Jan", "SC", None, "OPENING", "amort"),
            _row("amort_charge", "Amortisation For The Year", "MI", "increase", None, "amort"),
            _row("amort_impairment", "Impairment", "MI", "increase", None, "amort"),
            _row("amort_additions_acq", "Additions Due To Acquisition Of A Subsidiary", "MI", "increase", None, "amort"),
            _row("amort_disposals", "Disposals", "MI", "decrease", None, "amort"),
            _row("amort_eliminated_disposal_sub", "Eliminated on disposal Of Subsidiary", "MI", "decrease", None, "amort"),
            _row("amort_transfers", "Transfers", "MI", "either", None, "amort"),
            _row("amort_fx", "Foreign Currency Translation Adjustment", "MI", "either", None, "amort"),
            _row("amort_closing", "At period end", "SC", None, "CLOSING", "amort"),
            _row("heading_carry", "Carrying amount", "HEADING"),
            _row("carrying_current", "Carrying amount at period end", "SC", None, ("SUM", ["cost_closing", "-amort_closing"]), "carry"),
            _row("carrying_prior", "Carrying amount at prior year end", "SC", None, None, "carry"),
        ],
    },
    "DF-07": {
        "title": "Right of use asset", "note_no": "7",
        "columns": _cat_cols(("land", "Land"), ("factory_building", "Factory and Building"),
                              ("plant_machinery", "Plant and machinery"), ("motor_vehicles", "Motor vehicles"),
                              ("equipment", "Equipment")),
        "add_total": True,
        "rows": [
            _row("heading_cost", "Cost", "HEADING"),
            _row("cost_opening", "At 01-Jan", "SC", None, "OPENING", "cost"),
            _row("cost_additions", "Additions", "MI", "increase", None, "cost"),
            _row("cost_additions_discontinued", "Additions from discontinued operations", "MI", "increase", None, "cost"),
            _row("cost_lease_mod", "Lease Modification Adjustments", "MI", "either", None, "cost"),
            _row("cost_cancellation", "Cancellation", "MI", "decrease", None, "cost"),
            _row("cost_reclass_held_for_sale", "Reclassified As Disposal Group Held For Sale", "MI", "decrease", None, "cost"),
            _row("cost_impairment", "Impairment", "MI", "decrease", None, "cost"),
            _row("cost_reversal_impairment", "Reversal of impairment", "MI", "increase", None, "cost"),
            _row("cost_eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease", None, "cost"),
            _row("cost_closing", "At period end", "SC", None, "CLOSING", "cost"),
            _row("heading_dep", "Accumulated Depreciation", "HEADING"),
            _row("dep_opening", "At 01-Jan", "SC", None, "OPENING", "dep"),
            _row("dep_charge", "Depreciation charge for the year", "MI", "increase", None, "dep"),
            _row("dep_impairment", "Impairment", "MI", "increase", None, "dep"),
            _row("dep_reversal_impairment", "Reversal of impairment", "MI", "decrease", None, "dep"),
            _row("dep_charge_discontinued", "Depreciation charge from discontinued operations", "MI", "increase", None, "dep"),
            _row("dep_reclass_held_for_sale", "Reclassified As Disposal Group Held For Sale", "MI", "decrease", None, "dep"),
            _row("dep_gain_cancellation", "Gain on cancellation of right of use of asset", "MI", "decrease", None, "dep"),
            _row("dep_eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease", None, "dep"),
            _row("dep_closing", "At period end", "SC", None, "CLOSING", "dep"),
            _row("heading_carry", "Carrying amount", "HEADING"),
            _row("carrying_current", "Carrying amount at period end", "SC", None, ("SUM", ["cost_closing", "-dep_closing"]), "carry"),
            _row("carrying_prior", "Carrying amount at prior year end", "SC", None, None, "carry"),
        ],
    },
    "DF-07L": {
        "title": "Lease liability", "note_no": "7.1", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("additions", "Additions", "MI", "increase"),
            _row("additions_discontinued", "Additions from discontinued operations", "MI", "increase"),
            _row("lease_mod", "Lease Modification Adjustments", "MI", "either"),
            _row("interest_expense_continued", "Interest Expense On Leases from continued operations", "MI", "increase"),
            _row("interest_expense_discontinued", "Interest expense on leases from discontinued operations", "MI", "increase"),
            _row("payments", "Payments", "MI", "decrease"),
            _row("cancellation", "Cancellation", "MI", "decrease"),
            _row("reclass_held_for_sale", "Reclassified As Disposal Group Held For Sale", "MI", "decrease"),
            _row("reversal_impairment", "Reversal of impairment", "MI", "either"),
            _row("eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
            _row("current_portion", "Amounts due for settlement: Within 12 months", "MI", None),
            _row("noncurrent_portion", "Amounts due for settlement: After 12 months", "SC", None, ("SUM", ["closing", "-current_portion"])),
        ],
    },
    "DF-09": {
        "title": "Investment properties", "note_no": "9",
        "columns": _cat_cols(("al_barsha", "Al Barsha First Villas"), ("sky_gardens", "Sky Gardens Apartments"),
                              ("saraya_c37", "Saraya Corniche E12-C37"), ("saraya_c45", "Saraya Corniche E12-C45"),
                              ("al_sofouh", "Al Sofouh First Plot 372-563")),
        "add_total": True,
        "rows": [
            _row("opening", "At 1 January", "SC", None, "OPENING"),
            _row("additions", "Additions During the Year", "MI", "increase"),
            _row("fair_value_gain_loss", "Gain / (loss) on fair valuation of investment properties", "MI", "either"),
            _row("reclass_held_for_sale", "Reclassified as Assets held for sale", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
            _row("heading_info", "Additional information", "HEADING"),
            _row("legal_ownership", "Legal Ownership / Any pledge", "ST"),
            _row("last_valuation_date", "Last valuation date", "ST"),
            _row("valuer_name", "Name of the Valuer", "ST"),
            _row("project_name", "Project Name", "ST"),
        ],
    },
    "DF-10": {
        "title": "Goodwill", "note_no": "10", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("derecognition", "De-Recognition On Disposal Of Subsidiary", "MI", "decrease"),
            _row("balance_before_impairment", "Balance before impairment charge", "SC", None, ("SUM", ["opening", "-derecognition"])),
            _row("impairment_losses", "Impairment Losses", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, ("SUM", ["balance_before_impairment", "-impairment_losses"])),
        ],
    },
    "DF-11A": {
        "title": "Investment in Securities: Quoted", "note_no": "11", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("heading_fvtpl", "FVTPL investments", "HEADING"),
            _row("fvtpl_equity", "Equity Instruments", "FU", "increase"),
            _row("fvtpl_funds", "Investments in Funds", "FU", "increase"),
            _row("fvtpl_reclass", "Reclassified as Assets Held for Sale", "MI", "decrease"),
            _row("heading_amortized", "Amortized Cost debt instruments", "HEADING"),
            _row("amortized_debt", "Amortized Cost debt instruments", "FU", "increase"),
            _row("amortized_reclass", "Reclassified as Asset held for Sale", "MI", "decrease"),
            _row("heading_fvtoci", "FVTOCI investments", "HEADING"),
            _row("fvtoci_equity", "Equity instruments", "FU", "increase"),
            _row("fvtoci_sukuk", "Sukuk", "FU", "increase"),
            _row("fvtoci_reclass", "Reclassified as Asset held for Sale", "MI", "decrease"),
            _row("total_quoted", "Total Quoted", "SC", None, ("SUM", ["fvtpl_equity", "fvtpl_funds", "-fvtpl_reclass",
                 "amortized_debt", "-amortized_reclass", "fvtoci_equity", "fvtoci_sukuk", "-fvtoci_reclass"])),
        ],
    },
    "DF-11B": {
        "title": "Investment in Securities: Unquoted", "note_no": "11", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("heading_fvtpl", "FVTPL investments", "HEADING"),
            _row("fvtpl_equity", "Equity Instruments", "FU", "increase"),
            _row("fvtpl_funds", "Investments in Funds", "FU", "increase"),
            _row("fvtpl_reclass", "Reclassified as Assets Held for Sale", "MI", "decrease"),
            _row("heading_amortized", "Amortized Cost debt instruments", "HEADING"),
            _row("amortized_debt", "Amortized Cost debt instruments", "FU", "increase"),
            _row("amortized_reclass", "Reclassified as Asset held for Sale", "MI", "decrease"),
            _row("heading_fvtoci", "FVTOCI investments", "HEADING"),
            _row("fvtoci_equity", "Equity instruments", "FU", "increase"),
            _row("fvtoci_sukuk", "Sukuk", "FU", "increase"),
            _row("fvtoci_reclass", "Reclassified as Asset held for Sale", "MI", "decrease"),
            _row("total_unquoted", "Total Unquoted", "SC", None, ("SUM", ["fvtpl_equity", "fvtpl_funds", "-fvtpl_reclass",
                 "amortized_debt", "-amortized_reclass", "fvtoci_equity", "fvtoci_sukuk", "-fvtoci_reclass"])),
        ],
    },
    "DF-11C": {
        "title": "Maturity Analysis of Investment Securities", "note_no": "11", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("not_later_1y", "Not Later Than One Year", "MI"),
            _row("later_1_5y", "Later Than One Year But Not Later Than Five Years", "MI"),
            _row("later_5y", "Later Than Five Years", "MI"),
            _row("total", "Total", "SC", None, ("SUM", ["not_later_1y", "later_1_5y", "later_5y"])),
        ],
    },
    "DF-11D": {
        "title": "Movement in Investment Securities (YTD)", "note_no": "11", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("additions", "Additions", "MI", "increase"),
            _row("disposal", "Disposal", "MI", "decrease"),
            _row("gain", "Gain", "MI", "either"),
            _row("impairment_loss", "Impairment Loss", "MI", "decrease"),
            _row("translation_gain_loss", "Translation gain/loss", "MI", "either"),
            _row("reclass_held_for_sale", "Reclassified as Asset held for sale", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-12A": {
        "title": "Islamic Financing Assets: Summary", "note_no": "12", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("heading1", "Islamic financing assets", "HEADING"),
            _row("murabaha", "Murabaha financing", "FU", "increase"),
            _row("ijarah", "Ijarah financing", "FU", "increase"),
            _row("musharaka", "Musharaka financing", "FU", "increase"),
            _row("istisnaa", "Istisna'a financing", "FU", "increase"),
            _row("gross_islamic_financing", "Gross Islamic financing assets", "SC", None, ("SUM", ["murabaha", "ijarah", "musharaka", "istisnaa"])),
            _row("deferred_income", "Deferred income", "FU", "increase"),
            _row("profit_in_suspense", "Profit in suspense", "FU", "increase"),
            _row("net_before_impairment", "Net Islamic financing assets before impairment", "SC", None,
                 ("SUM", ["gross_islamic_financing", "deferred_income", "profit_in_suspense"])),
            _row("loss_allowance", "Loss allowance", "FU", "increase"),
            _row("net_islamic_financing", "Net Islamic financing assets", "SC", None, ("SUM", ["net_before_impairment", "loss_allowance"])),
            _row("reclass_held_for_sale", "Reclassified as Assets Held for Sale", "MI", "decrease"),
            _row("total", "Total Islamic Financing Assets", "SC", None, ("SUM", ["net_islamic_financing", "-reclass_held_for_sale"])),
            _row("heading2", "Ijara maturity analysis", "HEADING"),
            _row("ijara_not_later_1y", "Not Later Than One Year", "MI"),
            _row("ijara_later_1_5y", "Later Than One Year But Not Later Than Five Years", "MI"),
            _row("ijara_later_5y", "Later Than Five Years", "MI"),
            _row("gross_ijara", "Gross Ijara", "SC", None, ("SUM", ["ijara_not_later_1y", "ijara_later_1_5y", "ijara_later_5y"])),
            _row("less_deferred_income", "Less: Deferred income", "FU", "decrease"),
            _row("net_ijara", "Net Ijara", "SC", None, ("SUM", ["gross_ijara", "-less_deferred_income"])),
            _row("heading3", "Net Present Value", "HEADING"),
            _row("npv_not_later_1y", "Not Later Than One Year", "MI"),
            _row("npv_later_1_5y", "Later Than One Year But Not Later Than Five Years", "MI"),
            _row("npv_later_5y", "Later Than Five Years", "MI"),
            _row("total_npv", "Total net present value", "SC", None, ("SUM", ["npv_not_later_1y", "npv_later_1_5y", "npv_later_5y"])),
        ],
    },
    "DF-12B": {
        "title": "Loss Allowance Movement", "note_no": "12", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "FU", None, "OPENING"),
            _row("charge_for_year", "Charge for the year (net of write backs)", "FU", "increase"),
            _row("other_adjustment", "Other Adjustment", "MI", "either"),
            _row("amounts_written_off", "Amounts written off", "MI", "decrease"),
            _row("reclass_held_for_sale", "Reclassified as Assets Held for Sale", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-14": {
        "title": "Inventories: Provision movement", "note_no": "14", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("provision_movement", "Provision movement", "MI", "either"),
            _row("write_off", "Write off", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-15A": {
        "title": "Trade and other receivables: Loss allowance", "note_no": "15", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("charge_reversal", "(Reversal) / Charge during the period / year", "MI", "either"),
            _row("charge_reversal_discontinued", "(Reversal) / Charge from discontinued operations", "MI", "either"),
            _row("write_off", "Write off during the year", "MI", "decrease"),
            _row("reclassification", "Reclassification", "MI", "either"),
            _row("reclass_held_for_sale", "Reclassified as held for sale", "MI", "decrease"),
            _row("eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-15B": {
        "title": "Contract assets: loss allowance", "note_no": "15.1", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("provision_movement", "Provision movement", "MI", "either"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-16": {
        "title": "Cash and cash equivalents: Loss allowance", "note_no": "16", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("provision_movement", "Provision movement", "MI", "either"),
            _row("reclass_held_for_sale", "Reclassified as Assets held for sale", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-17": {
        "title": "Provision for employees' end of service benefit", "note_no": "17", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("provision_acquisition", "Provision From Acquisition Of Subsidiaries", "MI", "increase"),
            _row("charge_for_year", "Charge For The Year", "MI", "increase"),
            _row("paid_during_year", "Paid During The Year", "MI", "decrease"),
            _row("reversal_during_year", "Reversal During The Year", "MI", "decrease"),
            _row("transferred_related_party", "Transferred (To)/From Related Party", "MI", "either"),
            _row("reclass_held_for_sale", "Reclassified as liabilities held for sale", "MI", "decrease"),
            _row("eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-21": {
        "title": "Bank borrowings", "note_no": "21", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("heading1", "Bank borrowings", "HEADING"),
            _row("term_loans", "Term Loans", "MI", "increase"),
            _row("other_bank_borrowings", "Other bank borrowings", "MI", "increase"),
            _row("total_borrowings_summary", "Total", "SC", None, ("SUM", ["term_loans", "other_bank_borrowings"])),
            _row("heading2", "Repayable as follows", "HEADING"),
            _row("current_portion", "Current portion of borrowings", "MI", "increase"),
            _row("noncurrent_portion", "Non-Current borrowings", "MI", "increase"),
            _row("total_repayable", "Total borrowings", "SC", None, ("SUM", ["current_portion", "noncurrent_portion"])),
            _row("heading3", "Movement", "HEADING"),
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("drawdown", "Loans drawdown", "MI", "increase"),
            _row("repaid", "Loans repaid", "MI", "decrease"),
            _row("eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease"),
            _row("transaction_costs", "Transaction costs", "MI", "decrease"),
            _row("amortization_transaction_costs", "Amortizations of transaction costs", "MI", "increase"),
            _row("others", "Others", "MI", "either"),
            _row("reclass_held_for_sale", "Reclassified as liabilities held for sale", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-22": {
        "title": "Revenue disclosures", "note_no": "22", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("heading1", "Revenue", "HEADING"),
            _row("rev_services", "Revenue from services", "FU", "increase"),
            _row("rev_goods", "Revenue from sale of goods", "FU", "increase"),
            _row("rev_hotel", "Revenue from hotel operations", "FU", "decrease"),
            _row("total_revenue", "Total", "SC", None, ("SUM", ["rev_services", "rev_goods", "-rev_hotel"])),
            _row("heading2", "Disaggregation of revenue", "HEADING"),
            _row("rev_over_time", "Over time", "FU", "increase"),
            _row("rev_point_time", "At a point of time", "FU", "increase"),
            _row("total_disagg", "Total", "SC", None, ("SUM", ["rev_over_time", "rev_point_time"])),
            _row("heading3", "Geographical Revenue", "HEADING"),
            _row("rev_within_uae", "Within UAE", "FU", "increase"),
            _row("rev_outside_uae", "Outside UAE", "FU", "increase"),
            _row("total_geo", "Total", "SC", None, ("SUM", ["rev_within_uae", "rev_outside_uae"])),
            _row("heading4", "Unsatisfied Performance obligation", "HEADING"),
            _row("upo_within_1y", "Within one year", "FU", "increase"),
            _row("upo_more_1y", "More than one year", "FU", "increase"),
            _row("total_upo", "Total", "SC", None, ("SUM", ["upo_within_1y", "upo_more_1y"])),
        ],
    },
    "DF-27": {
        "title": "Gain/Loss on disposal of assets", "note_no": "27", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("cost_of_disposal", "Cost of disposal", "SC"),
            _row("cost_disposal_held_for_sale", "Cost of disposal from assets classified as held for sale", "MI", "increase"),
            _row("acc_dep", "Acc. Dep", "SC"),
            _row("acc_dep_held_for_sale", "Acc. Dep from assets classified as held for sale", "MI", "decrease"),
            _row("net_carrying_value", "Net carrying value", "SC", None,
                 ("SUM", ["cost_of_disposal", "cost_disposal_held_for_sale", "-acc_dep", "-acc_dep_held_for_sale"])),
            _row("proceeds_disposal", "Proceeds from disposal", "MI", "increase"),
            _row("proceeds_disposal_held_for_sale", "Proceeds from disposal of assets classified held for sale", "MI", "increase"),
            _row("gain_loss", "Gain/(Loss)", "SC", None,
                 ("SUM", ["proceeds_disposal", "proceeds_disposal_held_for_sale", "-net_carrying_value"])),
        ],
    },
    "DF-28": {
        "title": "Finance Income", "note_no": "28", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "Opening balance", "SC", None, "OPENING"),
            _row("accrued_income", "Accrued income during the period", "MI", "increase"),
            _row("actual_received", "Actual amount received during the period", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-29": {
        "title": "Finance Cost on Loan", "note_no": "29", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "Opening Balance", "SC", None, "OPENING"),
            _row("finance_cost_charged", "Finance cost charged to P&L during the period", "MI", "increase"),
            _row("actual_paid", "Actual amount paid during the year", "MI", "decrease"),
            _row("finance_cost_discontinued", "Finance cost from discontinued operations", "MI", "increase"),
            _row("related_party_adjustment", "Related party adjustment", "MI", "either"),
            _row("actual_paid_discontinued", "Actual amount paid for discontinued operations", "MI", "decrease"),
            _row("reclass_held_for_sale", "Reclassified as liabilities held for sale", "MI", "decrease"),
            _row("eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease"),
            _row("closing", "Closing Balance", "SC", None, "CLOSING"),
        ],
    },
    "DF-30": {
        "title": "Tax and Zakat", "note_no": "30", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "Opening Balance", "SC", None, "OPENING"),
            _row("provision_reversal", "(Provision) / reversal of provision", "MI", "either"),
            _row("fx_adjustment", "Foreign currency exchange adjustment - balance sheet", "MI", "either"),
            _row("paid_off", "Less: paid off during the period", "MI", "decrease"),
            _row("reclass_held_for_sale", "Reclassified as liabilities held for sale", "MI", "decrease"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-33": {
        "title": "Loss allowances movement - IFRS 9", "note_no": "33",
        "columns": _cat_cols(("related_parties", "Related Parties"), ("contract_assets", "Contract assets"),
                              ("contract_costs", "Contract costs"), ("trade_receivables", "Trade Receivables"),
                              ("provision_deposits", "Provision against deposits"), ("others", "Others")),
        "add_total": True,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("charge_reversal", "(Reversal) / Charge during the period / year", "MI", "either"),
            _row("charge_reversal_discontinued", "(Reversal) / Charge from discontinued operations", "MI", "either"),
            _row("write_off", "Write off during the year", "MI", "decrease"),
            _row("reclassification", "Reclassification", "MI", "either"),
            _row("reclass_held_for_sale", "Reclassified as held for sale", "MI", "decrease"),
            _row("eliminated_disposal_sub", "Eliminated on disposal of subsidiary", "MI", "decrease"),
            _row("closing", "As at period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-34": {
        "title": "Biological assets", "note_no": "34", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "At 01-Jan", "SC", None, "OPENING"),
            _row("fair_value_gain_loss", "Fair Value (loss)/gain during the period", "MI", "either"),
            _row("net_sales_purchases", "Net (sales) / Purchases during the period", "MI", "either"),
            _row("closing", "At period end", "SC", None, "CLOSING"),
        ],
    },
    "DF-35": {
        "title": "Derivative Financial Instruments", "note_no": "35", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("opening", "Opening Balance", "SC", None, "OPENING"),
            _row("net_measurement", "Net measurement of derivative financial instruments", "MI", "either"),
            _row("payment", "Payment during the period", "MI", "decrease"),
            _row("closing", "Closing balance", "SC", None, "CLOSING"),
            _row("current_portion", "Derivative financial instruments - Current", "MI"),
            _row("noncurrent_portion", "Derivative financial instruments - Non-Current", "SC", None, ("SUM", ["closing", "-current_portion"])),
        ],
    },
    "DF-36": {
        "title": "Commitment and contingent liabilities", "note_no": "36", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("bank_guarantees", "Bank Guarantees", "MI"),
            _row("capital_commitments", "Capital Commitments", "MI"),
            _row("total", "Total", "SC", None, ("SUM", ["bank_guarantees", "capital_commitments"])),
        ],
    },
    "NOTE-08": {
        "title": "Contract liability", "note_no": "8", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("cl_third", "Contract liabilities – third parties", "FU", "increase"),
            _row("cl_related", "Contract liabilities – related parties", "FU", "increase"),
            _row("advances", "Amounts received in advances from customers", "FU", "increase"),
            _row("total", "Total contract liabilities", "SC", None, ("SUM", ["cl_third", "cl_related", "advances"])),
        ],
    },
    "NOTE-13": {
        "title": "Wakala deposits with islamic financial institutions", "note_no": "13", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("current", "Current", "FU", "increase"),
            _row("loss_allowance", "Loss allowance", "FU", "increase"),
            _row("total1", "Total", "SC", None, ("SUM", ["current", "loss_allowance"])),
            _row("reclass_held_for_sale", "Reclassified as assets held for sale", "FU", "decrease"),
            _row("total2", "Total", "SC", None, ("SUM", ["total1", "-reclass_held_for_sale"])),
        ],
    },
    "NOTE-14": {
        "title": "Inventories", "note_no": "14", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("raw_material", "Raw material", "FU", "increase"),
            _row("finished_goods", "Finished goods held for trading", "FU", "increase"),
            _row("spare_parts", "Spare parts", "FU", "increase"),
            _row("medical_inventory", "Medical inventory held for trading", "FU", "increase"),
            _row("operating_supplies", "Operating supplies", "FU", "increase"),
            _row("food_beverage_tobacco", "Food, beverages and tobacco items", "FU", "increase"),
            _row("spa_inventories", "Spa inventories", "FU", "increase"),
            _row("maintenance_supplies", "Maintenance supplies", "FU", "increase"),
            _row("plants", "Plants", "FU", "increase"),
            _row("oil", "Oil", "FU", "increase"),
            _row("other_consumables", "Other consumables", "FU", "increase"),
            _row("total_before_provision", "Total Inventory Before Provision", "SC", None, ("SUM", [
                "raw_material", "finished_goods", "spare_parts", "medical_inventory", "operating_supplies",
                "food_beverage_tobacco", "spa_inventories", "maintenance_supplies", "plants", "oil", "other_consumables"])),
            _row("provision_obsolescence", "Less: Provision for inventory obsolescence", "FU", "decrease"),
            _row("total_inventory", "Total Inventory", "SC", None, ("SUM", ["total_before_provision", "-provision_obsolescence"])),
        ],
    },
    "NOTE-15": {
        "title": "Trade & Other Receivables", "note_no": "15", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("trade_receivables", "Trade receivables", "FU", "increase"),
            _row("expected_credit_loss", "Less: expected credit loss", "FU", "decrease"),
            _row("net_trade_receivables", "Net trade receivables", "SC", None, ("SUM", ["trade_receivables", "-expected_credit_loss"])),
            _row("contract_assets", "Contract assets", "FU", "increase"),
            _row("contract_costs", "Contract costs", "FU", "increase"),
            _row("accrued_income", "Accrued income", "FU", "increase"),
            _row("margin_other_deposits", "Margin and other deposits", "FU", "increase"),
            _row("prepayments", "Prepayments", "FU", "increase"),
            _row("advances_suppliers", "Advances to suppliers", "FU", "increase"),
            _row("due_from_employees", "Due from employees", "FU", "increase"),
            _row("vat_paid_customer", "VAT paid on behalf of a customer", "FU", "increase"),
            _row("retention_receivables", "Retention Receivables", "FU", "increase"),
            _row("interest_receivable", "Interest Receivable", "FU", "increase"),
            _row("insurance_receivable", "Insurance Receivable", "FU", "increase"),
            _row("other_receivables", "Other receivables", "FU", "increase"),
            _row("reclass_held_for_sale", "Reclassified as Assets Held for Sale", "FU", "increase"),
            _row("total_a", "Total Trade Receivables (A)", "SC", None, ("SUM", [
                "net_trade_receivables", "contract_assets", "contract_costs", "accrued_income", "margin_other_deposits",
                "prepayments", "advances_suppliers", "due_from_employees", "vat_paid_customer", "retention_receivables",
                "interest_receivable", "insurance_receivable", "other_receivables", "reclass_held_for_sale"])),
            _row("retention_receivables_noncurrent", "Less: retention receivables - non current", "FU", "decrease"),
            _row("total_b", "Total Trade Receivables (B)", "SC", None, ("SUM", ["total_a", "-retention_receivables_noncurrent"])),
        ],
    },
    "NOTE-15-1": {
        "title": "Contract Assets", "note_no": "15.1", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("heading1", "Contract Assets", "HEADING"),
            _row("contract_assets_third", "Contract Assets – Third Parties", "FU", "increase"),
            _row("contract_assets_related", "Contract Assets – Related Parties", "FU", "increase"),
            _row("total_contract_assets", "Total Contract Assets", "SC", None, ("SUM", ["contract_assets_third", "contract_assets_related"])),
            _row("heading2", "Contract Cost", "HEADING"),
            _row("contract_cost_third", "Contract Cost – Third Parties", "FU", "increase"),
            _row("contract_cost_related", "Contract Cost – Related Parties", "FU", "increase"),
            _row("loss_allowance", "Loss Allowance", "FU", "decrease"),
            _row("net_contract_cost", "Net Contract Cost", "SC", None,
                 ("SUM", ["contract_cost_third", "contract_cost_related", "-loss_allowance"])),
        ],
    },
    "NOTE-16": {
        "title": "Cash and Cash Equivalents", "note_no": "16", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("heading1", "Cash in Hand", "HEADING"),
            _row("cash_in_hand", "Cash in Hand", "FU", "increase"),
            _row("heading2", "Bank Balances", "HEADING"),
            _row("current_accounts", "Current Accounts", "FU", "increase"),
            _row("call_savings_accounts", "Call and Savings Accounts", "FU", "increase"),
            _row("margin_deposit", "Margin Deposit", "FU", "increase"),
            _row("short_term_deposits", "Short Term Deposits", "FU", "increase"),
            _row("t_bills", "T-Bills", "FU", "increase"),
            _row("subtotal", "Cash and Bank Balances Subtotal", "SC", None, ("SUM", [
                "cash_in_hand", "current_accounts", "call_savings_accounts", "margin_deposit", "short_term_deposits", "t_bills"])),
            _row("loss_allowance", "Loss Allowance", "FU", "decrease"),
            _row("reclass_held_for_sale", "Reclassified as Assets Held for Sale", "FU", "decrease"),
            _row("total", "Cash and Bank Balances", "SC", None, ("SUM", ["subtotal", "-loss_allowance", "-reclass_held_for_sale"])),
        ],
    },
    "NOTE-18": {
        "title": "Trade and Other Payables", "note_no": "18", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("trade_payables", "Trade payables – Collection payable", "FU", "increase"),
            _row("notes_payable", "Notes Payable", "FU", "increase"),
            _row("vat_payable", "VAT Payable", "FU", "increase"),
            _row("zakat_tax_payable", "Zakat and tax payable", "FU", "increase"),
            _row("finance_charges_payable", "Finance charges payable", "FU", "increase"),
            _row("advances_customers", "Advances from customers", "FU", "increase"),
            _row("accrued_expenses_other", "Accrued expenses and Other payables", "FU", "increase"),
            _row("saving_accounts", "Saving accounts", "FU", "increase"),
            _row("current_accounts", "Current accounts", "FU", "increase"),
            _row("wakala_deposits", "Wakala deposits", "FU", "increase"),
            _row("dividend_payables", "Dividend payables", "FU", "increase"),
            _row("provision_project_losses", "Provision for project estimated losses", "FU", "increase"),
            _row("management_fees_payable", "Management fees payable", "FU", "increase"),
            _row("provision_humanitarian", "Provision for humanitarian assistance", "FU", "increase"),
            _row("reclass_held_for_sale", "Reclassified as liabilities held for sale", "FU", "increase"),
            _row("deferred_revenue", "Deferred Revenue", "FU", "increase"),
            _row("total", "Total", "SC", None, ("SUM", [
                "trade_payables", "notes_payable", "vat_payable", "zakat_tax_payable", "finance_charges_payable",
                "advances_customers", "accrued_expenses_other", "saving_accounts", "current_accounts", "wakala_deposits",
                "dividend_payables", "provision_project_losses", "management_fees_payable", "provision_humanitarian",
                "reclass_held_for_sale", "deferred_revenue"])),
        ],
    },
    "NOTE-19-DUE-FROM": {
        "title": "Related Parties — Due from related parties", "note_no": "19", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": _related_party_rows("df"),
    },
    "NOTE-19-DUE-TO": {
        "title": "Related Parties — Due to related parties", "note_no": "19", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": _related_party_rows("dt"),
    },
    "NOTE-20": {
        "title": "Margins against letters of guarantees", "note_no": "20", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("labour_guarantees", "Labour guarantees", "MI", "increase"),
            _row("corporate_guarantees", "Corporate guarantees", "MI", "increase"),
            _row("reclass_held_for_sale", "Reclassified as liabilities held for sale", "MI", "increase"),
            _row("total", "Total", "SC", None, ("SUM", ["labour_guarantees", "corporate_guarantees", "reclass_held_for_sale"])),
        ],
    },
    "NOTE-23": {
        "title": "Direct Cost", "note_no": "23", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row(k, l, "FU", "increase") for k, l in [
                ("operational_manpower", "Operational Manpower Costs"), ("inventory_consumed", "Inventory Consumed"),
                ("subcontractor_costs", "Subcontractor Costs"), ("material_costs_inventory", "Material Costs and Inventory Consumed"),
                ("repairs_maintenance", "Repairs and Maintenance"), ("visas_immigration_fees", "Visas, Immigration & Fees"),
                ("cost_food_beverages", "Cost of Food and Beverages"), ("provision_inventory_obsolescence", "Provision for Inventory Obsolescence"),
                ("management_fees_mhi", "Management Fees to MHI"), ("depreciation_ppe", "Depreciation of Property, Plant and Equipment"),
                ("depreciation_rou", "Depreciation of Right-of-Use Assets"), ("project_costs", "Project Costs"),
                ("govt_professional_fees", "Government and Professional Fees"), ("cost_materials_seeds_plants", "Cost of Materials, Seeds and Plants"),
                ("rental_office_manpower_equipment", "Rental Office, Manpower and Equipment"), ("rental_investment_property", "Rental Expense on Investment Property"),
                ("utilities_communication", "Utilities and Communication"), ("amortization_intangibles", "Amortization of Intangibles"),
                ("other_direct_costs", "Other Direct Costs"), ("outsourced_manpower_costs", "Outsourced Manpower Costs"),
            ]
        ] + [_row("total", "Total Direct Cost", "SC", None, ("SUM", [
            "operational_manpower", "inventory_consumed", "subcontractor_costs", "material_costs_inventory", "repairs_maintenance",
            "visas_immigration_fees", "cost_food_beverages", "provision_inventory_obsolescence", "management_fees_mhi",
            "depreciation_ppe", "depreciation_rou", "project_costs", "govt_professional_fees", "cost_materials_seeds_plants",
            "rental_office_manpower_equipment", "rental_investment_property", "utilities_communication", "amortization_intangibles",
            "other_direct_costs", "outsourced_manpower_costs"]))],
    },
    "NOTE-24": {
        "title": "General and administrative expenses", "note_no": "24", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row(k, l, "FU", d) for k, l, d in [
                ("payroll_costs", "Payroll Costs", "increase"), ("depreciation_ppe", "Depreciation of Property, Plant and Equipment", "increase"),
                ("amortization_intangibles", "Amortization of Intangible Assets", "increase"), ("impairment_other_intangibles", "Impairment of Other Intangible Assets", "increase"),
                ("impairment_ppe", "Impairment of Property, Plant and Equipment", "increase"), ("realization_contract_cost", "Realization of Contract Cost", "increase"),
                ("depreciation_rtua", "Depreciation of RTUA", "increase"), ("rent", "Rent", "increase"),
                ("consultancy_professional", "Consultancy and Professional Charges", "increase"), ("utilities_marketing_comm", "Utilities, Marketing, Advertising and Communication", "increase"),
                ("maintenance", "Maintenance", "increase"), ("management_incentive", "Management Incentive", "increase"),
                ("office_expenses", "Office Expenses", "increase"), ("bank_charges_cc_commissions", "Bank Charges and Credit Card Commissions", "increase"),
                ("visas_licenses_fees", "Visas, Licenses & Fees", "increase"), ("net_movement_fvtpl", "Net Movement in the Fair Value Through PL", "either"),
                ("withholding_taxes_interest", "Withholding Taxes on Interest", "increase"), ("property_operations_cost", "Property Operations Cost", "increase"),
                ("insurance_cost", "Insurance Cost", "increase"), ("travel_entertainment", "Travel and Entertainment Expenses", "increase"),
                ("forex_loss", "Forex Loss", "increase"), ("other_expenses", "Other Expenses", "increase"),
                ("management_fee_mhi", "Management Fee to MHI", "increase"), ("legal_compliance_costs", "Legal and Compliance Costs", "increase"),
            ]
        ] + [_row("total", "Total General and Administrative Expenses", "SC", None, ("SUM", [
            "payroll_costs", "depreciation_ppe", "amortization_intangibles", "impairment_other_intangibles", "impairment_ppe",
            "realization_contract_cost", "depreciation_rtua", "rent", "consultancy_professional", "utilities_marketing_comm",
            "maintenance", "management_incentive", "office_expenses", "bank_charges_cc_commissions", "visas_licenses_fees",
            "net_movement_fvtpl", "withholding_taxes_interest", "property_operations_cost", "insurance_cost",
            "travel_entertainment", "forex_loss", "other_expenses", "management_fee_mhi", "legal_compliance_costs"]))],
    },
    "NOTE-25": {
        "title": "Profit income on investments, deposits, bank balances and Islamic financing assets",
        "note_no": "25", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("sukuk_income", "Sukuk Income", "FU", "increase"),
            _row("income_financing_other_assets", "Income from Financing and Other Assets", "FU", "increase"),
            _row("income_wakala_investments", "Income from Wakala Investments", "FU", "increase"),
            _row("savings_account_income", "Savings Account Income", "FU", "increase"),
            _row("total", "Total Profit Income", "SC", None, ("SUM", [
                "sukuk_income", "income_financing_other_assets", "income_wakala_investments", "savings_account_income"])),
        ],
    },
    "NOTE-26": {
        "title": "Other Income", "note_no": "26", "columns": YEAR_COMPARE_COLS, "add_total": False,
        "rows": [
            _row("dividend_income", "Dividend Income", "FU", "increase"),
            _row("gain_loss_disposal", "(Loss) / Gain on Disposal", "FU", "either"),
            _row("gain_cancellation_lease", "Gain on Cancellation of Lease", "FU", "increase"),
            _row("scrap_sales", "Scrap Sales", "FU", "increase"),
            _row("forex_gain", "Forex Gain", "FU", "increase"),
            _row("finance_income", "Finance Income", "FU", "increase"),
            _row("other_income", "Other Income", "FU", "increase"),
            _row("total", "Total Other Income", "SC", None, ("SUM", [
                "dividend_income", "gain_loss_disposal", "gain_cancellation_lease", "scrap_sales", "forex_gain",
                "finance_income", "other_income"])),
        ],
    },
}

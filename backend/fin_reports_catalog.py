"""Fixed Schedule III statement structures (Balance Sheet + Profit & Loss) for
the two supported formats:

  * ``standard`` — Schedule III, Division I (Companies Act 2013, general
    non-banking corporates).
  * ``banking``  — simplified Third Schedule to the Banking Regulation Act,
    1949 (Form A — Balance Sheet, Form B — Profit & Loss), used for banks /
    NBFCs such as the Mashreq Oracle Fusion reporting requirement this
    feature was built from.

Every line carries a ``side`` — "debit" or "credit" — which is the *normal*
balance side for that line. The report builder uses this to turn a raw
debit/credit trial-balance sum into a signed amount: for a credit-normal
line, amount = credit - debit; for a debit-normal line, amount = debit -
credit. This mirrors the sign convention already used by
``/epbcs/actuals/sync-tb`` elsewhere in the Planning & Budgeting module.

Each section also carries a ``group`` used only to compute the two grand
totals that must balance against each other (e.g. "Total Equity &
Liabilities" vs "Total Assets").
"""

SCHEDULE3_CATALOG = {
    "standard": {
        "label": "Standard — Companies Act Schedule III",
        "balance_sheet": [
            {"key": "equity_liabilities", "label": "Equity and Liabilities", "group": "liabilities", "lines": [
                {"key": "share_capital", "label": "Share Capital", "side": "credit"},
                {"key": "reserves_surplus", "label": "Reserves and Surplus", "side": "credit"},
                {"key": "long_term_borrowings", "label": "Long-term Borrowings", "side": "credit"},
                {"key": "deferred_tax_liab", "label": "Deferred Tax Liabilities (Net)", "side": "credit"},
                {"key": "other_lt_liabilities", "label": "Other Long-term Liabilities", "side": "credit"},
                {"key": "long_term_provisions", "label": "Long-term Provisions", "side": "credit"},
                {"key": "short_term_borrowings", "label": "Short-term Borrowings", "side": "credit"},
                {"key": "trade_payables", "label": "Trade Payables", "side": "credit"},
                {"key": "other_current_liabilities", "label": "Other Current Liabilities", "side": "credit"},
                {"key": "short_term_provisions", "label": "Short-term Provisions", "side": "credit"},
            ]},
            {"key": "assets", "label": "Assets", "group": "assets", "lines": [
                {"key": "tangible_assets", "label": "Tangible Fixed Assets", "side": "debit"},
                {"key": "intangible_assets", "label": "Intangible Assets", "side": "debit"},
                {"key": "capital_wip", "label": "Capital Work-in-Progress", "side": "debit"},
                {"key": "noncurrent_investments", "label": "Non-current Investments", "side": "debit"},
                {"key": "deferred_tax_assets", "label": "Deferred Tax Assets (Net)", "side": "debit"},
                {"key": "long_term_loans_advances", "label": "Long-term Loans and Advances", "side": "debit"},
                {"key": "other_noncurrent_assets", "label": "Other Non-current Assets", "side": "debit"},
                {"key": "current_investments", "label": "Current Investments", "side": "debit"},
                {"key": "inventories", "label": "Inventories", "side": "debit"},
                {"key": "trade_receivables", "label": "Trade Receivables", "side": "debit"},
                {"key": "cash_and_bank", "label": "Cash and Cash Equivalents", "side": "debit"},
                {"key": "short_term_loans_advances", "label": "Short-term Loans and Advances", "side": "debit"},
                {"key": "other_current_assets", "label": "Other Current Assets", "side": "debit"},
            ]},
        ],
        "profit_loss": [
            {"key": "income", "label": "Income", "group": "income", "lines": [
                {"key": "revenue_operations", "label": "Revenue from Operations", "side": "credit"},
                {"key": "other_income", "label": "Other Income", "side": "credit"},
            ]},
            {"key": "expenses", "label": "Expenses", "group": "expenses", "lines": [
                {"key": "cost_materials_consumed", "label": "Cost of Materials Consumed", "side": "debit"},
                {"key": "purchases_stock_in_trade", "label": "Purchases of Stock-in-Trade", "side": "debit"},
                {"key": "changes_in_inventories", "label": "Changes in Inventories", "side": "debit"},
                {"key": "employee_benefit_expense", "label": "Employee Benefit Expense", "side": "debit"},
                {"key": "finance_costs", "label": "Finance Costs", "side": "debit"},
                {"key": "depreciation_amortization", "label": "Depreciation and Amortization Expense", "side": "debit"},
                {"key": "other_expenses", "label": "Other Expenses", "side": "debit"},
            ]},
        ],
    },
    "banking": {
        "label": "Banking / NBFC — Third Schedule (Form A / Form B)",
        "balance_sheet": [
            {"key": "capital_liabilities", "label": "Capital and Liabilities", "group": "liabilities", "lines": [
                {"key": "capital", "label": "Capital", "side": "credit"},
                {"key": "reserves_surplus", "label": "Reserves and Surplus", "side": "credit"},
                {"key": "deposits", "label": "Deposits", "side": "credit"},
                {"key": "borrowings", "label": "Borrowings", "side": "credit"},
                {"key": "other_liabilities_provisions", "label": "Other Liabilities and Provisions", "side": "credit"},
            ]},
            {"key": "assets", "label": "Assets", "group": "assets", "lines": [
                {"key": "cash_central_bank", "label": "Cash and Balances with Central Bank", "side": "debit"},
                {"key": "bank_balances_call_notice", "label": "Balances with Banks and Money at Call and Short Notice", "side": "debit"},
                {"key": "investments", "label": "Investments", "side": "debit"},
                {"key": "advances", "label": "Advances", "side": "debit"},
                {"key": "fixed_assets", "label": "Fixed Assets", "side": "debit"},
                {"key": "other_assets", "label": "Other Assets", "side": "debit"},
            ]},
        ],
        "profit_loss": [
            {"key": "income", "label": "Income", "group": "income", "lines": [
                {"key": "interest_earned", "label": "Interest Earned", "side": "credit"},
                {"key": "other_income", "label": "Other Income", "side": "credit"},
            ]},
            {"key": "expenditure", "label": "Expenditure", "group": "expenses", "lines": [
                {"key": "interest_expended", "label": "Interest Expended", "side": "debit"},
                {"key": "operating_expenses", "label": "Operating Expenses", "side": "debit"},
                {"key": "provisions_contingencies", "label": "Provisions and Contingencies", "side": "debit"},
            ]},
        ],
    },
}


def get_statement_catalog(format_type: str, statement: str) -> list:
    fmt = SCHEDULE3_CATALOG.get(format_type)
    if not fmt:
        return []
    return fmt.get(statement, [])


def line_index(format_type: str, statement: str) -> dict:
    """Flat ``{line_key: {section_key, section_label, label, side}}`` lookup."""
    out = {}
    for sec in get_statement_catalog(format_type, statement):
        for ln in sec["lines"]:
            out[ln["key"]] = {
                "section_key": sec["key"], "section_label": sec["label"],
                "group": sec["group"], "label": ln["label"], "side": ln["side"],
            }
    return out


# ---------------------------------------------------------------------------
# Supporting schedules (Phase 2) — a "schedule" is simply a drill-down behind
# one or more face-statement line items, listing every underlying GL account
# (or user-defined sub-category) that rolls into that line, optionally
# compared opening-vs-closing for a movement view. No new source data is
# required: the same account->line mapping + Trial Balance already used for
# the face statements, aggregated at account/sub-category level instead of
# line level.
SUPPORTING_SCHEDULES = {
    "fixed_assets": {
        "label": "Fixed Assets",
        "line_keys": {"standard": ["tangible_assets", "intangible_assets", "capital_wip"],
                      "banking": ["fixed_assets"]},
    },
    "investments": {
        "label": "Investments",
        "line_keys": {"standard": ["noncurrent_investments", "current_investments"],
                      "banking": ["investments"]},
    },
    "trade_receivables": {
        "label": "Trade Receivables",
        "line_keys": {"standard": ["trade_receivables"], "banking": ["advances"]},
    },
    "trade_payables": {
        "label": "Trade Payables",
        "line_keys": {"standard": ["trade_payables"], "banking": ["other_liabilities_provisions"]},
    },
    "share_capital_reserves": {
        "label": "Share Capital and Reserves",
        "line_keys": {"standard": ["share_capital", "reserves_surplus"],
                      "banking": ["capital", "reserves_surplus"]},
    },
}


def schedule_line_keys(schedule_key: str, format_type: str) -> list:
    sch = SUPPORTING_SCHEDULES.get(schedule_key)
    if not sch:
        return []
    return sch["line_keys"].get(format_type, [])

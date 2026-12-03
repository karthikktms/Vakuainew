# Vaku — Product Requirements & Build Log

## Product
Vaku is a multi-module finance/ERP platform (React + FastAPI + MongoDB): ERP AI agents, Procure-to-Pay,
Financial Analyzer, EPM, Planning & Budgeting (EPBCS), Commodity Asset Mgmt, Reporting Agent,
and — as of Dec 2026 — **Financial Consolidation**.

## Latest build (Dec 2026): Financial Consolidation module
Built per a 3-part Functional Design Document the user uploaded. New top-level sidebar group
"Financial Consolidation", positioned directly above "Planning & Budgeting". User chose: build
everything at once, start the Entity dimension empty, FU (Oracle-sourced) fields use **manual entry
fallback** for now, and the menu is visible to all users by default (same allowed_menus toggle pattern
as other modules, no hard backend lockdown).

**Architecture**: metadata-driven engine — one generic Notes/Dataform engine (opening→movement→closing
rollforward with explicit SUM formulas) renders ~27 note templates (DF-04 through DF-36, Notes 8/13-26)
from a static catalog instead of 27 bespoke screens.

- Backend: `/app/backend/routes/consolidation.py`, catalog in `/app/backend/consolidation_catalog.py`
  (67 FS line items, BS/IS structure, JV action table, SLA statuses, all Note templates).
  Collections: `cons_config`, `cons_dimensions`, `cons_ownership`, `cons_journals`,
  `cons_workflow_assignments`, `cons_sla_settings`, `cons_approvals`, `cons_exchange_rates`,
  `cons_account_mapping`, `cons_gl_balances`, `cons_dataform_facts`, `cons_runs`,
  `cons_ic_reconciliation`, `cons_adjustments`.
- Frontend: `/app/frontend/src/pages/consolidation/*` (ConsolidationPage router + 6 sections +
  generic NoteDataform.jsx viewer). Sidebar group + routes wired in AppLayout.jsx / App.js.
- Menu key `consolidation` added to `erp_agents_catalog.py` MENU_CATALOG + startup `$addToSet`
  backfill in `server.py` so existing users get it automatically.

**Features delivered**: Fiscal config, Dimension Masters (Entity/Account/Scenario/Version/Currency/
Data Source/Movement/Intercompany, with auto IC_ member on Entity create), Ownership & NCI (≥51%→100%
consolidation, remainder NCI), Journal Management (balanced-by-entity validation, submit/approve/
reject/post/unpost/delete, Auto Reversing journals), Approval Workflow (preparer/alt-preparer/ordered
reviewers, SLA & escalation config, status tracking with full action history), Currency Translation
(monthly Average/Ending rates), Account Mapping + manual GL Balance entry, Balance Sheet/Income
Statement generation, Notes to Accounts (generic engine), Excel download, Consolidation Processing
(entity-tree aggregation, ownership %/NCI calc, approved adjustments, intercompany matching/exceptions),
IC Reconciliation screen, Consolidation-level Adjustments (draft→submit→approve workflow).

**Tested** (iteration_43.json): all UI flows pass end-to-end. Testing agent found & the main agent fixed:
2 backend 500s (approvals/list ObjectId leak; DF-09/download Total-column TypeError on text rows), 1
frontend crash (useEffect(load) treated as cleanup across 5 files), and after that report: exchange-rate
500 on empty month value, SLA `remind_before_days=0` silently saved as 1, and Notes text (ST) fields
being coerced to 0 on save. New pytest suite: `/app/backend/tests/test_consolidation.py`.

## Known gaps (not yet built — flagged by testing, left for user prioritization)
- **Consolidation engine correctness**: no intercompany elimination entries, no investment-vs-subsidiary
  equity elimination (so subsidiary equity is currently double-counted), NCI is computed but not
  presented as an equity line, `cons_exchange_rates` FX rates are stored but never applied during
  consolidation, and posted journals don't yet feed GL balances/statements.
- IC matching ignores account code when pairing counterparties (sign-convention needs defining).
- Approved adjustments only apply if mapped at the top (parent) entity.
- Period/Reversal Period are free-text (no dropdown tied to the 12/13-period config); `fiscal_year_start`
  isn't honored by the rollforward (always assumes Jan start).
- No actor/role checks on approve/post actions (any logged-in user can act as any reviewer).
- Deleting an Entity leaves its IC_ member / ownership rows orphaned.
- Excel download has BS + IS sheets only (Notes not yet included).
- Minor UI: sidebar label wraps ("Financial Consolidation" → could shorten), Entity form's currency
  dropdown needs a manual refresh after adding a new Currency, standard dimension members still show
  a (rejected) delete icon, native date input on Ownership's Effective From.

## Other modules (pre-existing, unaffected by this build)
- Financial Analyzer: standalone menu-gated finance analysis (TB upload, BS/P&L, variance/movement,
  ratios, AI narrative, Oracle journal drill-down/reconciliation). Backend permission lockdown
  (`_require_menu`) confirmed still working — verified no regression in this session.
- EPBCS Planning & Budgeting, EPM, P2P, Commodity, Reporting Agent — confirmed loading normally.

## Credentials
See `/app/memory/test_credentials.md`.

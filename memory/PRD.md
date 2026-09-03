# Vaku — ERP/Treasury + EPBCS Platform

## Original problem statement
Full-stack ERP/Treasury app ("Vaku") spanning ALM, P2P Compliance, EPM, EPBCS, and Commodity
Asset Management, with approval workflows, a global command palette, and an AI Agent with voice.
EPBCS (CapEx, Revenue, OpEx, Workforce) is the actively evolving module. React + FastAPI + MongoDB.
'Dubai' font applied globally — do not override.

## UAT overhaul (Aug–Sep 2026)
User uploaded `Vaku_MHI_Testing_Part 1.docx` and `Part 2.docx` with sweeping UAT feedback. Approved
a 4-phase rollout, executed in order, with `testing_agent` validation after each phase. User approved:
fully purge old Cost Centre & generic Driver master data; Line of Business / Department masters start
EMPTY (no seed data, admin adds via Setup UI).

### Phase A — Foundation (DONE, 03-Sep-2026)
- New masters: `line_of_business`, `department` (empty, admin-fillable via Setup UI).
- `cost_centre` dimension type fully removed (DIM_TYPES/DIM_LABELS/Setup UI); old cost_centre +
  non-V1 version demo data purged from DB via one-time migration script.
- Version master locked to **V1 – Working only** everywhere (V2/VF purged).
- Scenario removed from ALL POV bars (Revenue/Opex grid forms, Contract forms, CapEx). Was already
  vestigial in `compute_series` (derived from month vs cycle, not from a stored POV value); added
  `_scenario_for_month()` + `scenario_by_month` map inside `_cycle()` for future display use.
- **CapEx**: `division` is now the row-level field on Projects/Assets/Valid Combos (was
  `cost_centre`). Top-level CapEx POV is now `entity/line_of_business/department/version` (was
  `entity/division/scenario/version`). Project code format: `{Division}_FY{yy}_{seq:03d}`
  (e.g. `D30_FY27_001`). Asset code format: `{Division}_FY{yy}_DP_{seq:03d}`. Valid Combinations =
  Division × Asset Category. Review tab shows `Division` column.
- **Revenue/Opex grid forms** (revenue_other/driver/product, opex_other/driver/material/fuel/fleet,
  fin_balance_sheet): shared `POV_KEYS` now `entity/division/line_of_business/department/currency/version`
  (cost_centre + scenario removed, LOB + Dept added). Contract forms (revenue_contract/opex_contract):
  same POV change; **contract row now carries `division`** instead of `cost_centre` (unblocked — see
  bug fixes below).
- **Workforce**: Employee + New Hire creation now use `division` field instead of `cost_centre`
  (unblocked — see bug fixes below). Full Workforce POV/Grade-Pay-Scale redesign is Phase D scope,
  not yet done.
- Excel bulk import/export templates (masters, budget grid, CapEx WBS) updated to new columns.
- AI Assistant (epbcs_ai.py + tool validators) updated to the new POV shape end-to-end
  (project/asset create via natural language tested working).
- **Post-testing bug fixes** (found by testing_agent, iteration_29, all fixed same session):
  Contract creation was blocked (Cost Centre dropdown empty) → now uses Division. Workforce
  Employee/New-Hire creation was blocked (same cause) → now uses Division; `seed_demo_workforce`
  updated to D10/D20/D30. `POST /epbcs/projects` now validates `division` against the Division
  master. CapEx/Dashboard/Workforce POV bar label fixed (was showing raw `LINE_OF_BUSINESS`).
  DataImportTab subtitle text updated.
- Test coverage: `/app/backend/tests/test_epbcs_phase_a.py` (33 tests) +
  `test_epbcs_phase_a_ai.py` (2 tests) — all passing after fixes.

### Phase B — CapEx (mostly done via Phase A; remaining item below)
Division-based auto-codes + Valid Combinations were delivered as part of Phase A (the user's
approved Phase A text included "Division on CapEx"). **Remaining**: Capital Planning tab — quick
filter to show only New vs only Existing projects' depreciation (P2 backlog item, not yet built).

### Phase C — Revenue & Expense (NOT STARTED)
- Product-Based Revenue (auto Qty/Price drivers per Finished Good).
- Driver-Based Revenue/Expense: new Driver Master (Code/Name/Measure: Units/Amount/%/Rate/Count) +
  formula builder, replacing the old free-text `driver_formula` on Account and the legacy generic
  "Drivers" master (DRV01-08 style) — this is when the old `driver` dim_type ad-hoc members should
  be purged/redesigned (deferred from Phase A specifically to avoid breaking Material/Fuel/Fleet
  before their redesign — see note below).
- Material Cost BOM redesign: FG/RM row-based (not RM-as-columns).
- Transportation Expense Setup redesign.
- Contract forms: add Type (Manual Input/Calculated) + Method + Baseline Value columns.

### Phase D — Workforce (NOT STARTED)
- Grade Pay Scale revamp: remove Position, add Entity/LOB/Dept/Division/Category POV.
- New Hire Request flow: auto Request ID.
- Compensation forecast columns.
- Full Employee/New-Hire POV redesign (currently only the row-level `division` field was patched in
  as an unblock in Phase A — the broader POV/columns per the doc are still pending).

## Known deliberate deferrals (do not "fix" without doing the actual phase)
- `driver` dim_type is still fully intact and used by Material/Fuel/Fleet grids (fg/rm/vehicle role
  records) and old revenue_driver/opex_driver DRV01-style formulas — untouched on purpose, will be
  replaced by the new Driver Master in Phase C.
- Workforce Grade Pay Scale, New Hire full POV/columns — Phase D.
- Old EPBCS pytest files (`test_epbcs.py`, `test_epbcs_wbs_split.py`, `test_epbcs_phase2/3/4_5/ae.py`,
  `test_capex_assets_import.py`) still reference old `cost_centre`/`scenario` POV keys and old code
  formats (`CC100_27_001`) — these are now stale vs Phase A and will fail if run; they test
  deprecated behaviour intentionally superseded this session. Left as-is (test-file debt, not an
  app bug) — should be migrated or retired when Phase B/C/D land fully.

## Credentials
Admin: admin@digitrans.partners / Karthik2030$
Product Admin: product@digitrans.partners / Karthik2030$
User: karthikk@digitrans.partners / Karthik2000$

## Known infra issue (unrelated to app code)
Production deployment DB mismatch — production tenant is on an older legacy DB, unrelated to this
Preview container. BLOCKED on Emergent Support; do not attempt to fix from code.

## Backlog (not yet started)
- P0: Phase C (Revenue/Expense overhaul)
- P0: Phase D (Workforce overhaul)
- P1: Session security — sign out other devices on password change/reset
- P1: Login lockout after repeated failed attempts
- P2: Chat model badge in Planning AI header
- P2: Auto-speak replies toggle
- P2: Locked-reason tooltip on "Existing — locked" project badge
- P2: Capital Planning New/Existing filter (Phase B remainder)
- P2: Weekly "Existing Projects" digest email

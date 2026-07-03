"""EPBCS — Planning & Budgeting Cloud Services module.

Phase 1 (live): Setup Masters, Budget Cycle settings, Role Matrix, User Access.
Phases 2-5 (scaffolded): Revenue, OpEx, CapEx, Workforce, Financial Statements.

Collections (all tenant-tagged):
  epbcs_dimensions   — all master members (entity, division, cost_centre, account,
                       currency, scenario, version, driver, asset_category, grade, position)
  epbcs_settings     — one doc per tenant: budget cycle configuration
  epbcs_role_matrix  — one doc per tenant: role -> form -> permission
  epbcs_user_roles   — per-user EPBCS role assignment
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


DIM_TYPES = [
    "entity", "division", "cost_centre", "account", "currency",
    "scenario", "version", "driver", "asset_category", "grade", "position",
]

ROLES = ["admin", "preparer", "alt_preparer", "reviewer", "viewer"]
PERMS = ["none", "view", "input", "approve", "full"]

# Full form catalog across all 5 phases. `kind` drives the default matrix:
#   input   — data-entry budgeting form
#   master  — setup / master-data screen
#   review  — read-only review / statement / dashboard
FORMS = [
    # Phase 1 — Foundation & Setup
    {"key": "setup_masters",           "label": "Setup Masters (Dimensions)",              "phase": 1, "section": "setup",     "kind": "master"},
    {"key": "setup_budget_cycle",      "label": "Budget Cycle Configuration",              "phase": 1, "section": "setup",     "kind": "master"},
    {"key": "setup_role_matrix",       "label": "Role Matrix",                             "phase": 1, "section": "setup",     "kind": "master"},
    {"key": "setup_user_access",       "label": "User Access",                             "phase": 1, "section": "setup",     "kind": "master"},
    # Phase 2 — Revenue & OpEx
    {"key": "revenue_other",           "label": "Other Revenue Budgeting",                 "phase": 2, "section": "revenue",   "kind": "input"},
    {"key": "revenue_driver",          "label": "Driver Based Revenue Budgeting",          "phase": 2, "section": "revenue",   "kind": "input"},
    {"key": "revenue_contract",        "label": "Contract Based Revenue Budgeting",        "phase": 2, "section": "revenue",   "kind": "input"},
    {"key": "opex_contract",           "label": "Contract Based Expenses",                 "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_driver",             "label": "Driver Based Expense Budgeting",          "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_other",              "label": "Other Expenses Budgeting",                "phase": 2, "section": "opex",      "kind": "input"},
    # Phase 3 — CapEx & Depreciation
    {"key": "capex_wbs",               "label": "Project CapEx — WBS Budget",              "phase": 3, "section": "capex",     "kind": "input"},
    {"key": "capex_capital_planning",  "label": "Capital Planning & Depreciation Forecast", "phase": 3, "section": "capex",    "kind": "review"},
    {"key": "capex_non_project",       "label": "Non-Project CapEx (Direct Procurement)",  "phase": 3, "section": "capex",     "kind": "input"},
    {"key": "capex_asset_categories",  "label": "Asset Category Masters",                  "phase": 3, "section": "capex",     "kind": "master"},
    {"key": "capex_valid_combinations","label": "Valid Combinations (CC × Asset Category)", "phase": 3, "section": "capex",    "kind": "master"},
    {"key": "capex_review",            "label": "CapEx Review Form",                       "phase": 3, "section": "capex",     "kind": "review"},
    # Phase 4 — Workforce
    {"key": "wf_existing",             "label": "Existing Employees Details",              "phase": 4, "section": "workforce", "kind": "input"},
    {"key": "wf_new_hires",            "label": "New Hires Request",                       "phase": 4, "section": "workforce", "kind": "input"},
    {"key": "wf_grade_pay",            "label": "Grade Pay Scale",                         "phase": 4, "section": "workforce", "kind": "master"},
    {"key": "wf_position_pay",         "label": "Position Pay Scale",                      "phase": 4, "section": "workforce", "kind": "master"},
    {"key": "wf_review",               "label": "Workforce Review (Account-wise)",         "phase": 4, "section": "workforce", "kind": "review"},
    # Phase 5 — Financial Statements & Dashboards
    {"key": "fin_income_statement",    "label": "Budgeted Income Statement",               "phase": 5, "section": "financials","kind": "review"},
    {"key": "fin_balance_sheet",       "label": "Budgeted Balance Sheet",                  "phase": 5, "section": "financials","kind": "input"},
    {"key": "fin_dashboards",          "label": "Planning Dashboards",                     "phase": 5, "section": "dashboards","kind": "review"},
]


def _default_matrix() -> dict:
    matrix = {}
    for role in ROLES:
        row = {}
        for f in FORMS:
            kind = f["kind"]
            if role == "admin":
                row[f["key"]] = "full"
            elif role in ("preparer", "alt_preparer"):
                if kind == "input":
                    row[f["key"]] = "input"
                elif kind == "review":
                    row[f["key"]] = "view"
                else:
                    row[f["key"]] = "view" if f["key"] == "setup_masters" else "none"
            elif role == "reviewer":
                if kind == "review":
                    row[f["key"]] = "approve"
                elif kind == "input":
                    row[f["key"]] = "view"
                else:
                    row[f["key"]] = "view" if f["key"] == "setup_masters" else "none"
            else:  # viewer
                row[f["key"]] = "view" if kind == "review" else "none"
        matrix[role] = row
    return matrix


DEMO_DIMENSIONS = [
    # entities
    {"dim_type": "entity", "code": "E100", "name": "Vaku Holdings", "attrs": {"base_currency": "USD"}},
    {"dim_type": "entity", "code": "E200", "name": "Vaku Gulf FZ-LLC", "attrs": {"base_currency": "AED"}},
    # divisions
    {"dim_type": "division", "code": "D10", "name": "Retail Banking"},
    {"dim_type": "division", "code": "D20", "name": "Corporate Banking"},
    {"dim_type": "division", "code": "D30", "name": "Shared Services"},
    # cost centres
    {"dim_type": "cost_centre", "code": "CC100", "name": "Finance", "parent_code": "D30"},
    {"dim_type": "cost_centre", "code": "CC200", "name": "IT & Digital", "parent_code": "D30"},
    {"dim_type": "cost_centre", "code": "CC300", "name": "Branch Operations", "parent_code": "D10"},
    {"dim_type": "cost_centre", "code": "CC400", "name": "Treasury Desk", "parent_code": "D20"},
    # accounts
    {"dim_type": "account", "code": "40100", "name": "Product Sales Revenue", "attrs": {"account_type": "Revenue", "budget_method": "driver"}},
    {"dim_type": "account", "code": "40200", "name": "Service Fee Income", "attrs": {"account_type": "Revenue", "budget_method": "driver"}},
    {"dim_type": "account", "code": "40300", "name": "Contract Revenue", "attrs": {"account_type": "Revenue", "budget_method": "contract"}},
    {"dim_type": "account", "code": "40900", "name": "Other Income", "attrs": {"account_type": "Revenue", "budget_method": "other"}},
    {"dim_type": "account", "code": "50100", "name": "Training Expenses", "attrs": {"account_type": "Expense", "budget_method": "driver"}},
    {"dim_type": "account", "code": "50200", "name": "ATM Maintenance Cost", "attrs": {"account_type": "Expense", "budget_method": "driver"}},
    {"dim_type": "account", "code": "50300", "name": "Outsourcing Contracts", "attrs": {"account_type": "Expense", "budget_method": "contract"}},
    {"dim_type": "account", "code": "50900", "name": "Other Operating Expenses", "attrs": {"account_type": "Expense", "budget_method": "other"}},
    {"dim_type": "account", "code": "60100", "name": "Basic Salary", "attrs": {"account_type": "Expense", "budget_method": "workforce"}},
    {"dim_type": "account", "code": "60200", "name": "Housing Allowance", "attrs": {"account_type": "Expense", "budget_method": "workforce"}},
    {"dim_type": "account", "code": "60300", "name": "Transport Allowance", "attrs": {"account_type": "Expense", "budget_method": "workforce"}},
    {"dim_type": "account", "code": "70100", "name": "Depreciation Expense", "attrs": {"account_type": "Expense", "budget_method": "capex"}},
    # currencies
    {"dim_type": "currency", "code": "USD", "name": "US Dollar", "attrs": {"symbol": "$"}},
    {"dim_type": "currency", "code": "AED", "name": "UAE Dirham", "attrs": {"symbol": "د.إ"}},
    {"dim_type": "currency", "code": "EUR", "name": "Euro", "attrs": {"symbol": "€"}},
    # scenarios
    {"dim_type": "scenario", "code": "ACT", "name": "Actual", "attrs": {"scenario_type": "Actual"}},
    {"dim_type": "scenario", "code": "BUD", "name": "Budget", "attrs": {"scenario_type": "Budget"}},
    {"dim_type": "scenario", "code": "FCT", "name": "Forecast", "attrs": {"scenario_type": "Forecast"}},
    # versions
    {"dim_type": "version", "code": "V1", "name": "Working", "attrs": {"version_type": "Working"}},
    {"dim_type": "version", "code": "V2", "name": "First Pass", "attrs": {"version_type": "Baseline"}},
    {"dim_type": "version", "code": "VF", "name": "Final Approved", "attrs": {"version_type": "Final"}},
    # drivers
    {"dim_type": "driver", "code": "DRV01", "name": "Number of Units Sold", "attrs": {"unit": "units", "formula_hint": "Revenue = Units Sold × Selling Price"}},
    {"dim_type": "driver", "code": "DRV02", "name": "Selling Price", "attrs": {"unit": "amount", "formula_hint": "Revenue = Units Sold × Selling Price"}},
    {"dim_type": "driver", "code": "DRV03", "name": "Number of Customers", "attrs": {"unit": "count", "formula_hint": "Revenue = Customers × ARPC"}},
    {"dim_type": "driver", "code": "DRV04", "name": "Avg Revenue per Customer", "attrs": {"unit": "amount", "formula_hint": "Revenue = Customers × ARPC"}},
    {"dim_type": "driver", "code": "DRV05", "name": "Number of Employees", "attrs": {"unit": "count", "formula_hint": "Training = Employees × Cost per Employee"}},
    {"dim_type": "driver", "code": "DRV06", "name": "Training Cost per Employee", "attrs": {"unit": "amount", "formula_hint": "Training = Employees × Cost per Employee"}},
    {"dim_type": "driver", "code": "DRV07", "name": "Number of ATMs", "attrs": {"unit": "count", "formula_hint": "ATM Maint = ATMs × Cost per ATM"}},
    {"dim_type": "driver", "code": "DRV08", "name": "Maintenance Cost per ATM", "attrs": {"unit": "amount", "formula_hint": "ATM Maint = ATMs × Cost per ATM"}},
    # asset categories
    {"dim_type": "asset_category", "code": "IT-HW", "name": "IT Hardware", "attrs": {"useful_life_months": 36, "depreciation_expense_account": "70100", "asset_cost_account": "15100", "accum_deprn_account": "15900", "cip_cost_account": "15500"}},
    {"dim_type": "asset_category", "code": "FURN", "name": "Furniture & Fixtures", "attrs": {"useful_life_months": 60, "depreciation_expense_account": "70100", "asset_cost_account": "15200", "accum_deprn_account": "15900", "cip_cost_account": "15500"}},
    {"dim_type": "asset_category", "code": "BLDG", "name": "Buildings & Leasehold", "attrs": {"useful_life_months": 240, "depreciation_expense_account": "70100", "asset_cost_account": "15300", "accum_deprn_account": "15900", "cip_cost_account": "15500"}},
    # grades & positions
    {"dim_type": "grade", "code": "G1", "name": "Grade 1 — Officer"},
    {"dim_type": "grade", "code": "G2", "name": "Grade 2 — Senior Officer"},
    {"dim_type": "grade", "code": "G3", "name": "Grade 3 — Manager"},
    {"dim_type": "position", "code": "P01", "name": "Financial Analyst"},
    {"dim_type": "position", "code": "P02", "name": "Relationship Manager"},
    {"dim_type": "position", "code": "P03", "name": "Branch Manager"},
]


def register(api: APIRouter, db, get_current_user, *, new_id) -> None:

    async def _get_role(user: dict) -> str:
        if user.get("role") in ("admin", "product_admin"):
            return "admin"
        rec = await db.epbcs_user_roles.find_one(
            {"tenant_id": _tid(user), "user_email": user.get("email", "")})
        return rec["epbcs_role"] if rec else "viewer"

    async def _require_admin(user: dict):
        if await _get_role(user) != "admin":
            raise HTTPException(403, "EPBCS admin role required")

    # ===== Forms catalog & access ===========================================
    @api.get("/epbcs/forms")
    async def list_forms(user: dict = Depends(get_current_user)):
        return {"forms": FORMS, "roles": ROLES, "permissions": PERMS}

    @api.get("/epbcs/my-access")
    async def my_access(user: dict = Depends(get_current_user)):
        role = await _get_role(user)
        saved = await db.epbcs_role_matrix.find_one({"tenant_id": _tid(user)}, {"_id": 0})
        matrix = (saved or {}).get("matrix") or _default_matrix()
        return {"role": role, "permissions": matrix.get(role, {})}

    # ===== Role matrix ======================================================
    @api.get("/epbcs/role-matrix")
    async def get_role_matrix(user: dict = Depends(get_current_user)):
        saved = await db.epbcs_role_matrix.find_one({"tenant_id": _tid(user)}, {"_id": 0})
        return {"matrix": (saved or {}).get("matrix") or _default_matrix(),
                "is_default": not bool(saved)}

    @api.post("/epbcs/role-matrix")
    async def save_role_matrix(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        matrix = body.get("matrix") or {}
        valid_forms = {f["key"] for f in FORMS}
        for role, row in matrix.items():
            if role not in ROLES:
                raise HTTPException(400, f"Unknown role: {role}")
            for fk, perm in row.items():
                if fk not in valid_forms or perm not in PERMS:
                    raise HTTPException(400, f"Invalid entry {role}/{fk}={perm}")
        await db.epbcs_role_matrix.update_one(
            {"tenant_id": _tid(user)},
            {"$set": {"tenant_id": _tid(user), "matrix": matrix,
                      "updated_at": _iso_now(), "updated_by": user.get("email", "")}},
            upsert=True)
        return {"ok": True}

    @api.post("/epbcs/role-matrix/reset")
    async def reset_role_matrix(user: dict = Depends(get_current_user)):
        await _require_admin(user)
        await db.epbcs_role_matrix.delete_one({"tenant_id": _tid(user)})
        return {"matrix": _default_matrix(), "is_default": True}

    # ===== User access ======================================================
    @api.get("/epbcs/users")
    async def list_epbcs_users(user: dict = Depends(get_current_user)):
        tid = _tid(user)
        comp = (user.get("company") or "").strip()
        users = await db.users.find(
            {"company": {"$regex": f"^{comp}$", "$options": "i"}} if comp else {"id": user["id"]},
            {"_id": 0, "email": 1, "name": 1, "role": 1}).to_list(500)
        roles = {r["user_email"]: r["epbcs_role"]
                 async for r in db.epbcs_user_roles.find({"tenant_id": tid})}
        for u in users:
            u["epbcs_role"] = ("admin" if u.get("role") in ("admin", "product_admin")
                               else roles.get(u["email"], "viewer"))
            u["is_platform_admin"] = u.get("role") in ("admin", "product_admin")
        return users

    @api.post("/epbcs/user-roles")
    async def assign_user_role(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        email, role = body.get("email", "").strip(), body.get("epbcs_role", "")
        if not email or role not in ROLES:
            raise HTTPException(400, "email and valid epbcs_role required")
        await db.epbcs_user_roles.update_one(
            {"tenant_id": _tid(user), "user_email": email},
            {"$set": {"tenant_id": _tid(user), "user_email": email,
                      "epbcs_role": role, "updated_at": _iso_now(),
                      "updated_by": user.get("email", "")}},
            upsert=True)
        return {"ok": True}

    # ===== Dimension masters ================================================
    @api.get("/epbcs/dimensions")
    async def list_dimensions(dim_type: str = "", user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if dim_type:
            q["dim_type"] = dim_type
        return await db.epbcs_dimensions.find(q, {"_id": 0}).sort([("dim_type", 1), ("code", 1)]).to_list(5000)

    @api.post("/epbcs/dimensions")
    async def upsert_dimension(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """body: {id?, dim_type, code, name, parent_code?, attrs?}"""
        await _require_admin(user)
        if body.get("dim_type") not in DIM_TYPES:
            raise HTTPException(400, f"dim_type must be one of {DIM_TYPES}")
        if not body.get("code") or not body.get("name"):
            raise HTTPException(400, "code and name required")
        doc = {
            "id":          body.get("id") or new_id(),
            "tenant_id":   _tid(user),
            "dim_type":    body["dim_type"],
            "code":        body["code"].strip(),
            "name":        body["name"].strip(),
            "parent_code": body.get("parent_code", ""),
            "attrs":       body.get("attrs", {}),
            "updated_at":  _iso_now(),
            "updated_by":  user.get("email", ""),
        }
        await db.epbcs_dimensions.update_one(
            {"tenant_id": doc["tenant_id"], "dim_type": doc["dim_type"], "code": doc["code"]},
            {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epbcs/dimensions/{dim_id}")
    async def delete_dimension(dim_id: str, user: dict = Depends(get_current_user)):
        await _require_admin(user)
        await db.epbcs_dimensions.delete_one({"id": dim_id, "tenant_id": _tid(user)})
        return {"ok": True}

    # ===== Budget cycle settings ============================================
    @api.get("/epbcs/settings")
    async def get_settings(user: dict = Depends(get_current_user)):
        doc = await db.epbcs_settings.find_one({"tenant_id": _tid(user)}, {"_id": 0})
        return doc or {
            "tenant_id": _tid(user), "current_year": "FY26", "budget_year": "FY27",
            "budget_start": "2027-01", "budget_end": "2028-12",
            "actuals_through": "2026-07", "base_currency": "USD", "is_default": True,
        }

    @api.post("/epbcs/settings")
    async def save_settings(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        doc = {
            "tenant_id":       _tid(user),
            "current_year":    body.get("current_year", "FY26"),
            "budget_year":     body.get("budget_year", "FY27"),
            "budget_start":    body.get("budget_start", "2027-01"),
            "budget_end":      body.get("budget_end", "2028-12"),
            "actuals_through": body.get("actuals_through", "2026-07"),
            "base_currency":   body.get("base_currency", "USD"),
            "updated_at":      _iso_now(),
            "updated_by":      user.get("email", ""),
        }
        await db.epbcs_settings.update_one(
            {"tenant_id": doc["tenant_id"]}, {"$set": doc}, upsert=True)
        return doc

    # ===== Demo seed ========================================================
    @api.post("/epbcs/seed-demo")
    async def seed_demo(user: dict = Depends(get_current_user)):
        await _require_admin(user)
        tid = _tid(user)
        created = 0
        for d in DEMO_DIMENSIONS:
            doc = {**d, "id": new_id(), "tenant_id": tid,
                   "parent_code": d.get("parent_code", ""),
                   "attrs": d.get("attrs", {}),
                   "updated_at": _iso_now(), "updated_by": user.get("email", "")}
            res = await db.epbcs_dimensions.update_one(
                {"tenant_id": tid, "dim_type": doc["dim_type"], "code": doc["code"]},
                {"$setOnInsert": doc}, upsert=True)
            if res.upserted_id:
                created += 1
        return {"ok": True, "created": created, "total": len(DEMO_DIMENSIONS)}

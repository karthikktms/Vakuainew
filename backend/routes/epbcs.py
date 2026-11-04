"""EPBCS — Planning & Budgeting Cloud Services module.

Phase 1 (live): Setup Masters, Budget Cycle settings, Role Matrix, User Access.
Phases 2-5 (scaffolded): Revenue, OpEx, CapEx, Workforce, Financial Statements.

Collections (all tenant-tagged):
  epbcs_dimensions   — all master members (entity, division, line_of_business, department,
                       account, currency, scenario, version, driver, asset_category, grade, position)
  epbcs_settings     — one doc per tenant: budget cycle configuration
  epbcs_role_matrix  — one doc per tenant: role -> form -> permission
  epbcs_user_roles   — per-user EPBCS role assignment
"""
from datetime import date, datetime, timezone
import asyncio
import base64
import io
import re

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response as FastResponse
from fastapi.responses import StreamingResponse

from email_helper import send_email, smtp_configured
from epbcs_excel import wb_income_statement, wb_grid, wb_capex_review
from epbcs_calc import (month_range, compute_series, eval_formula,
                        even_spread, demo_actual, depreciation_series,
                        BASELINES, FC_BASELINES)
from epbcs_hospitality import (ROW_DEFS as HOSP_ROW_DEFS, GROUP_LABELS as HOSP_GROUP_LABELS,
                               is_hosp_manual, compute_hospitality, demo_seed_hospitality)


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


DIM_TYPES = [
    "entity", "division", "line_of_business", "department", "account", "currency",
    "scenario", "version", "driver", "asset_category", "grade", "position", "product",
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
    {"key": "revenue_product",         "label": "Product Based Revenue Budgeting",         "phase": 2, "section": "revenue",   "kind": "input"},
    {"key": "revenue_hosp_form1",      "label": "Hospitality Revenue — CY Forecast",       "phase": 2, "section": "revenue",   "kind": "input"},
    {"key": "revenue_hosp_form2",      "label": "Hospitality Revenue — Budget Year",       "phase": 2, "section": "revenue",   "kind": "input"},
    {"key": "opex_contract",           "label": "Contract Based Expenses",                 "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_driver",             "label": "Driver Based Expense Budgeting",          "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_other",              "label": "Other Expenses Budgeting",                "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_hosp_form1",         "label": "Hospitality Expense — CY Forecast",       "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_hosp_form2",         "label": "Hospitality Expense — Budget Year",       "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_material",          "label": "Material Cost Budgeting",                 "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_fuel",              "label": "Fuel Cost Budgeting",                     "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_fleet",             "label": "Transportation Fleet Expense Budgeting",  "phase": 2, "section": "opex",      "kind": "input"},
    {"key": "opex_bom_master",        "label": "Material BOM Master",                     "phase": 2, "section": "opex",      "kind": "master"},
    {"key": "opex_transport_setup",   "label": "Transportation Expense Setup",            "phase": 2, "section": "opex",      "kind": "master"},
    # Phase 3 — CapEx & Depreciation
    {"key": "capex_wbs",               "label": "Project CapEx — WBS Budget",              "phase": 3, "section": "capex",     "kind": "input"},
    {"key": "capex_capital_planning",  "label": "Capital Planning & Depreciation Forecast", "phase": 3, "section": "capex",    "kind": "review"},
    {"key": "capex_non_project",       "label": "Non-Project CapEx (Direct Procurement)",  "phase": 3, "section": "capex",     "kind": "input"},
    {"key": "capex_asset_categories",  "label": "Asset Category Masters",                  "phase": 3, "section": "capex",     "kind": "master"},
    {"key": "capex_valid_combinations","label": "Valid Combinations (Division × Asset Category)", "phase": 3, "section": "capex",    "kind": "master"},
    {"key": "capex_review",            "label": "CapEx Review Form",                       "phase": 3, "section": "capex",     "kind": "review"},
    # Phase 4 — Workforce
    {"key": "wf_increment",            "label": "Increment Assumptions",                   "phase": 4, "section": "workforce", "kind": "input"},
    {"key": "wf_attrition",            "label": "Employee Attrition / Notice Period",      "phase": 4, "section": "workforce", "kind": "input"},
    {"key": "wf_existing",             "label": "Existing Employees Details",              "phase": 4, "section": "workforce", "kind": "input"},
    {"key": "wf_new_hires",            "label": "New Hires Request",                       "phase": 4, "section": "workforce", "kind": "input"},
    {"key": "wf_grade_pay",            "label": "Grade Pay Scale",                         "phase": 4, "section": "workforce", "kind": "master"},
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
    # accounts
    {"dim_type": "account", "code": "40100", "name": "Product Sales Revenue", "attrs": {"account_type": "Revenue", "budget_method": "driver", "driver_formula": "DRV01 * DRV02"}},
    {"dim_type": "account", "code": "40200", "name": "Service Fee Income", "attrs": {"account_type": "Revenue", "budget_method": "driver", "driver_formula": "DRV03 * DRV04"}},
    {"dim_type": "account", "code": "40300", "name": "Contract Revenue", "attrs": {"account_type": "Revenue", "budget_method": "contract"}},
    {"dim_type": "account", "code": "40150", "name": "Bread Sales Revenue", "attrs": {"account_type": "Revenue", "budget_method": "product"}},
    {"dim_type": "account", "code": "40151", "name": "Cloud Suite License Revenue", "attrs": {"account_type": "Revenue", "budget_method": "product"}},
    {"dim_type": "account", "code": "40152", "name": "Analytics Add-on Revenue", "attrs": {"account_type": "Revenue", "budget_method": "product"}},
    {"dim_type": "account", "code": "40153", "name": "Premium Support Revenue", "attrs": {"account_type": "Revenue", "budget_method": "product"}},
    {"dim_type": "account", "code": "40900", "name": "Other Income", "attrs": {"account_type": "Revenue", "budget_method": "other"}},
    {"dim_type": "account", "code": "50100", "name": "Training Expenses", "attrs": {"account_type": "Expense", "budget_method": "driver", "driver_formula": "DRV05 * DRV06"}},
    {"dim_type": "account", "code": "50200", "name": "ATM Maintenance Cost", "attrs": {"account_type": "Expense", "budget_method": "driver", "driver_formula": "DRV07 * DRV08"}},
    {"dim_type": "account", "code": "50300", "name": "Outsourcing Contracts", "attrs": {"account_type": "Expense", "budget_method": "contract"}},
    {"dim_type": "account", "code": "50900", "name": "Other Operating Expenses", "attrs": {"account_type": "Expense", "budget_method": "other"}},
    {"dim_type": "account", "code": "510001", "name": "Raw Material — Sugar", "attrs": {"account_type": "Expense", "budget_method": "material"}},
    {"dim_type": "account", "code": "510002", "name": "Raw Material — Coffee Beans", "attrs": {"account_type": "Expense", "budget_method": "material"}},
    {"dim_type": "account", "code": "510003", "name": "Spares & Tools", "attrs": {"account_type": "Expense", "budget_method": "material"}},
    {"dim_type": "account", "code": "520001", "name": "Diesel Expenses", "attrs": {"account_type": "Expense", "budget_method": "fuel"}},
    {"dim_type": "account", "code": "520002", "name": "Petrol Expenses", "attrs": {"account_type": "Expense", "budget_method": "fuel"}},
    {"dim_type": "account", "code": "530001", "name": "Vehicle Inspection Fee", "attrs": {"account_type": "Expense", "budget_method": "fleet"}},
    {"dim_type": "account", "code": "530002", "name": "Vehicle Renewal Fee", "attrs": {"account_type": "Expense", "budget_method": "fleet"}},
    {"dim_type": "account", "code": "530003", "name": "Vehicle Maintenance Expense", "attrs": {"account_type": "Expense", "budget_method": "fleet"}},
    {"dim_type": "account", "code": "530004", "name": "GPS & Other Fleet Charges", "attrs": {"account_type": "Expense", "budget_method": "fleet"}},
    {"dim_type": "account", "code": "60100", "name": "Basic Salary", "attrs": {"account_type": "Expense", "budget_method": "workforce"}},
    {"dim_type": "account", "code": "60200", "name": "Housing Allowance", "attrs": {"account_type": "Expense", "budget_method": "workforce"}},
    {"dim_type": "account", "code": "60300", "name": "Transport Allowance", "attrs": {"account_type": "Expense", "budget_method": "workforce"}},
    {"dim_type": "account", "code": "70100", "name": "Depreciation Expense", "attrs": {"account_type": "Expense", "budget_method": "capex"}},
    # balance sheet accounts
    {"dim_type": "account", "code": "10100", "name": "Cash & Bank", "attrs": {"account_type": "Asset", "budget_method": "manual"}},
    {"dim_type": "account", "code": "12100", "name": "Loans & Advances", "attrs": {"account_type": "Asset", "budget_method": "manual"}},
    {"dim_type": "account", "code": "20100", "name": "Customer Deposits", "attrs": {"account_type": "Liability", "budget_method": "manual"}},
    {"dim_type": "account", "code": "21100", "name": "Borrowings", "attrs": {"account_type": "Liability", "budget_method": "manual"}},
    {"dim_type": "account", "code": "30100", "name": "Share Capital", "attrs": {"account_type": "Equity", "budget_method": "manual"}},
    {"dim_type": "account", "code": "30200", "name": "Retained Earnings", "attrs": {"account_type": "Equity", "budget_method": "manual"}},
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
    # drivers
    {"dim_type": "driver", "code": "DRV01", "name": "Number of Units Sold", "attrs": {"unit": "units", "formula_hint": "Revenue = Units Sold × Selling Price"}},
    {"dim_type": "driver", "code": "DRV02", "name": "Selling Price", "attrs": {"unit": "amount", "formula_hint": "Revenue = Units Sold × Selling Price"}},
    {"dim_type": "driver", "code": "DRV03", "name": "Number of Customers", "attrs": {"unit": "count", "formula_hint": "Revenue = Customers × ARPC"}},
    {"dim_type": "driver", "code": "DRV04", "name": "Avg Revenue per Customer", "attrs": {"unit": "amount", "formula_hint": "Revenue = Customers × ARPC"}},
    {"dim_type": "driver", "code": "DRV05", "name": "Number of Employees", "attrs": {"unit": "count", "formula_hint": "Training = Employees × Cost per Employee"}},
    {"dim_type": "driver", "code": "DRV06", "name": "Training Cost per Employee", "attrs": {"unit": "amount", "formula_hint": "Training = Employees × Cost per Employee"}},
    {"dim_type": "driver", "code": "DRV07", "name": "Number of ATMs", "attrs": {"unit": "count", "formula_hint": "ATM Maint = ATMs × Cost per ATM"}},
    {"dim_type": "driver", "code": "DRV08", "name": "Maintenance Cost per ATM", "attrs": {"unit": "amount", "formula_hint": "ATM Maint = ATMs × Cost per ATM"}},
    # material cost products (finished goods / raw materials)
    {"dim_type": "product", "code": "FG_BREAD", "name": "Bread", "attrs": {"type": "FG", "unit": "units", "account_mapping": "40150"}},
    {"dim_type": "product", "code": "RM_SUGAR", "name": "Sugar", "attrs": {"type": "RM", "unit": "kg", "account_mapping": "510001"}},
    {"dim_type": "product", "code": "RM_COFFEE", "name": "Coffee Beans", "attrs": {"type": "RM", "unit": "kg", "account_mapping": "510002"}},
    {"dim_type": "product", "code": "RM_SPARES", "name": "Spares & Tools", "attrs": {"type": "RM", "unit": "units", "account_mapping": "510003"}},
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
    # products (SKU-level revenue budgeting)
    {"dim_type": "product", "code": "PROD01", "name": "Cloud Suite License", "attrs": {"type": "FG", "account_mapping": "40151"}},
    {"dim_type": "product", "code": "PROD02", "name": "Analytics Add-on", "attrs": {"type": "FG", "account_mapping": "40152"}},
    {"dim_type": "product", "code": "PROD03", "name": "Premium Support Plan", "attrs": {"type": "FG", "account_mapping": "40153"}},
    # hospitality demo entity/division
    {"dim_type": "entity", "code": "E300", "name": "Vaku Hospitality Group", "attrs": {"base_currency": "AED"}},
    {"dim_type": "division", "code": "D40", "name": "Hospitality"},
]


def register(api: APIRouter, db, get_current_user, *, new_id, emergent_key: str = "") -> None:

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

    @api.get("/epbcs/products/audit")
    async def audit_products(user: dict = Depends(get_current_user)):
        """Scan all Product masters for missing/broken account mappings so BOM/Material/Product-Revenue
        rows never silently disappear from the budget grids."""
        tid = _tid(user)
        products = await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "product"}, {"_id": 0}).sort("code", 1).to_list(2000)
        accounts = {a["code"]: a async for a in db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "account"}, {"_id": 0})}
        issues = []
        for p in products:
            mapping = str((p.get("attrs") or {}).get("account_mapping") or "").strip()
            ptype = (p.get("attrs") or {}).get("type", "")
            if not mapping:
                issues.append({"code": p["code"], "name": p["name"], "type": ptype,
                              "account_mapping": "", "issue": "missing",
                              "detail": "No account mapped — its Total Cost/Revenue row will not appear."})
                continue
            acct = accounts.get(mapping)
            if not acct:
                issues.append({"code": p["code"], "name": p["name"], "type": ptype,
                              "account_mapping": mapping, "issue": "broken",
                              "detail": f"Mapped account '{mapping}' does not exist — it was likely "
                                        "deleted or renamed. Its row will not appear."})
                continue
            expected = "Revenue" if ptype == "FG" else "Expense"
            if acct.get("attrs", {}).get("account_type") != expected:
                issues.append({"code": p["code"], "name": p["name"], "type": ptype,
                              "account_mapping": mapping, "issue": "mismatched",
                              "detail": f"Account '{mapping}' is {acct.get('attrs', {}).get('account_type', '?')} "
                                        f"type, expected {expected} for a {ptype} product."})
        return {"checked": len(products), "issues": issues}

    DIM_LABELS = {"entity": "Entities", "division": "Divisions",
                  "line_of_business": "Lines of Business", "department": "Departments",
                  "account": "Accounts", "currency": "Currencies", "scenario": "Scenarios",
                  "version": "Versions", "driver": "Drivers", "asset_category": "Asset Categories",
                  "grade": "Grades", "position": "Positions", "product": "Products"}

    async def _dim_referenced(tid: str, dim_type: str, code: str) -> str:
        """Return a human label of where this member is referenced, or ''."""
        checks = {
            "entity": [
                (db.epbcs_budget_lines, {"pov.entity": code}, "budget lines"),
                (db.epbcs_actuals, {"entity": code}, "actuals"),
                (db.epbcs_projects, {"pov.entity": code}, "WBS projects"),
                (db.epbcs_assets, {"pov.entity": code}, "asset purchases"),
                (db.epbcs_employees, {"pov.entity": code}, "employees"),
            ],
            "division": [
                (db.epbcs_budget_lines, {"pov.division": code}, "budget lines"),
                (db.epbcs_projects, {"division": code}, "WBS projects"),
                (db.epbcs_assets, {"division": code}, "asset purchases"),
                (db.epbcs_valid_combos, {"division": code}, "valid combinations"),
            ],
            "account": [
                (db.epbcs_budget_lines, {"account": code}, "budget lines"),
                (db.epbcs_actuals, {"account": code}, "actuals"),
                (db.epbcs_contracts, {"account": code}, "contracts"),
            ],
            "currency": [
                (db.epbcs_dimensions, {"dim_type": "entity", "attrs.base_currency": code}, "entity masters"),
                (db.epbcs_settings, {"base_currency": code}, "budget cycle settings"),
            ],
            "asset_category": [
                (db.epbcs_assets, {"asset_category": code}, "asset purchases"),
                (db.epbcs_projects, {"tasks.asset_category": code}, "WBS tasks"),
                (db.epbcs_valid_combos, {"asset_category": code}, "valid combinations"),
            ],
            "grade": [
                (db.epbcs_employees, {"grade": code}, "employees"),
                (db.epbcs_new_hires, {"grade": code}, "new hires"),
                (db.epbcs_pay_scales, {"code": code}, "pay scales"),
            ],
            "position": [
                (db.epbcs_employees, {"position": code}, "employees"),
            ],
            "scenario": [(db.epbcs_budget_lines, {"pov.scenario": code}, "budget lines")],
            "version": [(db.epbcs_budget_lines, {"pov.version": code}, "budget lines")],
        }
        for coll, q, label in checks.get(dim_type, []):
            if await coll.find_one({"tenant_id": tid, **q}, {"_id": 1}):
                return label
        return ""

    def _validate_dim_attrs(dim_type: str, attrs: dict):
        if dim_type == "entity" and not (attrs.get("base_currency") or "").strip():
            raise HTTPException(400, "Base Currency is mandatory for Entities")
        if dim_type == "account":
            if attrs.get("account_type") not in ("Revenue", "Expense", "Asset", "Liability", "Equity"):
                raise HTTPException(400, "Account Type is mandatory (Revenue, Expense, Asset, Liability or Equity)")
        if dim_type == "asset_category":
            try:
                life = float(attrs.get("useful_life_months") or 0)
            except (TypeError, ValueError):
                life = 0
            if life <= 0 or life != int(life):
                raise HTTPException(400, "Useful Life (months) is mandatory and must be a positive whole number")
            attrs["useful_life_months"] = int(life)
            for k, lbl in (("depreciation_expense_account", "Deprn Expense A/c"),
                           ("asset_cost_account", "Asset Cost A/c"),
                           ("accum_deprn_account", "Accum Deprn A/c"),
                           ("cip_cost_account", "CIP Cost A/c")):
                if not str(attrs.get(k) or "").strip():
                    raise HTTPException(400, f"{lbl} is mandatory for Asset Categories")
        if dim_type == "driver" and not attrs.get("role"):
            if attrs.get("measure") not in ("Units", "Amount", "Percentage", "Rate", "Count"):
                raise HTTPException(
                    400, "Measure is mandatory for Drivers (Units, Amount, Percentage, Rate or Count)")
        if dim_type == "product":
            if attrs.get("type") not in ("FG", "RM"):
                raise HTTPException(400, "Type is mandatory for Products (FG or RM)")
            if not str(attrs.get("account_mapping") or "").strip():
                raise HTTPException(400, "Account Mapping is mandatory for Products")

    @api.post("/epbcs/dimensions")
    async def upsert_dimension(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """body: {id?, dim_type, code, name, parent_code?, attrs?}"""
        await _require_admin(user)
        if body.get("dim_type") not in DIM_TYPES:
            raise HTTPException(400, f"dim_type must be one of {DIM_TYPES}")
        if not body.get("code") or not body.get("name"):
            raise HTTPException(400, "code and name required")
        tid = _tid(user)
        dim_type, code = body["dim_type"], body["code"].strip()
        attrs = body.get("attrs", {}) or {}
        _validate_dim_attrs(dim_type, attrs)
        if dim_type == "entity":
            curr = (attrs.get("base_currency") or "").strip()
            has_currencies = await db.epbcs_dimensions.find_one(
                {"tenant_id": tid, "dim_type": "currency"}, {"_id": 1})
            if has_currencies and not await db.epbcs_dimensions.find_one(
                    {"tenant_id": tid, "dim_type": "currency", "code": curr}, {"_id": 1}):
                raise HTTPException(400, f"Base Currency '{curr}' is not defined in the Currency masters")
        same_code = await db.epbcs_dimensions.find_one(
            {"tenant_id": tid, "dim_type": dim_type, "code": code})
        label = DIM_LABELS.get(dim_type, dim_type)
        doc = {
            "tenant_id":   tid,
            "dim_type":    dim_type,
            "code":        code,
            "name":        body["name"].strip(),
            "parent_code": body.get("parent_code", ""),
            "attrs":       attrs,
            "updated_at":  _iso_now(),
            "updated_by":  user.get("email", ""),
        }
        if body.get("id"):
            current = await db.epbcs_dimensions.find_one({"id": body["id"], "tenant_id": tid})
            if not current:
                raise HTTPException(404, "Member not found")
            if code != current["code"]:
                ref = await _dim_referenced(tid, dim_type, current["code"])
                if ref:
                    raise HTTPException(
                        400, f"Code '{current['code']}' cannot be changed — it is already referenced in {ref}.")
                if same_code:
                    raise HTTPException(400, f"Code '{code}' already exists in {label}.")
            doc["id"] = body["id"]
            await db.epbcs_dimensions.update_one(
                {"id": body["id"], "tenant_id": tid}, {"$set": doc})
        else:
            if same_code:
                raise HTTPException(
                    400, f"Code '{code}' already exists in {label} — edit the existing member instead of creating a duplicate.")
            doc["id"] = new_id()
            await db.epbcs_dimensions.insert_one(dict(doc))
        return doc

    @api.delete("/epbcs/dimensions/{dim_id}")
    async def delete_dimension(dim_id: str, user: dict = Depends(get_current_user)):
        await _require_admin(user)
        await db.epbcs_dimensions.delete_one({"id": dim_id, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.get("/epbcs/driver-setup")
    async def driver_setup(user: dict = Depends(get_current_user)):
        if await _perm(user, "setup_masters") == "none":
            raise HTTPException(403, "No access")
        tid = _tid(user)
        dims = await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": {"$in": ["account", "driver"]}}, {"_id": 0}).to_list(5000)
        accounts = [d for d in dims if d["dim_type"] == "account"
                    and d.get("attrs", {}).get("account_type") in ("Revenue", "Expense")
                    and d.get("attrs", {}).get("budget_method") == "driver"]
        drivers = [d for d in dims if d["dim_type"] == "driver" and not d.get("attrs", {}).get("role")]
        return {"accounts": accounts, "drivers": drivers}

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

    # ===== Phase 2: budgeting grids & contracts =============================
    GRID_FORMS = {
        "revenue_other":     ({"Revenue"}, {"other", "manual", ""}),
        "revenue_driver":    ({"Revenue"}, {"driver"}),
        "opex_other":        ({"Expense"}, {"other", "manual", ""}),
        "opex_driver":       ({"Expense"}, {"driver"}),
        "fin_balance_sheet": ({"Asset", "Liability", "Equity"}, None),
    }
    CONTRACT_FORMS = {"revenue_contract": "Revenue", "opex_contract": "Expense"}
    POV_KEYS = ("entity", "division", "line_of_business", "department", "currency", "version")

    async def _perm(user: dict, form: str) -> str:
        role = await _get_role(user)
        saved = await db.epbcs_role_matrix.find_one({"tenant_id": _tid(user)})
        matrix = (saved or {}).get("matrix") or _default_matrix()
        row = matrix.get(role, {})
        if form in row:
            return row[form]
        # form was added after this tenant's matrix was saved — fall back to the default
        return _default_matrix().get(role, {}).get(form, "none")

    def _scenario_for_month(m: str, actuals_through: str, cy_year: int) -> str:
        if m <= actuals_through:
            return "Actual"
        return "Forecast" if int(m[:4]) == cy_year else "Budget"

    async def _cycle(tid: str) -> dict:
        s = await db.epbcs_settings.find_one({"tenant_id": tid}) or {}
        actuals_through = s.get("actuals_through", "2026-07")
        cy = int(actuals_through[:4])
        budget_start = s.get("budget_start", "2027-01")
        budget_end = s.get("budget_end", "2028-12")
        months_cy = month_range(f"{cy}-01", f"{cy}-12")
        months = months_cy + [m for m in month_range(budget_start, budget_end) if m > months_cy[-1]]
        return {"months": months, "actuals_through": actuals_through, "cy_year": cy,
                "budget_months": month_range(budget_start, budget_end),
                "scenario_by_month": {m: _scenario_for_month(m, actuals_through, cy) for m in months}}

    def _pov_key(pov: dict) -> str:
        return "|".join((pov.get(k) or "") for k in POV_KEYS)

    async def _actuals_map(tid: str, entity: str, codes: list[str]) -> dict:
        out = {c: {} for c in codes}
        async for a in db.epbcs_actuals.find({"tenant_id": tid, "entity": entity, "code": {"$in": codes}}):
            out.setdefault(a["code"], {})[a["month"]] = a["value"]
        return out

    def _calc_cfg(line: dict) -> dict:
        """Forecasting/Budgeting calc settings with fallback to legacy single-baseline docs."""
        legacy_b = line.get("baseline", "prior_month")
        legacy_i = line.get("increment_pct", 0)
        return {
            "baseline_fc": line.get("baseline_fc") or (legacy_b if legacy_b in FC_BASELINES else "prior_month"),
            "inc_fc": float(line.get("increment_fc", legacy_i) or 0),
            "baseline_bud": line.get("baseline_bud") or legacy_b,
            "inc_bud": float(line.get("increment_bud", legacy_i) or 0),
        }

    def _row_cfg(line: dict) -> dict:
        c = _calc_cfg(line)
        return {"baseline_fc": c["baseline_fc"], "increment_fc": c["inc_fc"],
                "baseline_bud": c["baseline_bud"], "increment_bud": c["inc_bud"]}

    async def _products_by_type(tid: str, ptype: str) -> list:
        return await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "product", "attrs.type": ptype}, {"_id": 0}).to_list(500)

    async def _vehicles(tid: str) -> list:
        return await db.epbcs_vehicles.find({"tenant_id": tid}, {"_id": 0}).to_list(500)

    # ---- Material BOM Master ------------------------------------------------
    @api.post("/epbcs/bom-master/list")
    async def list_bom(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "opex_bom_master")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        entity = body.get("entity", "")
        rows = await db.epbcs_bom_master.find(
            {"tenant_id": tid, "entity": entity}, {"_id": 0}).to_list(1000)
        fgs = await _products_by_type(tid, "FG")
        rms = await _products_by_type(tid, "RM")
        return {"rows": rows, "perm": perm, "finished_goods": fgs, "raw_materials": rms}

    @api.post("/epbcs/bom-master")
    async def upsert_bom(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "opex_bom_master") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        entity, fg, rm = body.get("entity", ""), body.get("finished_good", ""), body.get("raw_material", "")
        if not (entity and fg and rm):
            raise HTTPException(400, "Entity, Finished Good and Raw Material are required")
        fg_codes = {d["code"] for d in await _products_by_type(tid, "FG")}
        rm_codes = {d["code"] for d in await _products_by_type(tid, "RM")}
        if fg not in fg_codes:
            raise HTTPException(400, f"'{fg}' is not a Product master member with Type = FG")
        if rm not in rm_codes:
            raise HTTPException(400, f"'{rm}' is not a Product master member with Type = RM")
        try:
            qty = float(body.get("qty", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Quantity must be a valid number")
        if qty <= 0:
            raise HTTPException(400, "Quantity must be greater than zero")
        await db.epbcs_bom_master.update_one(
            {"tenant_id": tid, "entity": entity, "finished_good": fg, "raw_material": rm},
            {"$set": {"qty": qty, "updated_at": _iso_now(), "updated_by": user.get("email", "")},
             "$setOnInsert": {"id": new_id(), "tenant_id": tid, "entity": entity,
                              "finished_good": fg, "raw_material": rm}},
            upsert=True)
        return {"ok": True}

    @api.delete("/epbcs/bom-master/{bid}")
    async def delete_bom(bid: str, user: dict = Depends(get_current_user)):
        if await _perm(user, "opex_bom_master") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        await db.epbcs_bom_master.delete_one({"id": bid, "tenant_id": _tid(user)})
        return {"ok": True}

    # ---- Transportation Expense Setup --------------------------------------
    @api.post("/epbcs/transport-expenses/list")
    async def list_transport_expenses(user: dict = Depends(get_current_user)):
        perm = await _perm(user, "opex_transport_setup")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        expenses = await db.epbcs_transport_expenses.find({"tenant_id": tid}, {"_id": 0}).to_list(200)
        accounts = await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "account", "attrs.account_type": "Expense"}, {"_id": 0}).to_list(500)
        return {"expenses": expenses, "accounts": accounts, "perm": perm}

    @api.post("/epbcs/transport-expenses")
    async def upsert_transport_expense(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "opex_transport_setup") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        name = (body.get("expense_name") or "").strip()
        account_code = (body.get("account_code") or "").strip()
        if not name:
            raise HTTPException(400, "Expense Name is mandatory")
        if not account_code:
            raise HTTPException(400, "Account Mapping is mandatory")
        acct = await db.epbcs_dimensions.find_one(
            {"tenant_id": tid, "dim_type": "account", "code": account_code, "attrs.account_type": "Expense"})
        if not acct:
            raise HTTPException(400, f"'{account_code}' is not a valid Expense account")
        fuel_type = (body.get("fuel_type") or "").strip().lower()
        doc = {"tenant_id": tid, "expense_name": name, "account_code": account_code,
               "fuel_type": fuel_type, "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        if body.get("id"):
            await db.epbcs_transport_expenses.update_one({"id": body["id"], "tenant_id": tid}, {"$set": doc})
            doc["id"] = body["id"]
        else:
            if await db.epbcs_transport_expenses.find_one({"tenant_id": tid, "expense_name": name}):
                raise HTTPException(400, f"Expense '{name}' already exists")
            doc["id"] = new_id()
            await db.epbcs_transport_expenses.insert_one(dict(doc))
        return doc

    @api.delete("/epbcs/transport-expenses/{eid}")
    async def delete_transport_expense(eid: str, user: dict = Depends(get_current_user)):
        if await _perm(user, "opex_transport_setup") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        await db.epbcs_transport_expenses.delete_one({"id": eid, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.post("/epbcs/vehicles/list")
    async def list_vehicles_setup(user: dict = Depends(get_current_user)):
        perm = await _perm(user, "opex_transport_setup")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        vehicles = await _vehicles(tid)
        fuel_expenses = await db.epbcs_transport_expenses.find(
            {"tenant_id": tid, "fuel_type": {"$nin": ["", None]}}, {"_id": 0}).to_list(50)
        fuel_types = sorted({e["fuel_type"] for e in fuel_expenses})
        return {"vehicles": vehicles, "fuel_types": fuel_types, "perm": perm}

    @api.post("/epbcs/vehicles")
    async def upsert_vehicle(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "opex_transport_setup") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        name = (body.get("name") or "").strip()
        fuel_type = (body.get("fuel_type") or "").strip().lower()
        if not name:
            raise HTTPException(400, "Name is mandatory")
        if not fuel_type:
            raise HTTPException(400, "Type is mandatory")
        if body.get("id"):
            await db.epbcs_vehicles.update_one(
                {"id": body["id"], "tenant_id": tid},
                {"$set": {"name": name, "fuel_type": fuel_type,
                          "updated_at": _iso_now(), "updated_by": user.get("email", "")}})
            return await db.epbcs_vehicles.find_one({"id": body["id"], "tenant_id": tid}, {"_id": 0})
        existing_codes = {v["code"] for v in await _vehicles(tid)}
        n = 1
        while f"VEH{n:03d}" in existing_codes:
            n += 1
        code = f"VEH{n:03d}"
        doc = {"id": new_id(), "tenant_id": tid, "code": code, "name": name, "fuel_type": fuel_type,
               "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        await db.epbcs_vehicles.insert_one(dict(doc))
        return doc

    @api.delete("/epbcs/vehicles/{vid}")
    async def delete_vehicle(vid: str, user: dict = Depends(get_current_user)):
        if await _perm(user, "opex_transport_setup") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        await db.epbcs_vehicles.delete_one({"id": vid, "tenant_id": _tid(user)})
        return {"ok": True}

    # ---- Material Cost / Fuel Cost / Transportation Fleet grids -----------
    async def _compute_material_grid(tid: str, pov: dict) -> dict:
        cyc = await _cycle(tid)
        entity = pov.get("entity", "")
        fgs = await _products_by_type(tid, "FG")
        rms = await _products_by_type(tid, "RM")
        rm_acct_codes = {d.get("attrs", {}).get("account_mapping") for d in rms if d.get("attrs", {}).get("account_mapping")}
        acct_by_rm_code = {}
        if rm_acct_codes:
            async for a in db.epbcs_dimensions.find(
                    {"tenant_id": tid, "dim_type": "account", "code": {"$in": list(rm_acct_codes)}}, {"_id": 0}):
                acct_by_rm_code[a["code"]] = a
        bom = await db.epbcs_bom_master.find({"tenant_id": tid, "entity": entity}, {"_id": 0}).to_list(1000)
        codes = [d["code"] for d in fgs + rms]
        pk = _pov_key(pov)
        lines = {}
        async for l in db.epbcs_budget_lines.find({"tenant_id": tid, "form": "opex_material", "pov_key": pk}):
            lines[l["code"]] = l
        actuals = await _actuals_map(tid, entity, codes)
        has_actuals = any(actuals.get(c) for c in codes)

        rows = []
        fg_series = {}
        for d in fgs:
            line = lines.get(d["code"], {})
            series = compute_series(method=line.get("method", "manual"), stored=line.get("values", {}),
                                    actuals=actuals.get(d["code"], {}), months=cyc["months"],
                                    actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                                    **_calc_cfg(line))
            fg_series[d["code"]] = series
            rows.append({"code": d["code"], "name": f"{d['name']} — Production Qty", "row_type": "driver",
                        "unit": d.get("attrs", {}).get("unit", "units"), "derived": False,
                        "method": line.get("method", "manual"), **_row_cfg(line), "values": series})

        for d in rms:
            rm_code = d["code"]
            unit = d.get("attrs", {}).get("unit", "kg")
            bom_rows = [b for b in bom if b["raw_material"] == rm_code]
            qty_series = {m: round(sum(fg_series.get(b["finished_good"], {}).get(m, 0) * b["qty"] for b in bom_rows), 2)
                         for m in cyc["months"]}
            bom_desc = " + ".join(f"{b['finished_good']}×{b['qty']}" for b in bom_rows) or "no BOM"
            rows.append({"code": f"{rm_code}_QTY", "name": f"{d['name']} — Qty Required ({unit})", "row_type": "driver",
                        "unit": unit, "derived": True, "formula": bom_desc, "method": "calculated",
                        "baseline_fc": "prior_month", "increment_fc": 0,
                        "baseline_bud": "prior_month", "increment_bud": 0, "values": qty_series})
            price_line = lines.get(rm_code, {})
            price_series = compute_series(method=price_line.get("method", "manual"), stored=price_line.get("values", {}),
                                          actuals=actuals.get(rm_code, {}), months=cyc["months"],
                                          actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                                          **_calc_cfg(price_line))
            rows.append({"code": rm_code, "name": f"{d['name']} — Price /{unit}", "row_type": "driver",
                        "unit": "amount", "derived": False,
                        "method": price_line.get("method", "manual"), **_row_cfg(price_line), "values": price_series})
            mapped_code = d.get("attrs", {}).get("account_mapping", "")
            acct = acct_by_rm_code.get(mapped_code)
            cost_series = {m: round(qty_series.get(m, 0) * price_series.get(m, 0), 2) for m in cyc["months"]}
            total_name = acct["name"] if acct else (
                f"{d['name']} — Total Cost (account '{mapped_code}' not found — re-map in Product Master)"
                if mapped_code else f"{d['name']} — Total Cost (no account mapped — set it in Product Master)")
            rows.append({"code": acct["code"] if acct else f"{rm_code}_TOTAL", "name": total_name,
                        "row_type": "account", "derived": True, "formula": f"{rm_code}_QTY × {rm_code}",
                        "method": "calculated", "baseline_fc": "prior_month", "increment_fc": 0,
                        "baseline_bud": "prior_month", "increment_bud": 0, "values": cost_series})
        return {"months": cyc["months"], "actuals_through": cyc["actuals_through"], "cy_year": cyc["cy_year"],
               "scenario_by_month": cyc["scenario_by_month"],
               "rows": rows, "has_actuals": has_actuals,
               "baselines_fc": list(FC_BASELINES), "baselines_bud": list(BASELINES)}

    async def _compute_fuel_grid(tid: str, pov: dict) -> dict:
        cyc = await _cycle(tid)
        vehicles = await _vehicles(tid)
        fuel_expenses = await db.epbcs_transport_expenses.find(
            {"tenant_id": tid, "fuel_type": {"$nin": ["", None]}}, {"_id": 0}).to_list(50)
        fuel_defs, seen = [], set()
        for e in fuel_expenses:
            ft = e["fuel_type"]
            if ft in seen:
                continue
            seen.add(ft)
            label = e["expense_name"].replace(" Expense", "").strip() or ft.title()
            fuel_defs.append((ft, f"{ft.upper()}_PRICE", label, e.get("account_code", "")))
        codes = [v["code"] for v in vehicles] + [fd[1] for fd in fuel_defs]
        pk = _pov_key(pov)
        lines = {}
        async for l in db.epbcs_budget_lines.find({"tenant_id": tid, "form": "opex_fuel", "pov_key": pk}):
            lines[l["code"]] = l
        actuals = await _actuals_map(tid, pov.get("entity", ""), codes)
        has_actuals = any(actuals.get(c) for c in codes)

        rows = []
        veh_series = {}
        for v in vehicles:
            line = lines.get(v["code"], {})
            series = compute_series(method=line.get("method", "manual"), stored=line.get("values", {}),
                                    actuals=actuals.get(v["code"], {}), months=cyc["months"],
                                    actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                                    **_calc_cfg(line))
            veh_series[v["code"]] = series
            fuel = v.get("fuel_type", "")
            rows.append({"code": v["code"], "name": f"{v['name']} — Fuel Qty (L, {fuel})", "row_type": "driver",
                        "unit": "liters", "derived": False,
                        "method": line.get("method", "manual"), **_row_cfg(line), "values": series})

        for fuel, price_code, label, account_code in fuel_defs:
            price_line = lines.get(price_code, {})
            price_series = compute_series(method=price_line.get("method", "manual"), stored=price_line.get("values", {}),
                                          actuals=actuals.get(price_code, {}), months=cyc["months"],
                                          actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                                          **_calc_cfg(price_line))
            rows.append({"code": price_code, "name": f"{label} Price /Liter", "row_type": "driver",
                        "unit": "amount", "derived": False,
                        "method": price_line.get("method", "manual"), **_row_cfg(price_line), "values": price_series})
            fuel_vehicles = [v["code"] for v in vehicles if v.get("fuel_type") == fuel]
            total_series = {m: round(sum(veh_series.get(vc, {}).get(m, 0) for vc in fuel_vehicles), 2)
                            for m in cyc["months"]}
            rows.append({"code": f"TOTAL_{fuel.upper()}", "name": f"Total {label} (L)", "row_type": "driver",
                        "unit": "liters", "derived": True, "formula": " + ".join(fuel_vehicles) or "no vehicles",
                        "method": "calculated", "baseline_fc": "prior_month", "increment_fc": 0,
                        "baseline_bud": "prior_month", "increment_bud": 0, "values": total_series})
            acct = await db.epbcs_dimensions.find_one(
                {"tenant_id": tid, "dim_type": "account", "code": account_code}, {"_id": 0}) if account_code else None
            if acct:
                cost_series = {m: round(total_series.get(m, 0) * price_series.get(m, 0), 2) for m in cyc["months"]}
                rows.append({"code": acct["code"], "name": acct["name"], "row_type": "account",
                            "derived": True, "formula": f"{price_code} × TOTAL_{fuel.upper()}", "method": "calculated",
                            "baseline_fc": "prior_month", "increment_fc": 0,
                            "baseline_bud": "prior_month", "increment_bud": 0, "values": cost_series})
        return {"months": cyc["months"], "actuals_through": cyc["actuals_through"], "cy_year": cyc["cy_year"],
               "scenario_by_month": cyc["scenario_by_month"],
               "rows": rows, "has_actuals": has_actuals,
               "baselines_fc": list(FC_BASELINES), "baselines_bud": list(BASELINES)}

    async def _compute_fleet_grid(tid: str, pov: dict) -> dict:
        cyc = await _cycle(tid)
        vehicles = await _vehicles(tid)
        expenses = [e for e in await db.epbcs_transport_expenses.find({"tenant_id": tid}, {"_id": 0}).to_list(50)
                    if not e.get("fuel_type")]
        slug_by_id = {}
        for e in expenses:
            base = re.sub(r"[^A-Z0-9]+", "_", e["expense_name"].upper()).strip("_") or e["id"][:8]
            slug, n = base, 1
            while slug in slug_by_id.values():
                n += 1
                slug = f"{base}_{n}"
            slug_by_id[e["id"]] = slug
        acct_by_expense = {}
        for e in expenses:
            a = await db.epbcs_dimensions.find_one(
                {"tenant_id": tid, "dim_type": "account", "code": e.get("account_code", "")}, {"_id": 0})
            if a:
                acct_by_expense[e["id"]] = a
        codes = [f"{v['code']}_{slug_by_id[e['id']]}" for v in vehicles for e in expenses]
        pk = _pov_key(pov)
        lines = {}
        async for l in db.epbcs_budget_lines.find({"tenant_id": tid, "form": "opex_fleet", "pov_key": pk}):
            lines[l["code"]] = l
        actuals = await _actuals_map(tid, pov.get("entity", ""), codes)
        has_actuals = any(actuals.get(c) for c in codes)

        rows = []
        per_expense_series = {e["id"]: {} for e in expenses}
        for v in vehicles:
            for e in expenses:
                code = f"{v['code']}_{slug_by_id[e['id']]}"
                line = lines.get(code, {})
                series = compute_series(method=line.get("method", "manual"), stored=line.get("values", {}),
                                        actuals=actuals.get(code, {}), months=cyc["months"],
                                        actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                                        **_calc_cfg(line))
                per_expense_series[e["id"]][v["code"]] = series
                rows.append({"code": code, "name": f"{v['name']} — {e['expense_name']}", "row_type": "driver",
                            "unit": "amount", "derived": False,
                            "method": line.get("method", "manual"), **_row_cfg(line), "values": series})

        for e in expenses:
            acct = acct_by_expense.get(e["id"])
            if acct:
                total_series = {m: round(sum(s.get(m, 0) for s in per_expense_series[e["id"]].values()), 2)
                               for m in cyc["months"]}
                rows.append({"code": acct["code"], "name": acct["name"], "row_type": "account",
                            "derived": True, "formula": f"Σ vehicles' {e['expense_name']}", "method": "calculated",
                            "baseline_fc": "prior_month", "increment_fc": 0,
                            "baseline_bud": "prior_month", "increment_bud": 0, "values": total_series})
        return {"months": cyc["months"], "actuals_through": cyc["actuals_through"], "cy_year": cyc["cy_year"],
               "scenario_by_month": cyc["scenario_by_month"],
               "rows": rows, "has_actuals": has_actuals,
               "baselines_fc": list(FC_BASELINES), "baselines_bud": list(BASELINES)}

    CUSTOM_GRID_FORMS = ("revenue_product", "opex_material", "opex_fuel", "opex_fleet")

    @api.post("/epbcs/budget-grid")
    async def budget_grid(body: dict = Body(...), user: dict = Depends(get_current_user)):
        form = body.get("form", "")
        custom_fns = {"revenue_product": _compute_product_grid, "opex_material": _compute_material_grid,
                     "opex_fuel": _compute_fuel_grid, "opex_fleet": _compute_fleet_grid}
        if form in custom_fns:
            perm = await _perm(user, form)
            if perm == "none":
                raise HTTPException(403, "No access to this form")
            grid = await custom_fns[form](_tid(user), body.get("pov") or {})
            grid["perm"] = perm
            return grid
        if form not in GRID_FORMS:
            raise HTTPException(400, f"form must be one of {list(GRID_FORMS)}")
        perm = await _perm(user, form)
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        grid = await _compute_grid(_tid(user), form, body.get("pov") or {})
        grid["perm"] = perm
        return grid

    async def _compute_product_grid(tid: str, pov: dict) -> dict:
        cyc = await _cycle(tid)
        products = await _products_by_type(tid, "FG")
        acct_codes = {p.get("attrs", {}).get("account_mapping") for p in products if p.get("attrs", {}).get("account_mapping")}
        accounts_by_code = {}
        if acct_codes:
            async for a in db.epbcs_dimensions.find(
                    {"tenant_id": tid, "dim_type": "account", "code": {"$in": list(acct_codes)}}, {"_id": 0}):
                accounts_by_code[a["code"]] = a
        pk = _pov_key(pov)
        lines = {}
        async for l in db.epbcs_budget_lines.find({"tenant_id": tid, "form": "revenue_product", "pov_key": pk}):
            lines[l["code"]] = l
        codes = []
        for p in products:
            codes += [f"{p['code']}_QTY", f"{p['code']}_PRICE"]
        actuals = await _actuals_map(tid, pov.get("entity", ""), codes)
        rows = []
        rev_by_account = {}
        for p in products:
            qty_code, price_code = f"{p['code']}_QTY", f"{p['code']}_PRICE"
            qty_line, price_line = lines.get(qty_code, {}), lines.get(price_code, {})
            qty_series = compute_series(
                method=qty_line.get("method", "manual"), stored=qty_line.get("values", {}),
                actuals=actuals.get(qty_code, {}), months=cyc["months"],
                actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"], **_calc_cfg(qty_line))
            price_series = compute_series(
                method=price_line.get("method", "manual"), stored=price_line.get("values", {}),
                actuals=actuals.get(price_code, {}), months=cyc["months"],
                actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"], **_calc_cfg(price_line))
            rev_series = {m: round(qty_series.get(m, 0) * price_series.get(m, 0), 2) for m in cyc["months"]}
            acct = accounts_by_code.get(p.get("attrs", {}).get("account_mapping", ""))
            rev_code = acct["code"] if acct else f"{p['code']}_REV"
            rev_name = acct["name"] if acct else f"{p['name']} — Revenue (Qty × Price)"
            rows.append({"code": qty_code, "name": f"{p['name']} — Quantity", "row_type": "driver",
                        "unit": "qty", "derived": False, "method": qty_line.get("method", "manual"),
                        **_row_cfg(qty_line), "values": qty_series})
            rows.append({"code": price_code, "name": f"{p['name']} — Unit Price", "row_type": "driver",
                        "unit": "amount", "derived": False, "method": price_line.get("method", "manual"),
                        **_row_cfg(price_line), "values": price_series})
            entry = rev_by_account.setdefault(
                rev_code, {"name": rev_name, "formulas": [], "series": {m: 0 for m in cyc["months"]}})
            entry["formulas"].append(f"{qty_code} * {price_code}")
            for m in cyc["months"]:
                entry["series"][m] = round(entry["series"][m] + rev_series.get(m, 0), 2)
        for rev_code, entry in rev_by_account.items():
            rows.append({"code": rev_code, "name": entry["name"], "row_type": "account",
                        "derived": True, "formula": " + ".join(entry["formulas"]), "method": "calculated",
                        "baseline_fc": "prior_month", "increment_fc": 0,
                        "baseline_bud": "prior_month", "increment_bud": 0, "values": entry["series"]})
        has_actuals = any(actuals.get(c) for c in codes)
        return {"months": cyc["months"], "actuals_through": cyc["actuals_through"], "cy_year": cyc["cy_year"],
               "scenario_by_month": cyc["scenario_by_month"],
               "rows": rows, "has_actuals": has_actuals,
               "baselines_fc": list(FC_BASELINES), "baselines_bud": list(BASELINES)}

    async def _compute_grid(tid: str, form: str, pov: dict) -> dict:
        cyc = await _cycle(tid)
        acct_types, methods = GRID_FORMS[form]
        is_driver_form = form.endswith("_driver")

        dims = await db.epbcs_dimensions.find({"tenant_id": tid, "dim_type": {"$in": ["account", "driver"]}}, {"_id": 0}).to_list(5000)
        accounts = [d for d in dims if d["dim_type"] == "account"
                    and d.get("attrs", {}).get("account_type") in acct_types
                    and (methods is None or (d.get("attrs", {}).get("budget_method") or "") in methods)]
        drivers = [d for d in dims if d["dim_type"] == "driver"] if is_driver_form else []

        codes = [d["code"] for d in drivers + accounts]
        pk = _pov_key(pov)
        lines = {}
        async for l in db.epbcs_budget_lines.find({"tenant_id": tid, "form": form, "pov_key": pk}):
            lines[l["code"]] = l
        actuals = await _actuals_map(tid, pov.get("entity", ""), codes)
        has_actuals = any(actuals.get(c) for c in codes)

        rows = []
        driver_series = {}
        for d in drivers:
            line = lines.get(d["code"], {})
            series = compute_series(
                method=line.get("method", "manual"), stored=line.get("values", {}),
                actuals=actuals.get(d["code"], {}), months=cyc["months"],
                actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                **_calc_cfg(line))
            driver_series[d["code"]] = series
            rows.append({"code": d["code"], "name": d["name"], "row_type": "driver",
                         "unit": d.get("attrs", {}).get("unit", ""), "derived": False,
                         "method": line.get("method", "manual"),
                         **_row_cfg(line), "values": series})
        for a in accounts:
            formula = a.get("attrs", {}).get("driver_formula", "") if is_driver_form else ""
            line = lines.get(a["code"], {})
            if formula:
                series = {}
                acct_actuals = actuals.get(a["code"], {})
                for m in cyc["months"]:
                    if m <= cyc["actuals_through"]:
                        series[m] = round(float(acct_actuals.get(m, 0) or 0), 2)
                    else:
                        series[m] = eval_formula(formula, {c: s.get(m, 0) for c, s in driver_series.items()}) or 0
            else:
                series = compute_series(
                    method=line.get("method", "manual"), stored=line.get("values", {}),
                    actuals=actuals.get(a["code"], {}), months=cyc["months"],
                    actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                    **_calc_cfg(line))
            rows.append({"code": a["code"], "name": a["name"], "row_type": "account",
                         "derived": bool(formula), "formula": formula,
                         "method": "calculated" if formula else line.get("method", "manual"),
                         **_row_cfg(line), "values": series})
        return {"months": cyc["months"], "actuals_through": cyc["actuals_through"],
                "cy_year": cyc["cy_year"], "scenario_by_month": cyc["scenario_by_month"], "rows": rows,
                "has_actuals": has_actuals,
                "baselines_fc": list(FC_BASELINES), "baselines_bud": list(BASELINES)}

    @api.post("/epbcs/budget-line")
    async def save_budget_line(body: dict = Body(...), user: dict = Depends(get_current_user)):
        form = body.get("form", "")
        if form not in CUSTOM_GRID_FORMS and form not in GRID_FORMS:
            raise HTTPException(400, "invalid form")
        if await _perm(user, form) not in ("input", "full"):
            raise HTTPException(403, "Input permission required for this form")
        baseline_fc = body.get("baseline_fc", "prior_month")
        baseline_bud = body.get("baseline_bud", body.get("baseline", "prior_month"))
        if baseline_fc not in FC_BASELINES:
            raise HTTPException(400, f"Forecasting baseline must be one of {FC_BASELINES}")
        if baseline_bud not in BASELINES:
            raise HTTPException(400, f"Budgeting baseline must be one of {BASELINES}")
        tid = _tid(user)
        pov = body.get("pov") or {}
        section = ("revenue" if form.startswith("revenue")
                   else "opex" if form.startswith("opex") else "financials")
        await _assert_unlocked(tid, section, pov, user)
        pk = _pov_key(pov)
        code = body.get("code", "")
        if not code:
            raise HTTPException(400, "code required")
        if form == "revenue_product" and not (code.endswith("_QTY") or code.endswith("_PRICE")):
            raise HTTPException(400, "This row is calculated (Qty × Price) and cannot be edited directly")
        if form.endswith("_driver"):
            acct = await db.epbcs_dimensions.find_one({"tenant_id": tid, "dim_type": "account", "code": code})
            if acct and acct.get("attrs", {}).get("driver_formula"):
                raise HTTPException(
                    400, "This row is calculated from its Driver Formula and cannot be edited directly")
        if form in ("opex_material", "opex_fuel", "opex_fleet"):
            if code.endswith("_QTY") or code.startswith("TOTAL_"):
                raise HTTPException(400, "This row is calculated and cannot be edited directly")
            acct = await db.epbcs_dimensions.find_one({"tenant_id": tid, "dim_type": "account", "code": code})
            if acct and acct.get("attrs", {}).get("budget_method") in ("material", "fuel", "fleet"):
                raise HTTPException(400, "This row is calculated and cannot be edited directly")
            if form == "opex_material":
                valid_codes = {d["code"] for d in await _products_by_type(tid, "FG")} | \
                              {d["code"] for d in await _products_by_type(tid, "RM")}
            elif form == "opex_fuel":
                fuel_types = {e["fuel_type"] for e in await db.epbcs_transport_expenses.find(
                    {"tenant_id": tid, "fuel_type": {"$nin": ["", None]}}, {"_id": 0}).to_list(50)}
                valid_codes = {v["code"] for v in await _vehicles(tid)} | \
                              {f"{ft.upper()}_PRICE" for ft in fuel_types}
            else:
                expenses = await db.epbcs_transport_expenses.find(
                    {"tenant_id": tid, "fuel_type": {"$in": ["", None]}}, {"_id": 0}).to_list(50)
                slug_by_id, seen_slugs = {}, set()
                for e in expenses:
                    base = re.sub(r"[^A-Z0-9]+", "_", e["expense_name"].upper()).strip("_") or e["id"][:8]
                    slug, n = base, 1
                    while slug in seen_slugs:
                        n += 1
                        slug = f"{base}_{n}"
                    seen_slugs.add(slug)
                    slug_by_id[e["id"]] = slug
                valid_codes = {f"{v['code']}_{slug}" for v in await _vehicles(tid) for slug in slug_by_id.values()}
            if code not in valid_codes:
                raise HTTPException(400, f"Unknown row code '{code}' for {form}")
        update = {
            "tenant_id": tid, "form": form, "pov_key": pk, "pov": pov,
            "code": code, "row_type": body.get("row_type", "account"),
            "method": body.get("method", "manual"),
            "baseline_fc": baseline_fc, "baseline_bud": baseline_bud,
            "increment_fc": float(body.get("increment_fc", body.get("increment_pct", 0)) or 0),
            "increment_bud": float(body.get("increment_bud", body.get("increment_pct", 0)) or 0),
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        # Manual inputs are only persisted when method is manual so switching
        # to calculated never overwrites the user's typed values.
        if update["method"] != "calculated":
            values = {}
            for m, v in (body.get("values") or {}).items():
                try:
                    fv = float(v or 0)
                except (TypeError, ValueError):
                    raise HTTPException(400, f"Value for {m} is not a valid number")
                if fv < 0:
                    raise HTTPException(400, f"Value for {m} must be a positive number")
                values[m] = fv
            update["values"] = values
        await db.epbcs_budget_lines.update_one(
            {"tenant_id": tid, "form": form, "pov_key": pk, "code": code},
            {"$set": update, "$setOnInsert": {"id": new_id()}}, upsert=True)
        return {"ok": True}

    # ===== Hospitality Revenue + Expense Budgeting (Form I: CY Forecast, Form II: Budget Year) ====
    HOSP_FORMS = ("revenue_hosp_form1", "revenue_hosp_form2", "opex_hosp_form1", "opex_hosp_form2")
    HOSP_POV_KEYS = ("entity", "line_of_business", "department", "version")

    def _hosp_pk(pov: dict) -> str:
        return "|".join((pov.get(k) or "") for k in HOSP_POV_KEYS)

    async def _hosp_years(tid: str) -> dict:
        cyc = await _cycle(tid)
        cy = cyc["cy_year"]
        return {"py": cy - 1, "cy": cy, "by": cy + 1, "actuals_through": cyc["actuals_through"]}

    async def _compute_hosp_grid(tid: str, form: str, pov: dict) -> dict:
        yrs = await _hosp_years(tid)
        py_months = month_range(f"{yrs['py']}-01", f"{yrs['py']}-12")
        cy_months = month_range(f"{yrs['cy']}-01", f"{yrs['cy']}-12")
        by_months = month_range(f"{yrs['by']}-01", f"{yrs['by']}-12")
        all_months = py_months + cy_months + by_months
        pk = _hosp_pk(pov)
        stored = {}
        async for l in db.epbcs_hospitality_lines.find({"tenant_id": tid, "pov_key": pk}):
            stored.setdefault(l["code"], {})[l["month"]] = l["value"]
        values = compute_hospitality(stored=stored, months=all_months,
                                     py_year=yrs["py"], cy_year=yrs["cy"], by_year=yrs["by"],
                                     actuals_through=yrs["actuals_through"])
        display_months = cy_months if form in ("revenue_hosp_form1", "opex_hosp_form1") else by_months
        scenario_by_month = ({m: ("Actual" if m <= yrs["actuals_through"] else "Forecast") for m in display_months}
                             if form in ("revenue_hosp_form1", "opex_hosp_form1")
                             else {m: "Budget" for m in display_months})
        domain = "expense" if form.startswith("opex_hosp") else "revenue"
        groups = []
        for g_key, g_label in HOSP_GROUP_LABELS.items():
            if form == "opex_hosp_form2" and g_key == "exp_occ":
                continue
            rows = []
            for r in HOSP_ROW_DEFS:
                if r["group"] != g_key or r.get("domain", "revenue") != domain:
                    continue
                manual_months = [m for m in display_months if is_hosp_manual(r, m, yrs)]
                rows.append({"code": r["code"], "label": r["label"], "unit": r.get("unit", ""),
                            "kind": r["kind"], "manual_months": manual_months,
                            "values": {m: values[r["code"]].get(m, 0) for m in display_months}})
            if rows:
                groups.append({"key": g_key, "label": g_label, "rows": rows})
        return {"months": display_months, "scenario_by_month": scenario_by_month, "actuals_through": yrs["actuals_through"],
               "py_year": yrs["py"], "cy_year": yrs["cy"], "by_year": yrs["by"], "groups": groups}

    @api.post("/epbcs/hospitality/grid")
    async def hospitality_grid(body: dict = Body(...), user: dict = Depends(get_current_user)):
        form = body.get("form", "revenue_hosp_form1")
        if form not in HOSP_FORMS:
            raise HTTPException(400, f"form must be one of {HOSP_FORMS}")
        perm = await _perm(user, form)
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        grid = await _compute_hosp_grid(_tid(user), form, body.get("pov") or {})
        grid["perm"] = perm
        return grid

    @api.post("/epbcs/hospitality/line")
    async def save_hospitality_line(body: dict = Body(...), user: dict = Depends(get_current_user)):
        form = body.get("form", "revenue_hosp_form1")
        if form not in HOSP_FORMS:
            raise HTTPException(400, f"form must be one of {HOSP_FORMS}")
        if await _perm(user, form) not in ("input", "full"):
            raise HTTPException(403, "Input permission required for this form")
        tid = _tid(user)
        pov = body.get("pov") or {}
        await _assert_unlocked(tid, "opex" if form.startswith("opex") else "revenue", pov, user)
        code, month = body.get("code", ""), body.get("month", "")
        row = next((r for r in HOSP_ROW_DEFS if r["code"] == code), None)
        if not row or row["kind"] == "derived":
            raise HTTPException(400, "Invalid or non-editable row code")
        yrs = await _hosp_years(tid)
        if not is_hosp_manual(row, month, yrs):
            raise HTTPException(400, f"{month} is auto-calculated for this row and cannot be edited")
        try:
            value = float(body.get("value", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Value must be a number")
        if value < 0:
            raise HTTPException(400, "Value must be a positive number")
        pk = _hosp_pk(pov)
        await db.epbcs_hospitality_lines.update_one(
            {"tenant_id": tid, "pov_key": pk, "code": code, "month": month},
            {"$set": {"tenant_id": tid, "pov_key": pk, "pov": pov, "code": code, "month": month,
                      "value": value, "updated_at": _iso_now(), "updated_by": user.get("email", "")},
             "$setOnInsert": {"id": new_id()}}, upsert=True)
        return {"ok": True}

    @api.post("/epbcs/hospitality/seed-demo")
    async def seed_hospitality_demo(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        tid = _tid(user)
        pov = body.get("pov") or {}
        yrs = await _hosp_years(tid)
        pk = _hosp_pk(pov)
        rows = demo_seed_hospitality(yrs)
        for code, month, value in rows:
            await db.epbcs_hospitality_lines.update_one(
                {"tenant_id": tid, "pov_key": pk, "code": code, "month": month},
                {"$set": {"tenant_id": tid, "pov_key": pk, "pov": pov, "code": code, "month": month,
                          "value": value, "updated_at": _iso_now(), "updated_by": user.get("email", "")},
                 "$setOnInsert": {"id": new_id()}}, upsert=True)
        return {"ok": True, "seeded": len(rows)}


    # ---- Excel import (Phase E) ---------------------------------------------
    from epbcs_upload import (build_masters_template, build_budget_template,
                              build_masters_export, parse_masters, parse_budget,
                              build_capex_wbs_template, parse_capex_wbs)
    from fastapi import Form as _Form
    from fastapi.responses import StreamingResponse as _Stream

    def _wb_response(wb, fname):
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return _Stream(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       headers={"Content-Disposition": f'attachment; filename="{fname}"'})

    @api.get("/epbcs/upload/template")
    async def upload_template(kind: str = "masters", form: str = "",
                              entity: str = "", division: str = "", line_of_business: str = "",
                              department: str = "", currency: str = "", version: str = "",
                              user: dict = Depends(get_current_user)):
        if kind == "masters":
            return _wb_response(build_masters_template(), "vaku_masters_template.xlsx")
        if kind == "capex_wbs":
            tid = _tid(user)
            cyc = await _cycle(tid)
            return _wb_response(build_capex_wbs_template(cyc["budget_months"]), "vaku_capex_wbs_template.xlsx")
        tid = _tid(user)
        cyc = await _cycle(tid)
        plannable = [m for m in cyc["months"] if m > cyc["actuals_through"]]
        prefill = None
        fname = "vaku_budget_template.xlsx"
        if form in GRID_FORMS:
            acct_types, methods = GRID_FORMS[form]
            pov = {"entity": entity, "division": division, "line_of_business": line_of_business,
                   "department": department, "currency": currency, "version": version}
            accounts = await db.epbcs_dimensions.find(
                {"tenant_id": tid, "dim_type": "account"}, {"_id": 0}).to_list(5000)
            prefill = [{"form": form, "account": a["code"], **pov} for a in accounts
                       if a.get("attrs", {}).get("account_type") in acct_types
                       and (methods is None or (a.get("attrs", {}).get("budget_method") or "") in methods)]
            fname = f"vaku_{form}_template.xlsx"
        return _wb_response(build_budget_template(plannable, sorted(GRID_FORMS), prefill), fname)

    @api.get("/epbcs/upload/export-masters")
    async def export_masters(user: dict = Depends(get_current_user)):
        tid = _tid(user)
        dims = await db.epbcs_dimensions.find({"tenant_id": tid}, {"_id": 0}).to_list(10000)
        order = {"currency": 0, "division": 1, "entity": 2, "line_of_business": 3, "department": 4}
        dims.sort(key=lambda d: (order.get(d.get("dim_type"), 9), d.get("dim_type", ""), d.get("code", "")))
        return _wb_response(build_masters_export(dims), "vaku_masters_export.xlsx")

    @api.post("/epbcs/upload/masters")
    async def upload_masters(file: UploadFile = File(...), mode: str = _Form("create"),
                             user: dict = Depends(get_current_user)):
        await _require_admin(user)
        tid = _tid(user)
        try:
            rows = parse_masters(await file.read())
        except Exception:
            raise HTTPException(400, "Could not read the file — upload the .xlsx template")
        if not rows:
            raise HTTPException(400, "No data rows found in the file")
        created, updated, errors, seen = 0, 0, [], set()
        for r in rows:
            key = (r["dim_type"], r["code"])
            if r["code"] and key in seen:
                errors.append({"row": r["row"], "error": f"Duplicate code '{r['code']}' within the file"})
                continue
            seen.add(key)
            body = {"dim_type": r["dim_type"], "code": r["code"], "name": r["name"],
                    "parent_code": r["parent_code"], "attrs": r["attrs"]}
            existing = None
            if mode == "upsert" and r["code"]:
                existing = await db.epbcs_dimensions.find_one(
                    {"tenant_id": tid, "dim_type": r["dim_type"], "code": r["code"]}, {"id": 1})
                if existing:
                    body["id"] = existing["id"]
            try:
                await upsert_dimension(body=body, user=user)
                if existing:
                    updated += 1
                else:
                    created += 1
            except HTTPException as e:
                errors.append({"row": r["row"], "error": str(e.detail)})
        return {"created": created, "updated": updated, "failed": len(errors), "errors": errors[:100]}

    @api.post("/epbcs/upload/budget")
    async def upload_budget(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        try:
            rows, _ = parse_budget(await file.read())
        except Exception:
            raise HTTPException(400, "Could not read the file — upload the .xlsx template")
        if not rows:
            raise HTTPException(400, "No data rows found in the file")
        cyc = await _cycle(tid)
        plannable = {m for m in cyc["months"] if m > cyc["actuals_through"]}
        dim_codes = {}
        for dt in ("entity", "division", "line_of_business", "department", "currency", "version", "account"):
            dim_codes[dt] = {d["code"] async for d in db.epbcs_dimensions.find(
                {"tenant_id": tid, "dim_type": dt}, {"code": 1})}
        saved, errors = 0, []
        for r in rows:
            err = None
            if r["form"] not in GRID_FORMS:
                err = f"Unknown form '{r['form']}' — see the Valid Forms sheet"
            elif r["code"] not in dim_codes["account"]:
                err = f"Unknown account '{r['code']}'"
            else:
                for k in ("entity", "division", "line_of_business", "department", "currency", "version"):
                    if r["pov"][k] not in dim_codes[k]:
                        err = f"Unknown {k.replace('_', ' ')} '{r['pov'][k]}'"
                        break
            if not err:
                bad_months = [m for m in r["values"] if m not in plannable]
                if bad_months:
                    err = f"Months {', '.join(bad_months)} are not open for input (actuals or outside cycle)"
            values = {}
            if not err:
                for m, v in r["values"].items():
                    try:
                        fv = float(v)
                    except (TypeError, ValueError):
                        err = f"Value '{v}' in {m} is not a number"
                        break
                    if fv < 0:
                        err = f"Value in {m} must be a positive number"
                        break
                    values[m] = fv
            if err:
                errors.append({"row": r["row"], "error": err})
                continue
            try:
                existing = await db.epbcs_budget_lines.find_one(
                    {"tenant_id": tid, "form": r["form"], "pov_key": _pov_key(r["pov"]),
                     "code": r["code"]}) or {}
                merged = {**(existing.get("values") or {}), **values}
                await save_budget_line(body={"form": r["form"], "pov": r["pov"], "code": r["code"],
                                             "method": existing.get("method", "manual"),
                                             "values": merged}, user=user)
                saved += 1
            except HTTPException as e:
                errors.append({"row": r["row"], "error": str(e.detail)})
        return {"saved": saved, "failed": len(errors), "errors": errors[:100]}

    @api.post("/epbcs/upload/capex-wbs")
    async def upload_capex_wbs(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_wbs") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        try:
            rows = parse_capex_wbs(await file.read())
        except Exception:
            raise HTTPException(400, "Could not read the file — upload the .xlsx template")
        if not rows:
            raise HTTPException(400, "No data rows found in the file")
        dim_codes = {}
        for dt in ("entity", "line_of_business", "department", "version", "division"):
            dim_codes[dt] = {d["code"] async for d in db.epbcs_dimensions.find(
                {"tenant_id": tid, "dim_type": dt}, {"code": 1})}
        projects_created, tasks_created, errors, proj_cache, fresh_projects = 0, 0, [], {}, set()
        for r in rows:
            err = None
            for k in ("entity", "line_of_business", "department", "version"):
                if r["pov"][k] not in dim_codes[k]:
                    err = f"Unknown {k} '{r['pov'][k]}'"
                    break
            if not err and r["division"] not in dim_codes["division"]:
                err = f"Unknown division '{r['division']}'"
            if not err and not r["project_name"] and not r["project_code"]:
                err = "Project Name or Project Code is required"
            if err:
                errors.append({"row": r["row"], "error": err})
                continue
            pov = r["pov"]
            pk = _capex_pk(pov)
            cache_key = (pk, r["project_code"] or r["project_name"])
            try:
                if cache_key in proj_cache:
                    pid = proj_cache[cache_key]
                elif r["project_code"]:
                    existing_proj = await db.epbcs_projects.find_one(
                        {"tenant_id": tid, "pov_key": pk, "project_code": r["project_code"]})
                    if not existing_proj:
                        errors.append({"row": r["row"], "error": f"Project code '{r['project_code']}' not found"})
                        continue
                    pid = existing_proj["id"]
                    proj_cache[cache_key] = pid
                else:
                    dup = await db.epbcs_projects.find_one(
                        {"tenant_id": tid, "pov_key": pk, "project_name": r["project_name"],
                         "division": r["division"]})
                    if dup:
                        pid = dup["id"]
                    else:
                        proj = await upsert_project(body={"pov": pov, "project_name": r["project_name"],
                                                           "division": r["division"]}, user=user)
                        pid = proj["id"]
                        fresh_projects.add(pid)
                        projects_created += 1
                    proj_cache[cache_key] = pid
                task_body = {"task_name": r["task_name"], "description": r["description"],
                             "supplier": r["supplier"], "start_date": r["start_date"], "end_date": r["end_date"],
                             "asset_category": r["asset_category"], "currency": r["currency"],
                             "spread_method": r["spread_method"], "total_budget": r["total_budget"],
                             "allocations": r["allocations"]}
                await upsert_task(pid=pid, body=task_body, user=user)
                tasks_created += 1
                fresh_projects.discard(pid)
            except HTTPException as e:
                errors.append({"row": r["row"], "error": str(e.detail)})
        for pid in fresh_projects:
            await db.epbcs_projects.delete_one({"id": pid, "tenant_id": tid})
            projects_created -= 1
        return {"created": tasks_created, "projects_created": projects_created,
                "failed": len(errors), "errors": errors[:100]}

    def _forecast_period_label(cyc: dict) -> str:
        fc = [m for m in cyc["months"] if cyc["scenario_by_month"].get(m) == "Forecast"]
        if not fc:
            return ""
        return f"{fmtMonthLabel(fc[0])} to {fmtMonthLabel(fc[-1])}"

    _MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    def fmtMonthLabel(m: str) -> str:
        y, mo = m.split("-")
        return f"{_MONTH_ABBR[int(mo) - 1]}-{y[2:]}"

    # ---- Contracts ---------------------------------------------------------
    @api.post("/epbcs/contracts/list")
    async def list_contracts(body: dict = Body(...), user: dict = Depends(get_current_user)):
        form = body.get("form", "")
        if form not in CONTRACT_FORMS:
            raise HTTPException(400, f"form must be one of {list(CONTRACT_FORMS)}")
        perm = await _perm(user, form)
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        pk = _pov_key(body.get("pov") or {})
        contracts = await db.epbcs_contracts.find(
            {"tenant_id": tid, "form": form, "pov_key": pk}, {"_id": 0}).to_list(1000)
        return {"months": cyc["budget_months"], "contracts": contracts, "perm": perm,
                "forecast_period": _forecast_period_label(cyc)}

    @api.post("/epbcs/contracts")
    async def upsert_contract(body: dict = Body(...), user: dict = Depends(get_current_user)):
        form = body.get("form", "")
        if form not in CONTRACT_FORMS:
            raise HTTPException(400, "invalid form")
        if await _perm(user, form) not in ("input", "full"):
            raise HTTPException(403, "Input permission required for this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        window = cyc["budget_months"]
        pov = body.get("pov") or {}
        await _assert_unlocked(tid, "revenue" if form.startswith("revenue") else "opex", pov, user)
        for k, lbl in (("division", "Division"), ("contract_number", "Contract Number"),
                       ("start_date", "Contract Start Date"), ("end_date", "End Date"),
                       ("currency", "Currency")):
            if not str(body.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        s7, e7 = body["start_date"][:7], body["end_date"][:7]
        if e7 < s7:
            raise HTTPException(400, "End Date must be on or after the Contract Start Date")
        method = body.get("method", "manual")
        if method not in ("manual", "calculated"):
            raise HTTPException(400, "Method must be Manual Input or Calculated")
        baseline, increment_pct = "", 0.0
        if method == "manual":
            if not str(body.get("spread_method") or "").strip():
                raise HTTPException(400, "Spread Method is mandatory")
            try:
                value = float(body.get("contract_value", 0) or 0)
            except (TypeError, ValueError):
                raise HTTPException(400, "Contract Value is not a valid number")
            if value <= 0:
                raise HTTPException(400, "Contract Value must be a positive number")
            spread = body.get("spread_method", "even")
            if spread == "even":
                alloc = even_spread(value, body.get("start_date", ""), body.get("end_date", ""), window)
            else:
                alloc = {}
                for m, v in (body.get("allocations") or {}).items():
                    if m not in window:
                        continue
                    try:
                        fv = float(v or 0)
                    except (TypeError, ValueError):
                        raise HTTPException(400, f"Value for {m} is not a valid number")
                    if fv < 0:
                        raise HTTPException(400, f"Value for {m} must be a positive number")
                    if fv and not (s7 <= m <= e7):
                        raise HTTPException(
                            400, f"{m} is outside the contract period ({s7} to {e7}) — "
                                 "data entry is only allowed between the Start and End Date")
                    if s7 <= m <= e7:
                        alloc[m] = fv
                total = round(sum(alloc.values()), 2)
                if abs(total - value) > 0.01:
                    raise HTTPException(
                        400, f"Monthly values total {total:,.2f} but the Total Contract Value is "
                             f"{value:,.2f} — the aggregate across the contract period must equal "
                             "the contract value")
        else:
            spread = "calculated"
            baseline = body.get("baseline", "prior_month")
            if baseline not in BASELINES:
                raise HTTPException(400, f"Baseline Value must be one of {BASELINES}")
            try:
                increment_pct = float(body.get("increment_pct", 0) or 0)
            except (TypeError, ValueError):
                raise HTTPException(400, "Increment % must be a valid number")
            account = pov.get("account", "")
            actuals = await _actuals_map(tid, pov.get("entity", ""), [account])
            series = compute_series(method="calculated", stored={}, actuals=actuals.get(account, {}),
                                    months=cyc["months"], actuals_through=cyc["actuals_through"],
                                    cy_year=cyc["cy_year"], baseline_fc=baseline, inc_fc=increment_pct,
                                    baseline_bud=baseline, inc_bud=increment_pct)
            alloc = {m: v for m, v in series.items() if m in window and s7 <= m <= e7}
            value = round(sum(alloc.values()), 2)
        doc = {
            "id":            body.get("id") or new_id(),
            "tenant_id":     tid, "form": form, "pov_key": _pov_key(pov), "pov": pov,
            "division":      body.get("division", ""),
            "contract_number": body.get("contract_number", ""),
            "description":   body.get("description", ""),
            "supplier":      body.get("supplier", ""),
            "start_date":    body.get("start_date", ""),
            "end_date":      body.get("end_date", ""),
            "currency":      body.get("currency", ""),
            "contract_value": value,
            "method":        method, "spread_method": spread,
            "baseline":      baseline, "increment_pct": increment_pct,
            "allocations":   alloc,
            "updated_at":    _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.epbcs_contracts.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epbcs/contracts/{cid}")
    async def delete_contract(cid: str, user: dict = Depends(get_current_user)):
        contract = await db.epbcs_contracts.find_one({"id": cid, "tenant_id": _tid(user)})
        if contract and await _perm(user, contract["form"]) not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        await db.epbcs_contracts.delete_one({"id": cid, "tenant_id": _tid(user)})
        return {"ok": True}

    # ---- Demo actuals ------------------------------------------------------
    @api.post("/epbcs/actuals/seed-demo")
    async def seed_demo_actuals(user: dict = Depends(get_current_user)):
        await _require_admin(user)
        tid = _tid(user)
        cyc = await _cycle(tid)
        actual_months = [m for m in cyc["months"] if m <= cyc["actuals_through"]]
        dims = await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": {"$in": ["account", "driver", "entity"]}}).to_list(5000)
        entities = [d["code"] for d in dims if d["dim_type"] == "entity"] or ["E100"]
        count = 0
        for d in dims:
            if d["dim_type"] == "entity":
                continue
            if d["dim_type"] == "driver":
                kind = "driver_amount" if d.get("attrs", {}).get("unit") == "amount" else "driver_count"
            else:
                kind = "revenue" if d.get("attrs", {}).get("account_type") == "Revenue" else "expense"
            for ent in entities:
                for m in actual_months:
                    await db.epbcs_actuals.update_one(
                        {"tenant_id": tid, "entity": ent, "code": d["code"], "month": m},
                        {"$set": {"tenant_id": tid, "entity": ent, "code": d["code"],
                                  "month": m, "value": demo_actual(ent, d["code"], m, kind),
                                  "source": "demo"}},
                        upsert=True)
                    count += 1
        return {"ok": True, "seeded": count}

    # ===== Phase 3: CapEx & Depreciation ====================================
    CAPEX_POV = ("entity", "line_of_business", "department", "version")

    def _capex_pk(pov: dict) -> str:
        return "|".join((pov.get(k) or "") for k in CAPEX_POV)

    async def _combo_check(tid: str, division: str, asset_category: str) -> None:
        if not asset_category:
            raise HTTPException(400, "Asset Category is required")
        combos = await db.epbcs_valid_combos.find(
            {"tenant_id": tid, "division": division}).to_list(500)
        if not combos:
            raise HTTPException(
                400, f"No asset categories are assigned to division {division} — "
                     "configure Valid Combinations before creating tasks or asset purchases.")
        if not any(c["asset_category"] == asset_category for c in combos):
            raise HTTPException(
                400, f"Asset category {asset_category} is not a valid combination for division {division}")

    async def _asset_cats(tid: str) -> dict:
        cats = await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "asset_category"}).to_list(500)
        return {c["code"]: c for c in cats}

    async def _budget_year_2d(tid: str) -> str:
        cyc = await _cycle(tid)
        return cyc["budget_months"][0][2:4]

    def _project_is_existing(proj: dict, actuals_through: str) -> bool:
        return any(
            (t.get("start_date") or "")[:7] and (t.get("start_date") or "")[:7] <= actuals_through
            for t in proj.get("tasks", []))

    def _asset_is_existing(asset: dict, actuals_through: str) -> bool:
        cs = (asset.get("capitalization_start") or "")[:7]
        return bool(cs) and cs <= actuals_through

    # ---- WBS projects ------------------------------------------------------
    @api.post("/epbcs/projects/list")
    async def list_projects(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "capex_wbs")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        projects = await db.epbcs_projects.find(
            {"tenant_id": tid, "pov_key": _capex_pk(body.get("pov") or {})}, {"_id": 0}).to_list(1000)
        for p in projects:
            p["is_existing"] = _project_is_existing(p, cyc["actuals_through"])
        return {"months": cyc["budget_months"], "scenario_by_month": cyc["scenario_by_month"],
                "projects": projects, "perm": perm}

    @api.post("/epbcs/projects")
    async def upsert_project(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_wbs") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        pov = body.get("pov") or {}
        await _assert_unlocked(tid, "capex", pov, user)
        if body.get("id"):
            existing = await db.epbcs_projects.find_one({"id": body["id"], "tenant_id": tid})
            if not existing:
                raise HTTPException(404, "Project not found")
            cyc = await _cycle(tid)
            if _project_is_existing(existing, cyc["actuals_through"]):
                raise HTTPException(400, "This project has already commenced — its name & code are locked. "
                                          "You can still add, edit or delete its tasks.")
            await db.epbcs_projects.update_one(
                {"id": body["id"], "tenant_id": tid},
                {"$set": {"project_name": body.get("project_name", ""),
                          "description": body.get("description", ""),
                          "updated_at": _iso_now(), "updated_by": user.get("email", "")}})
            return await db.epbcs_projects.find_one({"id": body["id"], "tenant_id": tid}, {"_id": 0})
        div = body.get("division", "")
        if not div or not body.get("project_name"):
            raise HTTPException(400, "project_name and division required")
        if not await db.epbcs_dimensions.find_one({"tenant_id": tid, "dim_type": "division", "code": div}):
            raise HTTPException(400, f"Unknown division '{div}'")
        yy = await _budget_year_2d(tid)
        prefix = f"{div}_FY{yy}_"
        seq = await db.epbcs_projects.count_documents(
            {"tenant_id": tid, "project_code": {"$regex": f"^{prefix}"}}) + 1
        doc = {
            "id": new_id(), "tenant_id": tid, "pov_key": _capex_pk(pov), "pov": pov,
            "project_code": f"{prefix}{seq:03d}", "project_name": body["project_name"],
            "division": div, "description": body.get("description", ""),
            "tasks": [], "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.epbcs_projects.insert_one({**doc})
        return doc

    @api.delete("/epbcs/projects/{pid}")
    async def delete_project(pid: str, user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_wbs") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        existing = await db.epbcs_projects.find_one({"id": pid, "tenant_id": tid})
        if existing:
            cyc = await _cycle(tid)
            if _project_is_existing(existing, cyc["actuals_through"]):
                raise HTTPException(400, "This project has already commenced and cannot be deleted — "
                                          "delete its tasks instead if needed.")
        await db.epbcs_projects.delete_one({"id": pid, "tenant_id": tid})
        return {"ok": True}

    @api.post("/epbcs/projects/bulk-status")
    async def bulk_project_status(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "capex_wbs")
        if perm != "full" and await _get_role(user) != "admin":
            raise HTTPException(403, "Only an EPBCS admin (or full access) can approve / hold projects")
        status = body.get("status", "")
        if status not in ("approved", "on_hold"):
            raise HTTPException(400, "status must be approved or on_hold")
        ids = body.get("project_ids") or []
        if not ids:
            raise HTTPException(400, "project_ids required")
        tid = _tid(user)
        result = await db.epbcs_projects.update_many(
            {"tenant_id": tid, "id": {"$in": ids}},
            {"$set": {"wbs_status": status, "wbs_status_at": _iso_now(), "wbs_status_by": user.get("email", "")}})
        return {"ok": True, "updated": result.modified_count, "status": status}


    @api.post("/epbcs/projects/{pid}/tasks")
    async def upsert_task(pid: str, body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_wbs") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        proj = await db.epbcs_projects.find_one({"id": pid, "tenant_id": tid})
        if not proj:
            raise HTTPException(404, "Project not found")
        await _assert_unlocked(tid, "capex", proj.get("pov", {}), user)
        cat = body.get("asset_category", "")
        for k, lbl in (("task_name", "Task Name"), ("start_date", "Start Date"),
                       ("end_date", "End Date"), ("asset_category", "Asset Category"),
                       ("currency", "Currency"), ("spread_method", "Spread Method")):
            if not str(body.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        await _combo_check(tid, proj["division"], cat)
        cats = await _asset_cats(tid)
        cyc = await _cycle(tid)
        window = cyc["budget_months"]
        s, e = (body.get("start_date") or "")[:7], (body.get("end_date") or "")[:7]
        if s and e and s > e:
            raise HTTPException(400, "Task start date must be before its end date")
        task_months = [m for m in window if (not s or m >= s) and (not e or m <= e)]
        try:
            value = float(body.get("total_budget", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Total Budget is not a valid number")
        if value < 0:
            raise HTTPException(400, "Total Budget must be a positive number")
        spread = body.get("spread_method", "even")
        if spread == "even":
            if value <= 0:
                raise HTTPException(400, "Total Budget is mandatory and must be a positive number")
            alloc = even_spread(value, body.get("start_date", ""), body.get("end_date", ""), window)
        else:
            alloc = {}
            for m, v in (body.get("allocations") or {}).items():
                try:
                    fv = float(v or 0)
                except (TypeError, ValueError):
                    raise HTTPException(400, f"Value for {m} is not a valid number")
                if fv < 0:
                    raise HTTPException(400, f"Value for {m} must be a positive number")
                if fv and m not in task_months:
                    raise HTTPException(
                        400, f"{m} is outside the task period ({s} to {e}) — "
                             "data entry is only allowed between the Start and End Date")
                if fv and m in task_months:
                    alloc[m] = fv
            if not alloc:
                raise HTTPException(400, "Manual spread requires at least one monthly amount within the task period")
            value = round(sum(alloc.values()), 2)
        tasks = proj.get("tasks", [])
        task = {
            "task_no": int(body.get("task_no") or (max((t["task_no"] for t in tasks), default=0) + 1)),
            "task_name": body.get("task_name", ""),
            "description": body.get("description", ""),
            "supplier": body.get("supplier", ""),
            "start_date": body.get("start_date", ""),
            "end_date": body.get("end_date", ""),
            "asset_category": cat,
            "useful_life_months": int(cats.get(cat, {}).get("attrs", {}).get("useful_life_months", 0) or 0),
            "currency": body.get("currency", ""),
            "spread_method": spread,
            "total_budget": value,
            "allocations": alloc,
        }
        tasks = [t for t in tasks if t["task_no"] != task["task_no"]] + [task]
        tasks.sort(key=lambda t: t["task_no"])
        await db.epbcs_projects.update_one(
            {"id": pid, "tenant_id": tid},
            {"$set": {"tasks": tasks, "updated_at": _iso_now(), "updated_by": user.get("email", "")}})
        return task

    @api.delete("/epbcs/projects/{pid}/tasks/{task_no}")
    async def delete_task(pid: str, task_no: int, user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_wbs") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        proj = await db.epbcs_projects.find_one({"id": pid, "tenant_id": tid})
        if proj:
            tasks = [t for t in proj.get("tasks", []) if t["task_no"] != task_no]
            await db.epbcs_projects.update_one(
                {"id": pid, "tenant_id": tid}, {"$set": {"tasks": tasks}})
        return {"ok": True}

    # ---- Capital planning (derived) ----------------------------------------
    def _planning_rows(projects: list, cats: dict, window: list, actuals_through: str = "") -> list:
        rows = []
        for p in projects:
            tasks = p.get("tasks", [])
            end_dates = [t["end_date"] for t in tasks if t.get("end_date")]
            cap_date = max(end_dates) if end_dates else ""
            cap_month = cap_date[:7] if cap_date else ""
            by_cat = {}
            for t in tasks:
                by_cat.setdefault(t.get("asset_category", ""), 0)
                by_cat[t.get("asset_category", "")] += t.get("total_budget", 0)
            for cat, cost in by_cat.items():
                life = int(cats.get(cat, {}).get("attrs", {}).get("useful_life_months", 0) or 0)
                rows.append({
                    "project_code": p["project_code"], "project_name": p["project_name"],
                    "division": p["division"], "asset_category": cat,
                    "is_existing": bool(actuals_through) and _project_is_existing(p, actuals_through),
                    "capitalisation_date": cap_date, "asset_cost": round(cost, 2),
                    "useful_life_months": life,
                    "depreciation": depreciation_series(cost, 0, life, cap_month, window),
                })
        return rows

    @api.post("/epbcs/capital-planning")
    async def capital_planning(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "capex_capital_planning")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        projects = await db.epbcs_projects.find(
            {"tenant_id": tid, "pov_key": _capex_pk(body.get("pov") or {})}, {"_id": 0}).to_list(1000)
        cats = await _asset_cats(tid)
        return {"months": cyc["budget_months"], "scenario_by_month": cyc["scenario_by_month"],
                "rows": _planning_rows(projects, cats, cyc["budget_months"], cyc["actuals_through"]),
                "perm": perm}

    # ---- Non-project CapEx ---------------------------------------------------
    def _asset_view(a: dict, window: list) -> dict:
        out = {k: v for k, v in a.items() if k != "_id"}
        out["asset_cost"] = round(float(a.get("units", 0) or 0) * float(a.get("rate", 0) or 0), 2)
        out["depreciation"] = depreciation_series(
            out["asset_cost"], a.get("salvage_value", 0), a.get("useful_life_months", 0),
            (a.get("capitalization_start") or "")[:7], window)
        return out

    @api.post("/epbcs/assets/list")
    async def list_assets(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "capex_non_project")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        assets = await db.epbcs_assets.find(
            {"tenant_id": tid, "pov_key": _capex_pk(body.get("pov") or {})}).to_list(1000)
        views = [_asset_view(a, cyc["budget_months"]) for a in assets]
        for a, v in zip(assets, views):
            v["is_existing"] = _asset_is_existing(a, cyc["actuals_through"])
        return {"months": cyc["budget_months"], "scenario_by_month": cyc["scenario_by_month"],
                "assets": views, "perm": perm}

    @api.post("/epbcs/assets")
    async def upsert_asset(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_non_project") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        pov = body.get("pov") or {}
        await _assert_unlocked(tid, "capex", pov, user)
        if body.get("id"):
            existing_asset = await db.epbcs_assets.find_one({"id": body["id"], "tenant_id": tid})
            if existing_asset:
                cyc0 = await _cycle(tid)
                if _asset_is_existing(existing_asset, cyc0["actuals_through"]):
                    raise HTTPException(400, "This asset has already been capitalised — it is locked for editing.")
        div = body.get("division", "")
        cat = body.get("asset_category", "")
        for k, lbl in (("division", "Division"), ("purchase_date", "Purchase Date"),
                       ("asset_category", "Asset Category"), ("currency", "Currency"),
                       ("capitalization_start", "Capitalization Start")):
            if not str(body.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        await _combo_check(tid, div, cat)
        cats = await _asset_cats(tid)
        life = int(cats.get(cat, {}).get("attrs", {}).get("useful_life_months", 0) or 0)
        try:
            units = float(body.get("units", 0) or 0)
            rate = float(body.get("rate", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Units and Rate must be valid numbers")
        if units <= 0 or units != int(units):
            raise HTTPException(400, "Units is mandatory and must be a positive whole number")
        if rate <= 0:
            raise HTTPException(400, "Rate is mandatory and must be a positive number")
        yy = await _budget_year_2d(tid)
        code = body.get("asset_code", "")
        if not code:
            prefix = f"{div}_FY{yy}_DP_"
            seq = await db.epbcs_assets.count_documents(
                {"tenant_id": tid, "asset_code": {"$regex": f"^{prefix}"}}) + 1
            code = f"{prefix}{seq:03d}"
        doc = {
            "id": body.get("id") or new_id(), "tenant_id": tid,
            "pov_key": _capex_pk(pov), "pov": pov,
            "asset_code": code, "division": div,
            "description": body.get("description", ""),
            "purchase_date": body.get("purchase_date", ""),
            "supplier": body.get("supplier", ""),
            "asset_category": cat, "useful_life_months": life,
            "capitalization_start": body.get("capitalization_start", ""),
            "units": int(units),
            "rate": rate,
            "currency": body.get("currency", ""),
            "salvage_value": float(body.get("salvage_value", 0) or 0),
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        if doc["salvage_value"] < 0:
            raise HTTPException(400, "Salvage Value must be a positive number")
        await db.epbcs_assets.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        cyc = await _cycle(tid)
        return _asset_view(doc, cyc["budget_months"])

    @api.delete("/epbcs/assets/{aid}")
    async def delete_asset(aid: str, user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_non_project") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        existing_asset = await db.epbcs_assets.find_one({"id": aid, "tenant_id": tid})
        if existing_asset:
            cyc = await _cycle(tid)
            if _asset_is_existing(existing_asset, cyc["actuals_through"]):
                raise HTTPException(400, "This asset has already been capitalised and cannot be deleted.")
        await db.epbcs_assets.delete_one({"id": aid, "tenant_id": tid})
        return {"ok": True}

    # ---- Valid combinations --------------------------------------------------
    @api.get("/epbcs/valid-combos")
    async def list_combos(user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_valid_combinations") == "none":
            raise HTTPException(403, "No access to this form")
        return await db.epbcs_valid_combos.find(
            {"tenant_id": _tid(user)}, {"_id": 0}).to_list(2000)

    @api.post("/epbcs/valid-combos")
    async def toggle_combo(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "capex_valid_combinations") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        div, cat = body.get("division", ""), body.get("asset_category", "")
        if not div or not cat:
            raise HTTPException(400, "division and asset_category required")
        if body.get("valid"):
            await db.epbcs_valid_combos.update_one(
                {"tenant_id": tid, "division": div, "asset_category": cat},
                {"$set": {"tenant_id": tid, "division": div, "asset_category": cat,
                          "updated_at": _iso_now(), "updated_by": user.get("email", "")}},
                upsert=True)
        else:
            await db.epbcs_valid_combos.delete_one(
                {"tenant_id": tid, "division": div, "asset_category": cat})
        return {"ok": True}

    # ---- CapEx review (aggregated) -------------------------------------------
    async def _capex_review_data(tid: str, pk: str) -> dict:
        cyc = await _cycle(tid)
        window = cyc["budget_months"]
        cats = await _asset_cats(tid)
        rows = []

        projects = await db.epbcs_projects.find({"tenant_id": tid, "pov_key": pk}).to_list(1000)
        for p in projects:
            tasks = p.get("tasks", [])
            capex, depn = {}, {}
            for t in tasks:
                for m, v in (t.get("allocations") or {}).items():
                    capex[m] = round(capex.get(m, 0) + v, 2)
            for prow in _planning_rows([p], cats, window):
                for m, v in prow["depreciation"].items():
                    depn[m] = round(depn.get(m, 0) + v, 2)
            rows.append({
                "source": "Project", "code": p["project_code"], "name": p["project_name"],
                "division": p["division"],
                "asset_category": ", ".join(sorted({t.get("asset_category", "") for t in tasks
                                                    if t.get("asset_category")})),
                "total_cost": round(sum(t.get("total_budget", 0) for t in tasks), 2),
                "capex": capex, "depreciation": depn,
            })

        assets = await db.epbcs_assets.find({"tenant_id": tid, "pov_key": pk}).to_list(1000)
        for a in assets:
            view = _asset_view(a, window)
            pm = (a.get("purchase_date") or "")[:7]
            rows.append({
                "source": "Asset Purchase", "code": a["asset_code"],
                "name": a.get("description", ""),
                "division": a["division"],
                "asset_category": a.get("asset_category", ""),
                "total_cost": view["asset_cost"],
                "capex": ({pm: view["asset_cost"]} if pm in window else {}),
                "depreciation": view["depreciation"],
            })
        rows.sort(key=lambda r: (r["source"], r["code"]))
        return {"months": window, "scenario_by_month": cyc["scenario_by_month"], "rows": rows}

    @api.post("/epbcs/capex-review")
    async def capex_review(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "capex_review")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        data = await _capex_review_data(_tid(user), _capex_pk(body.get("pov") or {}))
        data["perm"] = perm
        return data

    # ===== Phase 4: Workforce =================================================
    async def _salary_accounts(tid: str) -> list:
        accs = await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "account"}, {"_id": 0}).to_list(5000)
        return [a for a in accs if a.get("attrs", {}).get("budget_method") == "workforce"]

    async def _pay_rates(tid: str, pay_pk: str) -> dict:
        out = {}
        async for s in db.epbcs_pay_scales.find({"tenant_id": tid, "pov_key": pay_pk}):
            out[(s["code"], s["employee_category"])] = s.get("rates", {})
        return out

    def _merged_rates(pay: dict, grade: str, category: str) -> dict:
        return dict(pay.get((grade, category), {}))

    def _employee_month_value(e: dict, base_v: float, m: str) -> float:
        lwd = (e.get("last_working_date") or "")[:7]
        if e.get("serving_notice") and lwd and m > lwd:
            return 0.0
        eff = (e.get("increment_effective_from") or "")[:7]
        inc = float(e.get("increment_pct", 0) or 0)
        if eff and m >= eff:
            return base_v * (1 + inc / 100)
        return base_v

    async def _workforce_data(tid: str, pk: str, window: list, year: str) -> dict:
        """Employees, hires (with computed compensation) and account totals."""
        sal_accounts = await _salary_accounts(tid)
        pay = await _pay_rates(tid, f"{pk}|{year}")
        employees = await db.epbcs_employees.find(
            {"tenant_id": tid, "pov_key": pk}, {"_id": 0}).to_list(2000)
        hires = await db.epbcs_new_hires.find(
            {"tenant_id": tid, "pov_key": pk}, {"_id": 0}).to_list(2000)
        existing = {}
        for e in employees:
            monthly = e.get("monthly", {})
            e["monthly_total"] = round(sum(float(v or 0) for v in monthly.values()), 2)
            for acct, v in monthly.items():
                for m in window:
                    val = _employee_month_value(e, float(v or 0), m)
                    existing.setdefault(acct, {})[m] = round(
                        existing.get(acct, {}).get(m, 0) + val, 2)
        new = {}
        for h in hires:
            rates = _merged_rates(pay, h.get("grade", ""), h.get("employee_category", ""))
            hc = float(h.get("headcounts", 0) or 0)
            start = (h.get("start_date") or "")[:7]
            comp = {a: round(float(r or 0) * hc, 2) for a, r in rates.items()}
            h["compensation"] = comp
            h["monthly_total"] = round(sum(comp.values()), 2)
            active = [m for m in window if not start or m >= start]
            h["active_months"] = len(active)
            for acct, v in comp.items():
                for m in active:
                    new.setdefault(acct, {})[m] = round(
                        new.get(acct, {}).get(m, 0) + v, 2)
        return {"salary_accounts": sal_accounts, "employees": employees,
                "hires": hires, "existing": existing, "new": new}

    @api.get("/epbcs/pay-scales")
    async def list_pay_scales(entity: str = "", line_of_business: str = "", department: str = "",
                              version: str = "", year: str = "",
                              user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_grade_pay") == "none":
            raise HTTPException(403, "No access to pay scales")
        tid = _tid(user)
        pk = "|".join([entity, line_of_business, department, version, year])
        return await db.epbcs_pay_scales.find({"tenant_id": tid, "pov_key": pk}, {"_id": 0}).to_list(1000)

    @api.post("/epbcs/pay-scales")
    async def upsert_pay_scale(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_grade_pay") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        pov = body.get("pov") or {}
        code, cat = body.get("code", ""), body.get("employee_category", "")
        if not code or not cat:
            raise HTTPException(400, "code and employee_category required")
        if not all(str(pov.get(k) or "").strip() for k in
                   ("entity", "line_of_business", "department", "version", "year")):
            raise HTTPException(400, "Entity, Line of Business, Department, Version and Year are all required")
        tid = _tid(user)
        pk = "|".join(pov.get(k, "") for k in
                      ("entity", "line_of_business", "department", "version", "year"))
        rates = {a: float(v or 0) for a, v in (body.get("rates") or {}).items()}
        if any(v < 0 for v in rates.values()):
            raise HTTPException(400, "Pay scale rates must be positive numbers")
        basic = next((a["code"] for a in await _salary_accounts(tid)
                      if "basic" in (a.get("name") or "").lower()), "")
        if basic and rates.get(basic, 0) <= 0:
            raise HTTPException(400, "Basic Salary is mandatory and must be a positive number")
        await db.epbcs_pay_scales.update_one(
            {"tenant_id": tid, "pov_key": pk, "code": code, "employee_category": cat},
            {"$set": {"tenant_id": tid, "pov_key": pk, "pov": pov, "code": code,
                      "employee_category": cat,
                      "rates": rates,
                      "updated_at": _iso_now(), "updated_by": user.get("email", "")}},
            upsert=True)
        return {"ok": True}

    @api.post("/epbcs/employees/list")
    async def list_employees(body: dict = Body(...), user: dict = Depends(get_current_user)):
        form = body.get("form", "wf_existing")
        if form not in ("wf_existing", "wf_increment", "wf_attrition"):
            form = "wf_existing"
        perm = await _perm(user, form)
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        wf = await _workforce_data(tid, _capex_pk(body.get("pov") or {}), cyc["budget_months"],
                                   cyc["budget_months"][0][:4])
        fc_months = [m for m in cyc["months"] if cyc["scenario_by_month"].get(m) == "Forecast"]
        bud_months = [m for m in cyc["months"] if cyc["scenario_by_month"].get(m) == "Budget"]
        for e in wf["employees"]:
            monthly = e.get("monthly", {})
            e["forecast_total"] = round(sum(
                _employee_month_value(e, float(v or 0), m) for v in monthly.values() for m in fc_months), 2)
            e["budget_total"] = round(sum(
                _employee_month_value(e, float(v or 0), m) for v in monthly.values() for m in bud_months), 2)
        return {"months": cyc["budget_months"], "forecast_months": fc_months, "budget_year_months": bud_months,
                "salary_accounts": wf["salary_accounts"], "employees": wf["employees"], "perm": perm}

    @api.post("/epbcs/employees")
    async def upsert_employee(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_existing") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        pov = body.get("pov") or {}
        await _assert_unlocked(tid, "workforce", pov, user)
        if not body.get("employee_code"):
            raise HTTPException(400, "Employee Code is mandatory")
        emp_code = body["employee_code"].strip()
        for k, lbl in (("employee_name", "Employee Name"), ("division", "Division"),
                       ("position", "Position"), ("grade", "Grade"),
                       ("employee_category", "Employee Category")):
            if not str(body.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        if not body.get("id"):
            dup = await db.epbcs_employees.find_one(
                {"tenant_id": tid, "employee_code": emp_code}, {"_id": 0})
            if dup:
                dp = dup.get("pov") or {}
                raise HTTPException(
                    400, f"Employee code '{emp_code}' already exists for {dup.get('employee_name', '')} "
                         f"in POV [{dp.get('entity', '')}/{dp.get('line_of_business', '')}/"
                         f"{dp.get('department', '')} {dp.get('version', '')}] — edit that employee "
                         "instead of creating a duplicate, or use a different employee_code.")
        monthly = {a: float(v or 0) for a, v in (body.get("monthly") or {}).items()}
        if any(v < 0 for v in monthly.values()):
            raise HTTPException(400, "Salary amounts must be positive numbers")
        basic = next((a["code"] for a in await _salary_accounts(tid)
                      if "basic" in (a.get("name") or "").lower()), "")
        if basic and monthly.get(basic, 0) <= 0:
            raise HTTPException(400, "Basic Salary is mandatory and must be a positive number")
        doc = {
            "id": body.get("id") or new_id(), "tenant_id": tid,
            "pov_key": _capex_pk(pov), "pov": pov,
            "division": body.get("division", ""),
            "employee_code": emp_code,
            "employee_name": body.get("employee_name", ""),
            "position": body.get("position", ""), "grade": body.get("grade", ""),
            "employee_category": body.get("employee_category", "Permanent"),
            "monthly": monthly,
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.epbcs_employees.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epbcs/employees/{eid}")
    async def delete_employee(eid: str, user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_existing") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        await db.epbcs_employees.delete_one({"id": eid, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.post("/epbcs/employees/increment")
    async def upsert_increment(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_increment") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        emp = await db.epbcs_employees.find_one({"id": body.get("id", ""), "tenant_id": tid})
        if not emp:
            raise HTTPException(404, "Employee not found")
        await _assert_unlocked(tid, "workforce", emp.get("pov") or {}, user)
        try:
            inc = float(body.get("increment_pct", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Increment % must be a valid number")
        if inc < 0:
            raise HTTPException(400, "Increment % cannot be negative")
        eff = body.get("effective_from", "")
        if eff and not re.match(r"^\d{4}-\d{2}(-\d{2})?$", eff):
            raise HTTPException(400, "Effective From Date must be a valid date")
        if inc and not eff:
            raise HTTPException(400, "Effective From Date is required when an increment % is set")
        await db.epbcs_employees.update_one({"id": emp["id"], "tenant_id": tid}, {"$set": {
            "increment_pct": inc, "increment_effective_from": eff,
            "increment_comments": body.get("comments", ""),
            "updated_at": _iso_now(), "updated_by": user.get("email", "")}})
        return {"ok": True}

    @api.post("/epbcs/employees/attrition")
    async def upsert_attrition(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_attrition") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        emp = await db.epbcs_employees.find_one({"id": body.get("id", ""), "tenant_id": tid})
        if not emp:
            raise HTTPException(404, "Employee not found")
        await _assert_unlocked(tid, "workforce", emp.get("pov") or {}, user)
        serving = bool(body.get("serving_notice"))
        lwd = body.get("last_working_date", "") if serving else ""
        if serving and not lwd:
            raise HTTPException(400, "Expected Last Working Date is required when Serving Notice is Yes")
        if lwd and not re.match(r"^\d{4}-\d{2}-\d{2}$", lwd):
            raise HTTPException(400, "Expected Last Working Date must be a valid date")
        await db.epbcs_employees.update_one({"id": emp["id"], "tenant_id": tid}, {"$set": {
            "serving_notice": serving, "last_working_date": lwd,
            "attrition_comments": body.get("comments", ""),
            "updated_at": _iso_now(), "updated_by": user.get("email", "")}})
        return {"ok": True}

    @api.post("/epbcs/new-hires/list")
    async def list_new_hires(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "wf_new_hires")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        wf = await _workforce_data(tid, _capex_pk(body.get("pov") or {}), cyc["budget_months"],
                                   cyc["budget_months"][0][:4])
        return {"months": cyc["budget_months"], "salary_accounts": wf["salary_accounts"],
                "hires": wf["hires"], "perm": perm}

    @api.post("/epbcs/new-hires")
    async def upsert_new_hire(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_new_hires") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        tid = _tid(user)
        pov = body.get("pov") or {}
        await _assert_unlocked(tid, "workforce", pov, user)
        for k, lbl in (("grade", "Grade"), ("start_date", "Start Date"),
                       ("nationality_type", "Nationality Type"),
                       ("employee_category", "Employee Category")):
            if not str(body.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        if not await db.epbcs_dimensions.find_one(
                {"tenant_id": tid, "dim_type": "grade", "code": body["grade"]}):
            raise HTTPException(400, f"Unknown grade '{body['grade']}'")
        try:
            hc = float(body.get("headcounts", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Headcounts must be a valid number")
        if hc <= 0 or hc != int(hc):
            raise HTTPException(400, "Headcounts is mandatory and must be a positive whole number")
        req_id = body.get("request_id", "")
        if not req_id:
            yy = await _budget_year_2d(tid)
            prefix = f"TBH_FY{yy}_"
            seq = await db.epbcs_new_hires.count_documents(
                {"tenant_id": tid, "request_id": {"$regex": f"^{prefix}"}}) + 1
            req_id = f"{prefix}{seq:03d}"
        doc = {
            "id": body.get("id") or new_id(), "tenant_id": tid,
            "pov_key": _capex_pk(pov), "pov": pov,
            "request_id": req_id, "grade": body.get("grade", ""),
            "start_date": body.get("start_date", ""),
            "nationality_type": body.get("nationality_type", ""),
            "employee_category": body.get("employee_category", "Permanent"),
            "headcounts": int(hc),
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.epbcs_new_hires.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epbcs/new-hires/{hid}")
    async def delete_new_hire(hid: str, user: dict = Depends(get_current_user)):
        if await _perm(user, "wf_new_hires") not in ("input", "full"):
            raise HTTPException(403, "Input permission required")
        await db.epbcs_new_hires.delete_one({"id": hid, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.post("/epbcs/workforce-review")
    async def workforce_review(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "wf_review")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        tid = _tid(user)
        cyc = await _cycle(tid)
        window = cyc["budget_months"]
        wf = await _workforce_data(tid, _capex_pk(body.get("pov") or {}), window, window[0][:4])
        rows = []
        for a in wf["salary_accounts"]:
            code = a["code"]
            ex, nw = wf["existing"].get(code, {}), wf["new"].get(code, {})
            total = {m: round(ex.get(m, 0) + nw.get(m, 0), 2) for m in window}
            rows.append({"account": code, "name": a["name"],
                         "existing": ex, "new_hires": nw, "total": total})
        return {"months": window, "rows": rows, "perm": perm}

    @api.post("/epbcs/workforce/seed-demo")
    async def seed_demo_workforce(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        tid = _tid(user)
        pov = body.get("pov") or {}
        pk = _capex_pk(pov)
        cyc = await _cycle(tid)
        year = cyc["budget_months"][0][:4]
        pay_pk = f"{pk}|{year}"
        pay_pov = {**pov, "year": year}
        sal = [a["code"] for a in await _salary_accounts(tid)]
        base = {"60100": 8000, "60200": 2500, "60300": 800}
        for i, code in enumerate(["G1", "G2", "G3"]):
            for cat, mult in (("Permanent", 1.0), ("Contract", 0.85)):
                rates = {a: round(base.get(a, 1000) * (1 + 0.35 * i) * mult, 2) for a in sal}
                await db.epbcs_pay_scales.update_one(
                    {"tenant_id": tid, "pov_key": pay_pk, "code": code, "employee_category": cat},
                    {"$set": {"tenant_id": tid, "pov_key": pay_pk, "pov": pay_pov, "code": code,
                              "employee_category": cat, "rates": rates,
                              "updated_at": _iso_now(), "updated_by": user.get("email", "")}},
                    upsert=True)
        demo_emps = [
            ("EMP001", "Aisha Rahman", "D10", "P01", "G2"),
            ("EMP002", "Omar Khalid", "D10", "P01", "G1"),
            ("EMP003", "Fatima Noor", "D20", "P02", "G2"),
            ("EMP004", "Yusuf Hamdan", "D30", "P03", "G3"),
            ("EMP005", "Layla Haddad", "D30", "P02", "G2"),
        ]
        pay = await _pay_rates(tid, pay_pk)
        for code, name, div, pos, grade in demo_emps:
            monthly = _merged_rates(pay, grade, "Permanent")
            await db.epbcs_employees.update_one(
                {"tenant_id": tid, "pov_key": pk, "employee_code": code},
                {"$set": {"tenant_id": tid, "pov_key": pk, "pov": pov,
                          "division": div, "employee_code": code, "employee_name": name,
                          "position": pos, "grade": grade, "employee_category": "Permanent",
                          "monthly": monthly, "updated_at": _iso_now(),
                          "updated_by": user.get("email", "")},
                 "$setOnInsert": {"id": new_id()}},
                upsert=True)
        return {"ok": True, "pay_scales": 6, "employees": len(demo_emps)}

    # ===== Phase 5: Financial statements, approvals, dashboards ==============
    APPROVAL_SECTIONS = ["revenue", "opex", "capex", "workforce", "financials"]
    SLA_STATUSES = ["first_pass", "awaiting_clarification", "under_review"]

    def _add_business_days(start_iso: str, days: int, weekdays_only: bool) -> str:
        d = date.fromisoformat(start_iso[:10])
        if not weekdays_only:
            from datetime import timedelta
            return (d + timedelta(days=days)).isoformat()
        from datetime import timedelta
        added = 0
        while added < days:
            d += timedelta(days=1)
            if d.weekday() < 5:
                added += 1
        return d.isoformat()

    async def _due_date_for(tid: str, status: str, from_iso: str) -> str | None:
        if status not in SLA_STATUSES:
            return None
        sla = await db.epbcs_sla_settings.find_one({"tenant_id": tid}) or {}
        rule = (sla.get("rules") or {}).get(status) or {"sla_days": 3}
        return _add_business_days(from_iso, int(rule.get("sla_days", 3)), bool(sla.get("weekdays_only", True)))

    async def _assert_unlocked(tid: str, section: str, pov: dict, user: dict | None = None):
        pk = _capex_pk(pov)
        doc = await db.epbcs_approvals.find_one(
            {"tenant_id": tid, "pov_key": pk, "section": section})
        if not doc:
            return
        status = doc.get("status", "draft")
        if status in ("under_review", "approved"):
            state = ("approved and locked" if status == "approved"
                     else "submitted for review and locked")
            raise HTTPException(423, f"The {section} budget is {state} for this POV")
        if user is None:
            return
        email = (user.get("email") or "").lower()
        if (await _get_role(user)) == "admin":
            return
        if status == "awaiting_clarification":
            assignee = (doc.get("clarification_assignee") or "").lower()
            if assignee and email != assignee:
                raise HTTPException(
                    423, f"The {section} budget is awaiting clarification from {assignee} — "
                         "only they can edit it right now")
        elif status in ("first_pass", "rejected"):
            owner = (doc.get("owner") or "").lower()
            if owner and email != owner:
                assign = await _assignment(tid, section, pov)
                alt = ((assign.get("alt_owner") or "").lower() if assign else "")
                if email != alt:
                    raise HTTPException(
                        423, f"{owner} has taken ownership of the {section} budget for this POV — "
                             "only the owner can edit it")

    async def _dep_by_account(tid: str, pk: str, window: list) -> dict:
        """Monthly depreciation grouped by the GL account mapped on each asset category."""
        cats = await _asset_cats(tid)

        def acct_for(cat: str) -> str:
            return ((cats.get(cat, {}).get("attrs") or {}).get("depreciation_expense_account")
                    or "70100")

        out = {}

        def add(cat, series):
            tgt = out.setdefault(acct_for(cat), {})
            for m, v in series.items():
                tgt[m] = round(tgt.get(m, 0) + v, 2)

        projects = await db.epbcs_projects.find({"tenant_id": tid, "pov_key": pk}).to_list(1000)
        for row in _planning_rows(projects, cats, window):
            add(row["asset_category"], row["depreciation"])
        async for a in db.epbcs_assets.find({"tenant_id": tid, "pov_key": pk}):
            add(a.get("asset_category", ""), _asset_view(a, window)["depreciation"])
        return out

    async def _statement_data(tid: str, pov: dict) -> dict:
        cyc = await _cycle(tid)
        months = cyc["months"]
        window = cyc["budget_months"]
        pk4 = _capex_pk(pov)
        accounts = await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "account"}, {"_id": 0}).to_list(5000)
        acct_by_code = {a["code"]: a for a in accounts}
        rev_codes = [a["code"] for a in accounts if a.get("attrs", {}).get("account_type") == "Revenue"]
        opex_codes = [a["code"] for a in accounts
                      if a.get("attrs", {}).get("account_type") == "Expense"
                      and a.get("attrs", {}).get("budget_method") in
                      ("other", "manual", "driver", "contract", "material", "fuel", "fleet", "")]
        wf_codes = [a["code"] for a in accounts if a.get("attrs", {}).get("budget_method") == "workforce"]

        def _match(p):
            return all(p.get(k) == pov.get(k) for k in CAPEX_POV)

        acc_values = {}

        def _add(code, series):
            tgt = acc_values.setdefault(code, {})
            for m, v in series.items():
                tgt[m] = round(tgt.get(m, 0) + v, 2)

        # plannable values from saved grid lines (grouped by sub-POV for driver deps)
        lines = [l async for l in db.epbcs_budget_lines.find(
            {"tenant_id": tid, "form": {"$in": list(GRID_FORMS)}})
            if _match(l.get("pov", {})) and l["form"] != "fin_balance_sheet"]
        groups = {}
        for l in lines:
            groups.setdefault((l["form"], l["pov_key"]), []).append(l)
        actuals_cache = await _actuals_map(
            tid, pov.get("entity", ""),
            [a["code"] for a in accounts] + [d["code"] async for d in
             db.epbcs_dimensions.find({"tenant_id": tid, "dim_type": "driver"})])
        plannable = [m for m in months if m > cyc["actuals_through"]]

        for (form, _), grp in groups.items():
            grp_by_code = {l["code"]: l for l in grp}
            driver_series = {}
            if form.endswith("_driver"):
                for code, l in grp_by_code.items():
                    if l.get("row_type") == "driver":
                        driver_series[code] = compute_series(
                            method=l.get("method", "manual"), stored=l.get("values", {}),
                            actuals=actuals_cache.get(code, {}), months=months,
                            actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                            **_calc_cfg(l))
                target = rev_codes if form.startswith("revenue") else opex_codes
                for code in target:
                    formula = acct_by_code.get(code, {}).get("attrs", {}).get("driver_formula", "")
                    if formula and driver_series:
                        _add(code, {m: eval_formula(formula, {c: s.get(m, 0) for c, s in driver_series.items()}) or 0
                                    for m in plannable})
            for code, l in grp_by_code.items():
                if l.get("row_type") == "driver":
                    continue
                if form.endswith("_driver") and acct_by_code.get(code, {}).get("attrs", {}).get("driver_formula"):
                    continue
                series = compute_series(
                    method=l.get("method", "manual"), stored=l.get("values", {}),
                    actuals=actuals_cache.get(code, {}), months=months,
                    actuals_through=cyc["actuals_through"], cy_year=cyc["cy_year"],
                    **_calc_cfg(l))
                _add(code, {m: series.get(m, 0) for m in plannable})

        # product-based revenue (SKU-level qty × price) rolled up into each FG's mapped account
        prod_lines = [l async for l in db.epbcs_budget_lines.find({"tenant_id": tid, "form": "revenue_product"})
                      if _match(l.get("pov", {}))]
        if prod_lines:
            fg_products = await _products_by_type(tid, "FG")
            acct_map = {p["code"]: (p.get("attrs", {}).get("account_mapping") or "40150") for p in fg_products}
            prod_groups = {}
            for l in prod_lines:
                prod_groups.setdefault(l["pov_key"], []).append(l)
            for _pk, grp in prod_groups.items():
                qty_by_prod, price_by_prod = {}, {}
                for l in grp:
                    if "_" not in l["code"]:
                        continue
                    base_code, suffix = l["code"].rsplit("_", 1)
                    if suffix not in ("QTY", "PRICE"):
                        continue
                    series = compute_series(
                        method=l.get("method", "manual"), stored=l.get("values", {}),
                        actuals={}, months=months, actuals_through=cyc["actuals_through"],
                        cy_year=cyc["cy_year"], **_calc_cfg(l))
                    (qty_by_prod if suffix == "QTY" else price_by_prod)[base_code] = series
                for base_code, qty_series in qty_by_prod.items():
                    price_series = price_by_prod.get(base_code, {})
                    target_acc = acct_map.get(base_code, "40150")
                    _add(target_acc, {m: round(qty_series.get(m, 0) * price_series.get(m, 0), 2) for m in plannable})

        # contracts → account allocations
        async for c in db.epbcs_contracts.find(
                {"tenant_id": tid, "form": {"$in": ["revenue_contract", "opex_contract"]}}):
            if _match(c.get("pov", {})):
                _add(c["pov"].get("account", ""), c.get("allocations", {}))

        # material / fuel / fleet expenses (BOM & vehicle driven) → GL accounts
        mff_povs_by_form = {"opex_material": {}, "opex_fuel": {}, "opex_fleet": {}}
        async for l in db.epbcs_budget_lines.find(
                {"tenant_id": tid, "form": {"$in": list(mff_povs_by_form)}}):
            if _match(l.get("pov", {})):
                mff_povs_by_form[l["form"]][l["pov_key"]] = l["pov"]
        mff_grid_fns = {"opex_material": _compute_material_grid, "opex_fuel": _compute_fuel_grid,
                        "opex_fleet": _compute_fleet_grid}
        for form, povs in mff_povs_by_form.items():
            for sub_pov in povs.values():
                grid = await mff_grid_fns[form](tid, sub_pov)
                for r in grid["rows"]:
                    if r["row_type"] == "account":
                        _add(r["code"], {m: v for m, v in r["values"].items() if m in plannable})

        # actual months once per account (entity level)
        actual_months = [m for m in months if m <= cyc["actuals_through"]]
        for code in rev_codes + opex_codes:
            _add(code, {m: float(actuals_cache.get(code, {}).get(m, 0) or 0) for m in actual_months})

        wf = await _workforce_data(tid, pk4, window, cyc["budget_months"][0][:4])
        dep_by_acc = await _dep_by_account(tid, pk4, window)
        dep = {}
        for series in dep_by_acc.values():
            for m, v in series.items():
                dep[m] = round(dep.get(m, 0) + v, 2)

        def _rows(codes, source=None):
            out = []
            for code in codes:
                vals = source(code) if source else acc_values.get(code, {})
                if not any(vals.values()):
                    continue
                out.append({"code": code, "name": acct_by_code.get(code, {}).get("name", code), "values": vals})
            return out

        def _wf_vals(code):
            ex, nw = wf["existing"].get(code, {}), wf["new"].get(code, {})
            return {m: round(ex.get(m, 0) + nw.get(m, 0), 2) for m in window}

        rev_rows = _rows(rev_codes)
        opex_rows = _rows(opex_codes)
        wf_rows = _rows(wf_codes, _wf_vals)

        def _total(rows):
            t = {}
            for r in rows:
                for m, v in r["values"].items():
                    t[m] = round(t.get(m, 0) + v, 2)
            return t

        rev_t, opex_t, wf_t = _total(rev_rows), _total(opex_rows), _total(wf_rows)
        net = {m: round(rev_t.get(m, 0) - opex_t.get(m, 0) - wf_t.get(m, 0) - dep.get(m, 0), 2)
               for m in months}
        return {
            "months": months, "actuals_through": cyc["actuals_through"],
            "sections": [
                {"key": "revenue", "title": "Revenue", "rows": rev_rows, "total": rev_t},
                {"key": "opex", "title": "Operating Expenses", "rows": opex_rows, "total": opex_t},
                {"key": "workforce", "title": "Workforce Costs", "rows": wf_rows, "total": wf_t},
                {"key": "depreciation", "title": "Depreciation",
                 "rows": [{"code": acc,
                           "name": acct_by_code.get(acc, {}).get("name", f"Depreciation Expense ({acc})"),
                           "values": series}
                          for acc, series in sorted(dep_by_acc.items()) if any(series.values())],
                 "total": dep},
            ],
            "net_income": net,
        }

    @api.post("/epbcs/income-statement")
    async def income_statement(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "fin_income_statement")
        if perm == "none":
            raise HTTPException(403, "No access to this form")
        data = await _statement_data(_tid(user), body.get("pov") or {})
        data["perm"] = perm
        return data

    # ---- Excel exports ---------------------------------------------------------
    @api.post("/epbcs/export")
    async def export_excel(body: dict = Body(...), user: dict = Depends(get_current_user)):
        report = body.get("report", "")
        pov = body.get("pov") or {}
        tid = _tid(user)
        if report == "income_statement":
            if await _perm(user, "fin_income_statement") == "none":
                raise HTTPException(403, "No access to this report")
            wb = wb_income_statement(await _statement_data(tid, pov), pov)
            fname = "Budgeted_Income_Statement"
        elif report == "balance_sheet":
            if await _perm(user, "fin_balance_sheet") == "none":
                raise HTTPException(403, "No access to this report")
            wb = wb_grid(await _compute_grid(tid, "fin_balance_sheet", pov),
                         "Budgeted Balance Sheet", pov)
            fname = "Budgeted_Balance_Sheet"
        elif report == "capex_review":
            if await _perm(user, "capex_review") == "none":
                raise HTTPException(403, "No access to this report")
            wb = wb_capex_review(await _capex_review_data(tid, _capex_pk(pov)), pov)
            fname = "CapEx_Review"
        else:
            raise HTTPException(400, "report must be income_statement, balance_sheet or capex_review")
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}.xlsx"'})

    # ---- Approval workflow ---------------------------------------------------
    ASSIGN_POV_KEYS = ("entity", "division", "scenario", "version")

    @api.get("/epbcs/workflow-assignments")
    async def list_workflow_assignments(user: dict = Depends(get_current_user)):
        return await db.epbcs_workflow_assignments.find(
            {"tenant_id": _tid(user)}, {"_id": 0}).to_list(1000)

    @api.post("/epbcs/workflow-assignments")
    async def upsert_workflow_assignment(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        section = body.get("section", "")
        if section not in APPROVAL_SECTIONS:
            raise HTTPException(400, f"section must be one of {APPROVAL_SECTIONS}")
        owner = (body.get("owner") or "").strip().lower()
        reviewer = (body.get("reviewer") or "").strip().lower()
        if not owner or not reviewer:
            raise HTTPException(400, "Owner and Reviewer are mandatory")
        tid = _tid(user)
        key = {"tenant_id": tid, "section": section,
               **{k: (body.get(k) or "").strip() for k in ASSIGN_POV_KEYS}}
        existing = await db.epbcs_workflow_assignments.find_one(key)
        if not body.get("id") and existing:
            raise HTTPException(400, "An assignment for this form and POV combination already exists — edit it instead.")
        doc = {**key, "id": body.get("id") or new_id(),
               "owner": owner,
               "alt_owner": (body.get("alt_owner") or "").strip().lower(),
               "reviewer": reviewer,
               "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        await db.epbcs_workflow_assignments.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epbcs/workflow-assignments/{aid}")
    async def delete_workflow_assignment(aid: str, user: dict = Depends(get_current_user)):
        await _require_admin(user)
        await db.epbcs_workflow_assignments.delete_one({"id": aid, "tenant_id": _tid(user)})
        return {"ok": True}

    async def _assignment(tid: str, section: str, pov: dict) -> dict | None:
        """Most specific matching assignment (blank POV field = wildcard)."""
        best, best_score = None, -1
        async for d in db.epbcs_workflow_assignments.find({"tenant_id": tid, "section": section}):
            score, ok = 0, True
            for k in ASSIGN_POV_KEYS:
                v = (d.get(k) or "").strip()
                if v:
                    if v == pov.get(k):
                        score += 1
                    else:
                        ok = False
                        break
            if ok and score > best_score:
                best, best_score = d, score
        return best

    @api.post("/epbcs/approvals/list")
    async def list_approvals(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        pov = body.get("pov") or {}
        pk = _capex_pk(pov)
        saved = {a["section"]: a async for a in
                 db.epbcs_approvals.find({"tenant_id": tid, "pov_key": pk}, {"_id": 0})}
        role = await _get_role(user)
        today = date.today().isoformat()
        out = []
        for s in APPROVAL_SECTIONS:
            a = saved.get(s) or {"section": s, "status": "draft", "owner": "",
                                 "clarification_assignee": "", "history": []}
            if a.get("status") == "rejected":
                a["status"] = "first_pass"
            assign = await _assignment(tid, s, pov)
            a["assignment"] = ({"owner": assign.get("owner", ""),
                                "alt_owner": assign.get("alt_owner", ""),
                                "reviewer": assign.get("reviewer", "")} if assign else None)
            a["due_date"] = a.get("due_date")
            a["overdue"] = bool(a.get("due_date")) and a["due_date"] < today and a["status"] in SLA_STATUSES
            out.append(a)
        return {"role": role, "email": user.get("email", ""), "approvals": out}

    # ---- SLA & Notification setup + Budget Process SLA setup ----------------
    @api.get("/epbcs/sla-settings")
    async def get_sla_settings(user: dict = Depends(get_current_user)):
        doc = await db.epbcs_sla_settings.find_one({"tenant_id": _tid(user)}, {"_id": 0})
        return doc or {"tenant_id": _tid(user), "weekdays_only": True,
                       "rules": {s: {"sla_days": 3, "remind_before_days": 1} for s in SLA_STATUSES},
                       "is_default": True}

    @api.post("/epbcs/sla-settings")
    async def save_sla_settings(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        rules_in = body.get("rules") or {}
        clean = {}
        for s in SLA_STATUSES:
            r = rules_in.get(s) or {}
            try:
                days = max(1, int(r.get("sla_days", 3)))
                remind = max(0, int(r.get("remind_before_days", 1)))
            except (TypeError, ValueError):
                raise HTTPException(400, f"Invalid SLA values for status '{s}'")
            clean[s] = {"sla_days": days, "remind_before_days": remind}
        doc = {"tenant_id": _tid(user), "weekdays_only": bool(body.get("weekdays_only", True)),
               "rules": clean, "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        await db.epbcs_sla_settings.update_one({"tenant_id": _tid(user)}, {"$set": doc}, upsert=True)
        return doc

    @api.get("/epbcs/budget-processes")
    async def list_budget_processes(user: dict = Depends(get_current_user)):
        return await db.epbcs_budget_processes.find(
            {"tenant_id": _tid(user)}, {"_id": 0}).sort("start_date", -1).to_list(500)

    @api.post("/epbcs/budget-processes")
    async def upsert_budget_process(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await _require_admin(user)
        name, start_date = (body.get("name") or "").strip(), (body.get("start_date") or "").strip()
        if not name or not start_date:
            raise HTTPException(400, "name and start_date are required")
        tid = _tid(user)
        doc = {"tenant_id": tid, "id": body.get("id") or new_id(), "name": name, "start_date": start_date,
               "workflow_ids": body.get("workflow_ids") or [],
               "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        await db.epbcs_budget_processes.update_one({"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epbcs/budget-processes/{pid}")
    async def delete_budget_process(pid: str, user: dict = Depends(get_current_user)):
        await _require_admin(user)
        await db.epbcs_budget_processes.delete_one({"id": pid, "tenant_id": _tid(user)})
        return {"ok": True}

    async def _epbcs_sla_tick_impl():
        """Reminder (approaching due date) + escalation (overdue) emails. Ticked every 5 min."""
        if not smtp_configured():
            return
        today_iso = date.today().isoformat()
        async for doc in db.epbcs_approvals.find(
                {"due_date": {"$nin": [None, ""]}, "status": {"$in": SLA_STATUSES}}):
            due = doc.get("due_date")
            tid = doc["tenant_id"]
            sla = await db.epbcs_sla_settings.find_one({"tenant_id": tid}) or {}
            rule = (sla.get("rules") or {}).get(doc["status"], {})
            remind_before = int(rule.get("remind_before_days", 1))
            days_left = (date.fromisoformat(due) - date.fromisoformat(today_iso)).days
            if doc["status"] == "awaiting_clarification":
                recipients = [doc.get("clarification_assignee", "")]
            elif doc["status"] == "under_review":
                assign = await _assignment(tid, doc["section"], doc.get("pov", {}))
                recipients = [assign["reviewer"]] if assign and assign.get("reviewer") else []
            else:
                recipients = [doc.get("owner", "")]
            recipients = sorted({r for r in recipients if r})
            if not recipients:
                continue
            label = SECTION_LABELS.get(doc["section"], doc["section"])
            pov_str = " · ".join(f"{k.title()}: {v}" for k, v in (doc.get("pov") or {}).items() if v)
            if days_left < 0 and doc.get("escalated_on") != today_iso:
                subject = f"[Vaku Planning] OVERDUE — {label}"
                html = (f"<p>The <b>{label}</b> for POV {pov_str} is now <b>overdue</b> "
                        f"(was due {due}). Please action it immediately.</p>")
                for r in recipients:
                    asyncio.get_event_loop().run_in_executor(None, lambda r=r: send_email(r, subject, html))
                await db.epbcs_approvals.update_one({"_id": doc["_id"]}, {"$set": {"escalated_on": today_iso}})
            elif 0 <= days_left <= remind_before and doc.get("reminded_on") != today_iso:
                subject = f"[Vaku Planning] Reminder — {label} due {due}"
                html = (f"<p>The <b>{label}</b> for POV {pov_str} is due on <b>{due}</b> "
                        f"({days_left} day(s) left).</p>")
                for r in recipients:
                    asyncio.get_event_loop().run_in_executor(None, lambda r=r: send_email(r, subject, html))
                await db.epbcs_approvals.update_one({"_id": doc["_id"]}, {"$set": {"reminded_on": today_iso}})

    @api.post("/epbcs/sla-tick-now")
    async def sla_tick_now(user: dict = Depends(get_current_user)):
        await _require_admin(user)
        await _epbcs_sla_tick_impl()
        return {"ok": True}

    SECTION_LABELS = {"revenue": "Revenue Budget", "opex": "OpEx Budget",
                      "capex": "CapEx Budget", "workforce": "Workforce Budget",
                      "financials": "Financial Statements"}
    STATUS_TITLES = {"draft": "Draft", "first_pass": "First Pass",
                     "awaiting_clarification": "Awaiting Clarification",
                     "under_review": "Under Review", "approved": "Approved"}

    async def _epbcs_users_by_role(tid: str, comp: str, roles: set) -> list:
        q = ({"company": {"$regex": f"^{comp}$", "$options": "i"}}
             if comp else {"_id": None})
        users = await db.users.find(q, {"email": 1, "role": 1}).to_list(500)
        assigned = {r["user_email"]: r["epbcs_role"]
                    async for r in db.epbcs_user_roles.find({"tenant_id": tid})}
        out = []
        for u in users:
            role = ("admin" if u.get("role") in ("admin", "product_admin")
                    else assigned.get(u.get("email", ""), "viewer"))
            if role in roles and u.get("email"):
                out.append(u["email"])
        return out

    def _render_approval_email(section: str, action: str, to_status: str,
                               pov: dict, by: str, comment: str) -> tuple:
        label = SECTION_LABELS.get(section, section)
        pov_str = " · ".join(f"{k.title()}: {v}" for k, v in pov.items() if v)
        verb = {"submit": "submitted for review", "approve": "approved",
                "reject": "rejected (returned to First Pass)",
                "clarify": "assigned for clarification"}.get(action, action)
        subject = f"[Vaku Planning] {label} {verb} — {pov.get('entity', '')}/{pov.get('division', '')}"
        cta = ("Please review and approve or reject it in the EPBCS Approval Workflow."
               if action == "submit" else
               "The section is now locked for editing." if action == "approve" else
               "Please revise the budget and resubmit.")
        comment_html = (f'<p style="margin:12px 0 0 0;font:13px/1.55 -apple-system,sans-serif;'
                        f'color:#475569;"><b>Comment:</b> {comment}</p>' if comment else "")
        html = f"""<!doctype html>
<html><body style="margin:0;padding:0;background:#F8FAFC;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F8FAFC;padding:24px 0;">
    <tr><td align="center">
      <table role="presentation" width="560" cellpadding="0" cellspacing="0" style="background:#fff;border:1px solid #E2E8F0;">
        <tr><td style="background:#0B1E3F;padding:18px 22px;">
          <span style="display:inline-block;width:28px;height:28px;background:#C8A24B;color:#0B1E3F;
            font:800 16px/28px -apple-system,sans-serif;text-align:center;vertical-align:middle;">V</span>
          <span style="font:800 16px/28px -apple-system,sans-serif;color:#fff;margin-left:10px;
            letter-spacing:1px;vertical-align:middle;">VĀ<span style="color:#C8A24B;">KU</span> · Planning &amp; Budgeting</span>
        </td></tr>
        <tr><td style="padding:22px;">
          <div style="font:600 11px/1 -apple-system,sans-serif;color:#0020C2;letter-spacing:0.2em;
            text-transform:uppercase;margin-bottom:8px;">{to_status.replace('_', ' ')}</div>
          <h2 style="margin:0 0 12px 0;font:800 20px/1.25 -apple-system,sans-serif;color:#0F172A;">
            {label} {verb}
          </h2>
          <p style="margin:0;font:13px/1.55 -apple-system,sans-serif;color:#475569;">
            <b>{by}</b> {verb} the <b>{label}</b> for POV {pov_str}. {cta}
          </p>{comment_html}
        </td></tr>
        <tr><td style="background:#F1F5F9;padding:14px 22px;font:11px/1.5 -apple-system,sans-serif;color:#64748B;">
          Vaku EPBCS · open the app → Planning &amp; Budgeting → Budgeted Financials → Approval Workflow
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""
        return subject, html

    @api.post("/epbcs/approvals/upload")
    async def upload_approval_file(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        data = await file.read()
        if len(data) > 5 * 1024 * 1024:
            raise HTTPException(400, "Attachment too large (max 5 MB)")
        fid = new_id()
        await db.epbcs_approval_files.insert_one({
            "id": fid, "tenant_id": _tid(user), "name": file.filename or "attachment",
            "content_type": file.content_type or "application/octet-stream",
            "data": base64.b64encode(data).decode(),
            "uploaded_by": user.get("email", ""), "at": _iso_now()})
        return {"id": fid, "name": file.filename or "attachment"}

    @api.get("/epbcs/approvals/file/{fid}")
    async def download_approval_file(fid: str, user: dict = Depends(get_current_user)):
        doc = await db.epbcs_approval_files.find_one({"id": fid, "tenant_id": _tid(user)})
        if not doc:
            raise HTTPException(404, "Attachment not found")
        return FastResponse(content=base64.b64decode(doc["data"]),
                            media_type=doc["content_type"],
                            headers={"Content-Disposition": f'attachment; filename="{doc["name"]}"'})

    # ---- Item-level comments (against a specific project/task/asset/account) ----
    @api.post("/epbcs/comments/list")
    async def list_item_comments(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        q = {"tenant_id": tid, "pov_key": _capex_pk(body.get("pov") or {})}
        if body.get("section"):
            q["section"] = body["section"]
        rows = await db.epbcs_item_comments.find(q, {"_id": 0}).sort("at", 1).to_list(1000)
        counts = {}
        for r in rows:
            counts[r["item_key"]] = counts.get(r["item_key"], 0) + 1
        return {"comments": rows, "counts": counts}

    @api.post("/epbcs/comments")
    async def add_item_comment(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        text = (body.get("text") or "").strip()
        attachments = [{"id": a.get("id", ""), "name": a.get("name", "")}
                       for a in (body.get("attachments") or []) if a.get("id")]
        if not text and not attachments:
            raise HTTPException(400, "A comment or attachment is required")
        item_key = (body.get("item_key") or "").strip()
        if not item_key:
            raise HTTPException(400, "item_key is required")
        doc = {"id": new_id(), "tenant_id": tid,
               "pov_key": _capex_pk(body.get("pov") or {}), "pov": body.get("pov") or {},
               "section": body.get("section", ""),
               "item_type": body.get("item_type", ""), "item_key": item_key,
               "item_label": body.get("item_label", ""),
               "text": text, "attachments": attachments,
               "by": user.get("email", ""), "at": _iso_now()}
        await db.epbcs_item_comments.insert_one(dict(doc))
        return doc

    @api.delete("/epbcs/comments/{cid}")
    async def delete_item_comment(cid: str, user: dict = Depends(get_current_user)):
        c = await db.epbcs_item_comments.find_one({"id": cid, "tenant_id": _tid(user)})
        if not c:
            raise HTTPException(404, "Comment not found")
        if c.get("by", "").lower() != (user.get("email") or "").lower() \
                and await _get_role(user) != "admin":
            raise HTTPException(403, "Only the author or an admin can delete a comment")
        await db.epbcs_item_comments.delete_one({"id": cid, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.post("/epbcs/approvals/action")
    async def approval_action(background_tasks: BackgroundTasks,
                              body: dict = Body(...),
                              user: dict = Depends(get_current_user)):
        section = body.get("section", "")
        action = body.get("action", "")
        if action == "submit":
            action = "promote"
        if action == "assign":
            action = "clarify"
        if section not in APPROVAL_SECTIONS:
            raise HTTPException(400, f"section must be one of {APPROVAL_SECTIONS}")
        role = await _get_role(user)
        tid = _tid(user)
        email = (user.get("email") or "").lower()
        pov = body.get("pov") or {}
        pk = _capex_pk(pov)
        doc = await db.epbcs_approvals.find_one({"tenant_id": tid, "pov_key": pk, "section": section})
        status = (doc or {}).get("status", "draft")
        if status == "rejected":  # legacy status maps to first pass
            status = "first_pass"
        current_owner = ((doc or {}).get("owner") or "").lower()
        clar_assignee = ((doc or {}).get("clarification_assignee") or "").lower()
        assign = await _assignment(tid, section, pov)
        is_admin = role == "admin"
        alt_owner = ((assign.get("alt_owner") or "").lower() if assign else "")
        is_assigned_owner = bool(assign) and email in {
            (assign.get("owner") or "").lower(), alt_owner} - {""}
        is_assigned_reviewer = bool(assign) and email == (assign.get("reviewer") or "").lower()
        is_owner = email == current_owner or is_assigned_owner

        attachments = [{"id": a.get("id", ""), "name": a.get("name", "")}
                       for a in (body.get("attachments") or []) if a.get("id")]
        entry = {"action": action, "from": status, "to": status,
                 "by": user.get("email", ""), "at": _iso_now(),
                 "comment": body.get("comment", ""),
                 "tag": (body.get("tag") or "").strip(),
                 "attachments": attachments}
        sets = {"tenant_id": tid, "pov_key": pk, "pov": pov, "section": section,
                "updated_at": _iso_now()}
        notify_action = None

        if action == "comment":
            if not (entry["comment"] or attachments):
                raise HTTPException(400, "A comment or attachment is required")
        elif action == "take_ownership":
            if status not in ("draft", "first_pass"):
                raise HTTPException(400, f"Cannot take ownership from status '{STATUS_TITLES.get(status, status)}'")
            if role == "viewer" and not (is_assigned_owner or is_assigned_reviewer):
                raise HTTPException(403, "Viewers cannot take ownership")
            if current_owner and current_owner != email and not is_admin:
                raise HTTPException(403, f"{current_owner} already owns this form — use Reassign instead")
            sets["owner"] = user.get("email", "")
            sets["status"] = entry["to"] = "first_pass"
        elif action == "clarify":
            if status not in ("first_pass", "awaiting_clarification"):
                raise HTTPException(400, f"Cannot assign for clarification from status '{STATUS_TITLES.get(status, status)}'")
            assignee = (body.get("assignee") or "").strip().lower()
            if not assignee:
                raise HTTPException(400, "assignee (email) is required")
            if not (is_admin or is_owner or (status == "awaiting_clarification" and email == clar_assignee)):
                raise HTTPException(403, "Only the current owner or an admin can assign for clarification")
            sets["status"] = entry["to"] = "awaiting_clarification"
            sets["clarification_assignee"] = assignee
            entry["comment"] = entry["comment"] or f"Assigned to {assignee} for clarification"
            notify_action = "clarify"
        elif action == "reassign":
            assignee = (body.get("assignee") or "").strip().lower()
            if not assignee:
                raise HTTPException(400, "assignee (email) is required")
            if status == "approved":
                raise HTTPException(400, "Cannot reassign an approved form — reopen it first")
            if not (is_admin or is_owner or is_assigned_reviewer or role == "reviewer"):
                raise HTTPException(403, "Only the current owner, assigned reviewer or an admin can reassign")
            sets["owner"] = assignee
            entry["comment"] = entry["comment"] or f"Ownership transferred to {assignee}"
        elif action == "promote":
            if status == "awaiting_clarification":
                if not (is_admin or is_owner or email == clar_assignee):
                    raise HTTPException(403, "Only the clarification assignee, owner or an admin can promote")
                sets["status"] = entry["to"] = "first_pass"
                sets["clarification_assignee"] = ""
            elif status == "first_pass":
                if assign and not (is_admin or is_owner):
                    raise HTTPException(403, f"Only the assigned owner ({assign.get('owner')}) can promote this form")
                if not assign and not (is_admin or role in ("preparer", "alt_preparer") or is_owner):
                    raise HTTPException(403, f"Role '{role}' cannot promote")
                sets["status"] = entry["to"] = "under_review"
                sets.setdefault("owner", user.get("email", ""))
                notify_action = "submit"
            else:
                msg = f"Cannot promote from status '{STATUS_TITLES.get(status, status)}'"
                if status == "draft":
                    msg += " — take ownership first"
                raise HTTPException(400, msg)
        elif action in ("approve", "reject"):
            if assign and not (is_admin or is_assigned_reviewer):
                raise HTTPException(403, f"Only the assigned reviewer ({assign.get('reviewer')}) can {action} this form")
            if not assign and not (is_admin or role == "reviewer"):
                raise HTTPException(403, f"Role '{role}' cannot {action}")
            if status != "under_review":
                raise HTTPException(400, f"Cannot {action} from status '{STATUS_TITLES.get(status, status)}'")
            sets["status"] = entry["to"] = "approved" if action == "approve" else "first_pass"
            notify_action = action
        elif action == "reopen":
            if not is_admin:
                raise HTTPException(403, "Only admins can reopen")
            if status != "approved":
                raise HTTPException(400, f"Cannot reopen from status '{STATUS_TITLES.get(status, status)}'")
            sets["status"] = entry["to"] = "first_pass"
        else:
            raise HTTPException(400, "action must be one of take_ownership, clarify, reassign, "
                                     "promote, approve, reject, reopen, comment")

        if "status" in sets:
            sets["due_date"] = await _due_date_for(tid, sets["status"], entry["at"])
            if sets["status"] not in SLA_STATUSES:
                sets["reminded_on"] = None
                sets["escalated_on"] = None

        await db.epbcs_approvals.update_one(
            {"tenant_id": tid, "pov_key": pk, "section": section},
            {"$set": sets, "$push": {"history": entry}}, upsert=True)

        notified = []
        if smtp_configured() and notify_action:
            comp = (user.get("company") or "").strip()
            if notify_action == "submit":
                recipients = ([assign["reviewer"]] if assign and assign.get("reviewer")
                              else await _epbcs_users_by_role(tid, comp, {"reviewer", "admin"}))
            elif notify_action == "clarify":
                recipients = [sets.get("clarification_assignee", "")]
            else:
                recipients = ([e for e in (assign.get("owner", ""), assign.get("alt_owner", "")) if e]
                              if assign else
                              await _epbcs_users_by_role(tid, comp, {"preparer", "alt_preparer"}))
                history = ((doc or {}).get("history") or []) + [entry]
                last_submit = next((h for h in reversed(history) if h["action"] in ("submit", "promote")), None)
                if last_submit and last_submit.get("by"):
                    recipients.append(last_submit["by"])
            recipients = sorted({r for r in recipients if r and r.lower() != email})
            subject, html = _render_approval_email(
                section, notify_action, sets.get("status", status), pov,
                user.get("email", ""), body.get("comment", ""))
            for r in recipients:
                background_tasks.add_task(send_email, r, subject, html)
            notified = recipients
        return {"ok": True, "status": sets.get("status", status),
                "owner": sets.get("owner", (doc or {}).get("owner", "")), "notified": notified}

    # ---- Dashboards ------------------------------------------------------------
    @api.post("/epbcs/dashboard")
    async def dashboard(body: dict = Body(...), user: dict = Depends(get_current_user)):
        perm = await _perm(user, "fin_dashboards")
        if perm == "none":
            raise HTTPException(403, "No access to dashboards")
        tid = _tid(user)
        pov = body.get("pov") or {}
        stmt = await _statement_data(tid, pov)
        cyc = await _cycle(tid)
        window = cyc["budget_months"]
        pk = _capex_pk(pov)
        capex_t = {}
        async for p in db.epbcs_projects.find({"tenant_id": tid, "pov_key": pk}):
            for t in p.get("tasks", []):
                for m, v in (t.get("allocations") or {}).items():
                    capex_t[m] = round(capex_t.get(m, 0) + v, 2)
        async for a in db.epbcs_assets.find({"tenant_id": tid, "pov_key": pk}):
            pm = (a.get("purchase_date") or "")[:7]
            if pm in window:
                capex_t[pm] = round(capex_t.get(pm, 0) +
                                    float(a.get("units", 0) or 0) * float(a.get("rate", 0) or 0), 2)
        headcount = await db.epbcs_employees.count_documents({"tenant_id": tid, "pov_key": pk})
        hires = await db.epbcs_new_hires.find({"tenant_id": tid, "pov_key": pk}).to_list(2000)
        new_heads = sum(float(h.get("headcounts", 0) or 0) for h in hires)
        secs = {s["key"]: s["total"] for s in stmt["sections"]}
        series = [{"month": m,
                   "revenue": secs["revenue"].get(m, 0),
                   "opex": secs["opex"].get(m, 0),
                   "workforce": secs["workforce"].get(m, 0),
                   "depreciation": secs["depreciation"].get(m, 0),
                   "capex": capex_t.get(m, 0),
                   "net_income": stmt["net_income"].get(m, 0)}
                  for m in window]
        return {
            "months": window, "series": series, "perm": perm,
            "kpis": {
                "revenue": round(sum(secs["revenue"].get(m, 0) for m in window), 2),
                "opex": round(sum(secs["opex"].get(m, 0) for m in window), 2),
                "workforce": round(sum(secs["workforce"].get(m, 0) for m in window), 2),
                "capex": round(sum(capex_t.values()), 2),
                "depreciation": round(sum(secs["depreciation"].get(m, 0) for m in window), 2),
                "net_income": round(sum(stmt["net_income"].get(m, 0) for m in window), 2),
                "headcount": headcount, "new_headcount": new_heads,
            },
        }

    @api.get("/epbcs/actuals/status")
    async def actuals_status(user: dict = Depends(get_current_user)):
        tid = _tid(user)
        rows = await db.epbcs_actuals.aggregate([
            {"$match": {"tenant_id": tid}},
            {"$group": {"_id": {"source": "$source", "entity": "$entity"},
                        "datapoints": {"$sum": 1},
                        "from_month": {"$min": "$month"},
                        "to_month": {"$max": "$month"},
                        "codes": {"$addToSet": "$code"}}},
            {"$sort": {"_id.entity": 1, "_id.source": 1}},
        ]).to_list(100)
        return [{"entity": r["_id"].get("entity", ""),
                 "source": r["_id"].get("source", "") or "demo",
                 "datapoints": r["datapoints"], "accounts": len(r["codes"]),
                 "from_month": r["from_month"], "to_month": r["to_month"]}
                for r in rows]

    @api.post("/epbcs/actuals/sync-tb")
    async def sync_actuals_from_tb(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """Load real actuals from EPM Trial Balances (Oracle connector pulls or
        manual/CSV uploads) into EPBCS actuals for the budget cycle's actual months.

        Sign convention by account type: Revenue/Liability/Equity = credit − debit,
        Expense/Asset = debit − credit. TB account segment must equal the EPBCS
        account code.
        """
        await _require_admin(user)
        tid = _tid(user)
        entity = (body.get("entity") or "").strip()
        if not entity:
            raise HTTPException(400, "entity required")
        cyc = await _cycle(tid)
        actual_months = [m for m in cyc["months"] if m <= cyc["actuals_through"]]
        q = {"tenant_id": tid, "period": {"$in": actual_months}}
        if body.get("ledger_id"):
            q["ledger_id"] = body["ledger_id"]
        headers = await db.epm_trial_balances.find(q).to_list(500)
        if not headers:
            return {"ok": False, "periods": [], "values_written": 0,
                    "accounts_matched": [], "unmatched_tb_accounts": [],
                    "message": ("No Trial Balances found for the actual months "
                                f"({actual_months[0]}..{actual_months[-1]}). Pull them first "
                                "under EPM → Trial Balance (Oracle connector or CSV upload).")}
        by_period = {}
        for h in headers:
            cur = by_period.get(h["period"])
            if not cur or h.get("uploaded_at", "") > cur.get("uploaded_at", ""):
                by_period[h["period"]] = h
        accounts = {a["code"]: a for a in await db.epbcs_dimensions.find(
            {"tenant_id": tid, "dim_type": "account"}).to_list(5000)}
        written, matched, unmatched = 0, set(), set()
        for period, h in by_period.items():
            sums = {}
            async for l in db.epm_trial_balance_lines.find({"tb_id": h["id"], "tenant_id": tid}):
                code = (l.get("account") or "").strip()
                if code not in accounts:
                    if code:
                        unmatched.add(code)
                    continue
                dr_cr = sums.setdefault(code, [0.0, 0.0])
                dr_cr[0] += float(l.get("debit", 0) or 0)
                dr_cr[1] += float(l.get("credit", 0) or 0)
            for code, (dr, cr) in sums.items():
                at = accounts[code].get("attrs", {}).get("account_type", "Expense")
                val = round(cr - dr, 2) if at in ("Revenue", "Liability", "Equity") else round(dr - cr, 2)
                await db.epbcs_actuals.update_one(
                    {"tenant_id": tid, "entity": entity, "code": code, "month": period},
                    {"$set": {"tenant_id": tid, "entity": entity, "code": code,
                              "month": period, "value": val, "source": "oracle_tb",
                              "tb_id": h["id"], "ledger_id": h.get("ledger_id", ""),
                              "synced_at": _iso_now(), "synced_by": user.get("email", "")}},
                    upsert=True)
                written += 1
                matched.add(code)
        return {"ok": True, "periods": sorted(by_period),
                "values_written": written, "accounts_matched": sorted(matched),
                "unmatched_tb_accounts": sorted(unmatched)[:50],
                "message": (f"Synced {written} datapoints across {len(by_period)} period(s) "
                            f"for {len(matched)} account(s).")}

    # ===== AI Assistant ======================================================
    from epbcs_ai import run_agent as _ai_run
    from routes import fin_reports as _fin_reports
    from fin_reports_catalog import SCHEDULE3_CATALOG as _S3_CATALOG, SUPPORTING_SCHEDULES as _S3_SCHEDULES, \
        line_index as _s3_line_index

    _MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

    def _ai_pov(args: dict) -> dict:
        pov = args.get("pov") or {}
        return {k: str(pov.get(k) or "").strip() for k in POV_KEYS}

    async def _ai_dim_codes(tid: str) -> dict:
        out = {}
        async for d in db.epbcs_dimensions.find({"tenant_id": tid}, {"dim_type": 1, "code": 1}):
            out.setdefault(d["dim_type"], set()).add(d["code"])
        return out

    def _ai_pov_error(pov: dict, codes: dict, keys) -> str:
        for k in keys:
            valid = codes.get(k, set())
            if pov.get(k) not in valid:
                opts = ", ".join(sorted(valid)[:20])
                return (f"Unknown {k.replace('_', ' ')} '{pov.get(k)}'. "
                        f"Valid options: {opts or 'none configured'}")
        return ""

    def _compact_rows(rows: list, months: list) -> list:
        out = []
        for r in rows[:120]:
            vals = {m: v for m, v in (r.get("values") or {}).items() if v}
            out.append({"code": r["code"], "name": r["name"], "row_type": r.get("row_type", "account"),
                        "method": r.get("method", "manual"),
                        "total": round(sum(vals.values()), 2), "values": vals})
        return out

    async def _ai_validate_budget(tid: str, args: dict) -> tuple[dict, str]:
        form = str(args.get("form") or "")
        if form not in GRID_FORMS and form not in CUSTOM_GRID_FORMS:
            raise HTTPException(400, f"form must be one of {list(GRID_FORMS) + list(CUSTOM_GRID_FORMS)}")
        pov = _ai_pov(args)
        codes = await _ai_dim_codes(tid)
        for k in POV_KEYS:
            if pov[k] not in codes.get(k, set()):
                raise HTTPException(400, f"Unknown {k.replace('_', ' ')} '{pov[k]}'")
        account = str(args.get("account") or "")
        if not account:
            raise HTTPException(400, "account (row code) is required")
        acct_name = account
        if form in GRID_FORMS:
            acct = await db.epbcs_dimensions.find_one(
                {"tenant_id": tid, "dim_type": "account", "code": account})
            if not acct:
                raise HTTPException(400, f"Unknown account '{account}'")
            acct_name = acct["name"]
            if form.endswith("_driver") and acct.get("attrs", {}).get("driver_formula"):
                raise HTTPException(
                    400, f"'{account}' is calculated from its Driver Formula "
                         f"({acct['attrs']['driver_formula']}) — it cannot be set manually")
        cyc = await _cycle(tid)
        plannable = {m for m in cyc["months"] if m > cyc["actuals_through"]}
        values = {}
        for m, v in (args.get("values") or {}).items():
            if not _MONTH_RE.match(str(m)) or m not in plannable:
                raise HTTPException(400, f"Month '{m}' is not open for input")
            try:
                fv = float(v)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Value '{v}' in {m} is not a number")
            if fv < 0:
                raise HTTPException(400, f"Value in {m} must be a positive number")
            values[m] = fv
        if not values:
            raise HTTPException(400, "values must contain at least one month")
        clean = {"form": form, "pov": pov, "account": account, "values": values,
                 "reason": str(args.get("reason") or "")}
        vals_txt = "; ".join(f"{m}: {v:,.0f}" for m, v in sorted(values.items())[:6])
        more = f" (+{len(values) - 6} more)" if len(values) > 6 else ""
        summary = (f"Set {len(values)} month(s) on {account} — {acct_name} in {form} "
                   f"[{pov['entity']}/{pov['division']}/{pov['line_of_business']}/{pov['department']} "
                   f"{pov['version']}]: {vals_txt}{more}")
        return clean, summary

    async def _ai_validate_master(tid: str, args: dict) -> tuple[dict, str]:
        dim_type, code = str(args.get("dim_type") or ""), str(args.get("code") or "")
        d = await db.epbcs_dimensions.find_one({"tenant_id": tid, "dim_type": dim_type, "code": code})
        if not d:
            raise HTTPException(400, f"No existing {dim_type} member with code '{code}'")
        name = str(args.get("name") or "").strip()
        attrs = args.get("attrs") or {}
        if not name and not attrs:
            raise HTTPException(400, "Provide a new name and/or attrs to change")
        clean = {"dim_type": dim_type, "code": code, "name": name, "attrs": attrs,
                 "reason": str(args.get("reason") or "")}
        parts = []
        if name and name != d["name"]:
            parts.append(f"name '{d['name']}' → '{name}'")
        for k, v in attrs.items():
            parts.append(f"{k}: '{(d.get('attrs') or {}).get(k, '')}' → '{v}'")
        summary = f"Update {dim_type} {code}: " + ("; ".join(parts) or "no visible change")
        return clean, summary

    _CYCLE_KEYS = ("budget_start", "budget_end", "actuals_through",
                   "current_year", "budget_year", "base_currency")

    async def _ai_validate_cycle(tid: str, args: dict) -> tuple[dict, str]:
        changes = {k: str(v).strip() for k, v in (args.get("changes") or {}).items()
                   if k in _CYCLE_KEYS and str(v).strip()}
        if not changes:
            raise HTTPException(400, f"changes must include at least one of {list(_CYCLE_KEYS)}")
        for k in ("budget_start", "budget_end", "actuals_through"):
            if k in changes and not _MONTH_RE.match(changes[k]):
                raise HTTPException(400, f"{k} must be in YYYY-MM format")
        s = await db.epbcs_settings.find_one({"tenant_id": tid}) or {}
        summary = "Update budget cycle: " + "; ".join(
            f"{k} '{s.get(k, '')}' → '{v}'" for k, v in changes.items())
        return {"changes": changes, "reason": str(args.get("reason") or "")}, summary

    _CAPEX_POV_KEYS = ("entity", "line_of_business", "department", "version")

    async def _ai_capex_pov(tid: str, args: dict) -> dict:
        pov = args.get("pov") or {}
        missing = [k for k in _CAPEX_POV_KEYS if not str(pov.get(k) or "").strip()]
        if missing:
            raise HTTPException(400, f"POV fields missing: {', '.join(missing)} — "
                                     "ask the user for these selections")
        codes = await _ai_dim_codes(tid)
        clean = {k: str(pov[k]).strip() for k in _CAPEX_POV_KEYS}
        for k in _CAPEX_POV_KEYS:
            if clean[k] not in codes.get(k, set()):
                raise HTTPException(400, f"Unknown {k} '{clean[k]}'")
        return clean

    async def _ai_validate_master_create(tid: str, args: dict) -> tuple[dict, str]:
        dim_type = str(args.get("dim_type") or "")
        if dim_type not in DIM_TYPES:
            raise HTTPException(400, f"dim_type must be one of {DIM_TYPES}")
        code = str(args.get("code") or "").strip()
        name = str(args.get("name") or "").strip()
        if not code:
            raise HTTPException(400, "Code is mandatory")
        if not name:
            raise HTTPException(400, "Name is mandatory")
        if await db.epbcs_dimensions.find_one({"tenant_id": tid, "dim_type": dim_type, "code": code}):
            raise HTTPException(400, f"A {dim_type} member with code '{code}' already exists — "
                                     "member codes must be unique")
        attrs = dict(args.get("attrs") or {})
        _validate_dim_attrs(dim_type, attrs)
        clean = {"dim_type": dim_type, "code": code, "name": name, "attrs": attrs,
                 "reason": str(args.get("reason") or "")}
        attr_txt = ("; " + ", ".join(f"{k}={v}" for k, v in attrs.items())) if attrs else ""
        return clean, f"Create new {dim_type} member {code} — {name}{attr_txt}"

    async def _ai_validate_project_create(tid: str, args: dict) -> tuple[dict, str]:
        pov = await _ai_capex_pov(tid, args)
        codes = await _ai_dim_codes(tid)
        name = str(args.get("project_name") or "").strip()
        div = str(args.get("division") or "").strip()
        if not name:
            raise HTTPException(400, "Project Name is mandatory")
        if div not in codes.get("division", set()):
            raise HTTPException(400, f"Unknown division '{div}'")
        tasks = []
        for i, t in enumerate(args.get("tasks") or [], 1):
            for k, lbl in (("task_name", "Task Name"), ("start_date", "Start Date"),
                           ("end_date", "End Date"), ("asset_category", "Asset Category"),
                           ("currency", "Currency"), ("spread_method", "Spread Method")):
                if not str(t.get(k) or "").strip():
                    raise HTTPException(400, f"Task {i}: {lbl} is mandatory")
            if t["currency"] not in codes.get("currency", set()):
                raise HTTPException(400, f"Task {i}: unknown currency '{t['currency']}'")
            await _combo_check(tid, div, t["asset_category"])
            if t.get("spread_method", "even") == "even" and float(t.get("total_budget", 0) or 0) <= 0:
                raise HTTPException(400, f"Task {i}: Total Budget is mandatory for even spread")
            tasks.append({k: t.get(k) for k in ("task_name", "start_date", "end_date",
                                                "asset_category", "currency", "spread_method",
                                                "total_budget", "supplier", "allocations")
                          if t.get(k) is not None})
        if not tasks:
            raise HTTPException(400, "At least one task is required — a project's budget lives in its tasks")
        total = sum(float(t.get("total_budget", 0) or 0) for t in tasks)
        clean = {"pov": pov, "project_name": name, "division": div,
                 "description": str(args.get("description") or ""), "tasks": tasks,
                 "reason": str(args.get("reason") or "")}
        summary = (f"Create WBS project '{name}' in division {div} "
                   f"[{pov['entity']}/{pov['line_of_business']}/{pov['department']} {pov['version']}] "
                   f"with {len(tasks)} task(s), total budget {total:,.0f} "
                   f"({'; '.join(t['task_name'] for t in tasks)})")
        return clean, summary

    async def _ai_validate_asset_create(tid: str, args: dict) -> tuple[dict, str]:
        pov = await _ai_capex_pov(tid, args)
        codes = await _ai_dim_codes(tid)
        for k, lbl in (("division", "Division"), ("purchase_date", "Purchase Date"),
                       ("asset_category", "Asset Category"), ("currency", "Currency"),
                       ("capitalization_start", "Capitalization Start")):
            if not str(args.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        div = str(args["division"]).strip()
        if div not in codes.get("division", set()):
            raise HTTPException(400, f"Unknown division '{div}'")
        if args["currency"] not in codes.get("currency", set()):
            raise HTTPException(400, f"Unknown currency '{args['currency']}'")
        await _combo_check(tid, div, args["asset_category"])
        try:
            units = float(args.get("units", 0) or 0)
            rate = float(args.get("rate", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Units and Rate must be valid numbers")
        if units <= 0 or units != int(units):
            raise HTTPException(400, "Units is mandatory and must be a positive whole number")
        if rate <= 0:
            raise HTTPException(400, "Rate is mandatory and must be a positive number")
        clean = {"pov": pov, "division": div,
                 "purchase_date": str(args["purchase_date"]),
                 "asset_category": str(args["asset_category"]),
                 "currency": str(args["currency"]),
                 "capitalization_start": str(args["capitalization_start"]),
                 "units": int(units), "rate": rate,
                 "description": str(args.get("description") or ""),
                 "supplier": str(args.get("supplier") or ""),
                 "salvage_value": float(args.get("salvage_value", 0) or 0),
                 "reason": str(args.get("reason") or "")}
        summary = (f"Create asset purchase in division {div} "
                   f"[{pov['entity']}/{pov['line_of_business']}/{pov['department']} {pov['version']}]: "
                   f"{int(units)} × {rate:,.0f} {args['currency']} of {args['asset_category']} "
                   f"(cost {units * rate:,.0f}), purchased {args['purchase_date']}, "
                   f"capitalizing from {args['capitalization_start']}")
        return clean, summary

    async def _ai_validate_hosp_update(tid: str, args: dict) -> tuple[dict, str]:
        form = str(args.get("form") or "")
        if form not in HOSP_FORMS:
            raise HTTPException(400, f"form must be one of {list(HOSP_FORMS)}")
        pov = {k: str((args.get("pov") or {}).get(k) or "").strip() for k in HOSP_POV_KEYS}
        codes = await _ai_dim_codes(tid)
        for k in HOSP_POV_KEYS:
            if pov[k] not in codes.get(k, set()):
                raise HTTPException(400, f"Unknown {k.replace('_', ' ')} '{pov[k]}'")
        code, month = str(args.get("code") or ""), str(args.get("month") or "")
        row = next((r for r in HOSP_ROW_DEFS if r["code"] == code), None)
        if not row or row["kind"] == "derived":
            raise HTTPException(400, f"Invalid or non-editable row code '{code}'")
        yrs = await _hosp_years(tid)
        if not is_hosp_manual(row, month, yrs):
            raise HTTPException(400, f"{month} is auto-calculated for this row and cannot be edited")
        try:
            value = float(args.get("value", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "value must be a number")
        if value < 0:
            raise HTTPException(400, "value must be a positive number")
        clean = {"form": form, "pov": pov, "code": code, "month": month, "value": value,
                 "reason": str(args.get("reason") or "")}
        summary = (f"Set Hospitality {form} row '{row['label']}' for {month} = {value:,.2f} "
                   f"[{pov['entity']}/{pov['line_of_business']}/{pov['department']} {pov['version']}]")
        return clean, summary

    async def _ai_validate_bom(tid: str, args: dict) -> tuple[dict, str]:
        entity = str(args.get("entity") or "").strip()
        fg = str(args.get("finished_good") or "").strip()
        rm = str(args.get("raw_material") or "").strip()
        if not (entity and fg and rm):
            raise HTTPException(400, "entity, finished_good and raw_material are required")
        fg_codes = {d["code"] for d in await _products_by_type(tid, "FG")}
        rm_codes = {d["code"] for d in await _products_by_type(tid, "RM")}
        if fg not in fg_codes:
            raise HTTPException(400, f"'{fg}' is not a Product master member with Type = FG")
        if rm not in rm_codes:
            raise HTTPException(400, f"'{rm}' is not a Product master member with Type = RM")
        try:
            qty = float(args.get("qty", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "qty must be a valid number")
        if qty <= 0:
            raise HTTPException(400, "qty must be greater than zero")
        clean = {"entity": entity, "finished_good": fg, "raw_material": rm, "qty": qty,
                 "reason": str(args.get("reason") or "")}
        return clean, f"Add BOM line: {qty:g} unit(s) of {rm} per {fg} in entity {entity}"

    async def _ai_validate_transport_expense(tid: str, args: dict) -> tuple[dict, str]:
        name = str(args.get("expense_name") or "").strip()
        acct = str(args.get("account_code") or "").strip()
        if not name or not acct:
            raise HTTPException(400, "expense_name and account_code are required")
        clean = {"expense_name": name, "account_code": acct,
                 "fuel_type": str(args.get("fuel_type") or "").strip(),
                 "reason": str(args.get("reason") or "")}
        fuel_txt = f" (fuel type: {clean['fuel_type']})" if clean["fuel_type"] else ""
        return clean, f"Create Transportation Expense '{name}' mapped to account {acct}{fuel_txt}"

    async def _ai_validate_vehicle(tid: str, args: dict) -> tuple[dict, str]:
        name = str(args.get("name") or "").strip()
        fuel_type = str(args.get("fuel_type") or "").strip()
        if not name or not fuel_type:
            raise HTTPException(400, "name and fuel_type are required")
        clean = {"name": name, "fuel_type": fuel_type, "reason": str(args.get("reason") or "")}
        return clean, f"Add vehicle '{name}' (fuel type: {fuel_type})"

    async def _ai_validate_contract(tid: str, args: dict) -> tuple[dict, str]:
        form = str(args.get("form") or "")
        if form not in CONTRACT_FORMS:
            raise HTTPException(400, f"form must be one of {list(CONTRACT_FORMS)}")
        pov = _ai_pov(args)
        codes = await _ai_dim_codes(tid)
        for k in POV_KEYS:
            if pov[k] not in codes.get(k, set()):
                raise HTTPException(400, f"Unknown {k.replace('_', ' ')} '{pov[k]}'")
        pov["account"] = str(args.get("account") or "").strip()
        division = str(args.get("division") or "").strip()
        contract_number = str(args.get("contract_number") or "").strip()
        for k, lbl, v in (("division", "Division", division), ("contract_number", "Contract Number", contract_number),
                          ("start_date", "Contract Start Date", args.get("start_date")),
                          ("end_date", "End Date", args.get("end_date")),
                          ("currency", "Currency", args.get("currency"))):
            if not str(v or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        if division not in codes.get("division", set()):
            opts = ", ".join(sorted(codes.get("division", set()))[:20])
            raise HTTPException(400, f"Unknown Division '{division}'. Valid options: {opts or 'none configured'}")
        method = args.get("method", "manual")
        if method not in ("manual", "calculated"):
            raise HTTPException(400, "method must be 'manual' or 'calculated'")
        if method == "manual" and float(args.get("contract_value", 0) or 0) <= 0 and not args.get("allocations"):
            raise HTTPException(400, "contract_value (for even spread) or allocations (for manual "
                                     "spread) is required for a manual-method contract")
        clean = {"form": form, "pov": pov, "division": division,
                 "contract_number": contract_number,
                 "description": str(args.get("description") or ""),
                 "supplier": str(args.get("supplier") or ""),
                 "start_date": str(args["start_date"]), "end_date": str(args["end_date"]),
                 "currency": str(args["currency"]), "method": method,
                 "spread_method": args.get("spread_method", "even"),
                 "contract_value": args.get("contract_value", 0),
                 "allocations": args.get("allocations") or {},
                 "baseline": args.get("baseline", "prior_month"),
                 "increment_pct": args.get("increment_pct", 0),
                 "reason": str(args.get("reason") or "")}
        summary = (f"Create {form.replace('_', ' ')} contract "
                   f"[{pov['entity']}/{pov['division']}/{pov['line_of_business']}/{pov['department']} "
                   f"{pov['version']}] {clean['start_date']} to {clean['end_date']}, method={method}")
        return clean, summary

    async def _ai_validate_employee(tid: str, args: dict) -> tuple[dict, str]:
        pov = await _ai_capex_pov(tid, args)
        codes = await _ai_dim_codes(tid)
        code = str(args.get("employee_code") or "").strip()
        if not code:
            raise HTTPException(400, "employee_code is mandatory")
        for k, lbl in (("employee_name", "Employee Name"), ("division", "Division"),
                       ("position", "Position"), ("grade", "Grade"),
                       ("employee_category", "Employee Category")):
            if not str(args.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        if str(args["division"]) not in codes.get("division", set()):
            raise HTTPException(400, f"Unknown division '{args['division']}'")
        if str(args["grade"]) not in codes.get("grade", set()):
            raise HTTPException(400, f"Unknown grade '{args['grade']}'")
        dup = await db.epbcs_employees.find_one({"tenant_id": tid, "employee_code": code}, {"_id": 0})
        if dup:
            dp = dup.get("pov") or {}
            raise HTTPException(
                400, f"Employee code '{code}' already exists for {dup.get('employee_name', '')} in POV "
                     f"[{dp.get('entity', '')}/{dp.get('line_of_business', '')}/{dp.get('department', '')} "
                     f"{dp.get('version', '')}] — use a different employee_code.")
        clean = {"pov": pov, "employee_code": code, "employee_name": str(args["employee_name"]),
                 "division": str(args["division"]), "position": str(args["position"]),
                 "grade": str(args["grade"]), "employee_category": str(args["employee_category"]),
                 "monthly": args.get("monthly") or {}, "reason": str(args.get("reason") or "")}
        summary = (f"Create employee {code} — {clean['employee_name']} (Grade {clean['grade']}, "
                   f"{clean['position']}) in division {clean['division']} "
                   f"[{pov['entity']}/{pov['line_of_business']}/{pov['department']} {pov['version']}]")
        return clean, summary

    async def _ai_validate_increment(tid: str, args: dict) -> tuple[dict, str]:
        code = str(args.get("employee_code") or "").strip()
        if not code:
            raise HTTPException(400, "employee_code is mandatory")
        emp = await db.epbcs_employees.find_one({"tenant_id": tid, "employee_code": code})
        if not emp:
            raise HTTPException(400, f"Unknown employee_code '{code}'")
        try:
            inc = float(args.get("increment_pct", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "increment_pct must be a valid number")
        eff = str(args.get("effective_from") or "").strip()
        if inc and not eff:
            raise HTTPException(400, "effective_from is required when increment_pct is set")
        clean = {"id": emp["id"], "increment_pct": inc, "effective_from": eff,
                 "comments": str(args.get("comments") or ""), "reason": str(args.get("reason") or "")}
        return clean, f"Set {inc:g}% increment for employee {code} effective {eff or 'N/A'}"

    async def _ai_validate_attrition(tid: str, args: dict) -> tuple[dict, str]:
        code = str(args.get("employee_code") or "").strip()
        if not code:
            raise HTTPException(400, "employee_code is mandatory")
        emp = await db.epbcs_employees.find_one({"tenant_id": tid, "employee_code": code})
        if not emp:
            raise HTTPException(400, f"Unknown employee_code '{code}'")
        serving = bool(args.get("serving_notice"))
        lwd = str(args.get("last_working_date") or "").strip() if serving else ""
        if serving and not lwd:
            raise HTTPException(400, "last_working_date is required when serving_notice is true")
        clean = {"id": emp["id"], "serving_notice": serving, "last_working_date": lwd,
                 "comments": str(args.get("comments") or ""), "reason": str(args.get("reason") or "")}
        summary = (f"Mark employee {code} as serving notice, last working date {lwd}" if serving
                   else f"Clear attrition/notice status for employee {code}")
        return clean, summary

    async def _ai_validate_new_hire(tid: str, args: dict) -> tuple[dict, str]:
        pov = await _ai_capex_pov(tid, args)
        codes = await _ai_dim_codes(tid)
        for k, lbl in (("grade", "Grade"), ("start_date", "Start Date"),
                       ("nationality_type", "Nationality Type"), ("employee_category", "Employee Category")):
            if not str(args.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        if str(args["grade"]) not in codes.get("grade", set()):
            raise HTTPException(400, f"Unknown grade '{args['grade']}'")
        try:
            hc = float(args.get("headcounts", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "headcounts must be a valid number")
        if hc <= 0 or hc != int(hc):
            raise HTTPException(400, "headcounts must be a positive whole number")
        clean = {"pov": pov, "grade": str(args["grade"]), "start_date": str(args["start_date"]),
                 "nationality_type": str(args["nationality_type"]),
                 "employee_category": str(args["employee_category"]), "headcounts": int(hc),
                 "reason": str(args.get("reason") or "")}
        summary = (f"Create New Hire request: {int(hc)} headcount(s), Grade {clean['grade']}, "
                   f"starting {clean['start_date']} "
                   f"[{pov['entity']}/{pov['line_of_business']}/{pov['department']} {pov['version']}]")
        return clean, summary

    async def _ai_validate_pay_scale(tid: str, args: dict) -> tuple[dict, str]:
        pov = await _ai_capex_pov(tid, args)
        year = str(args.get("year") or "").strip()
        if not year:
            raise HTTPException(400, "year is mandatory")
        codes = await _ai_dim_codes(tid)
        code = str(args.get("code") or "").strip()
        cat = str(args.get("employee_category") or "").strip()
        if not code or not cat:
            raise HTTPException(400, "code (Grade) and employee_category are mandatory")
        if code not in codes.get("grade", set()):
            raise HTTPException(400, f"Unknown grade '{code}'")
        rates = {a: float(v or 0) for a, v in (args.get("rates") or {}).items()}
        clean = {"pov": {**pov, "year": year}, "code": code, "employee_category": cat,
                 "rates": rates, "reason": str(args.get("reason") or "")}
        summary = (f"Set pay scale for Grade {code} ({cat}), year {year} "
                   f"[{pov['entity']}/{pov['line_of_business']}/{pov['department']} {pov['version']}]")
        return clean, summary

    async def _ai_validate_valid_combo(tid: str, args: dict) -> tuple[dict, str]:
        codes = await _ai_dim_codes(tid)
        division = str(args.get("division") or "").strip()
        asset_category = str(args.get("asset_category") or "").strip()
        if not division or not asset_category:
            raise HTTPException(400, "division and asset_category are mandatory")
        if division not in codes.get("division", set()):
            opts = ", ".join(sorted(codes.get("division", set()))[:20])
            raise HTTPException(400, f"Unknown Division '{division}'. Valid options: {opts or 'none configured'}")
        if asset_category not in codes.get("asset_category", set()):
            opts = ", ".join(sorted(codes.get("asset_category", set()))[:20])
            raise HTTPException(
                400, f"Unknown Asset Category '{asset_category}'. Valid options: {opts or 'none configured'}")
        valid = args.get("valid", True)
        clean = {"division": division, "asset_category": asset_category, "valid": bool(valid),
                 "reason": str(args.get("reason") or "")}
        action = "Allow" if valid else "Remove"
        return clean, f"{action} the combination Division {division} x Asset Category {asset_category} for CapEx"

    async def _ai_validate_schedule3_mapping(tid: str, args: dict) -> tuple[dict, str]:
        format_type = str(args.get("format_type") or "standard").strip()
        if format_type not in _S3_CATALOG:
            raise HTTPException(400, "format_type must be 'standard' or 'banking'")
        account_code = str(args.get("account_code") or "").strip()
        line_key = str(args.get("line_key") or "").strip()
        if not account_code:
            raise HTTPException(400, "account_code is mandatory")
        idx = _s3_line_index(format_type, "balance_sheet")
        idx.update(_s3_line_index(format_type, "profit_loss"))
        info = idx.get(line_key)
        if not info:
            opts = ", ".join(sorted(idx)[:30])
            raise HTTPException(400, f"Unknown line_key '{line_key}'. Valid options: {opts}")
        sub_category = str(args.get("sub_category") or "").strip()
        account_name = str(args.get("account_name") or "").strip()
        if not account_name:
            line = await db.epm_trial_balance_lines.find_one(
                {"tenant_id": tid, "account": account_code, "description": {"$nin": ["", None]}})
            if line:
                account_name = (line.get("description") or "").strip()
        clean = {"format_type": format_type, "account_code": account_code,
                 "account_name": account_name,
                 "sub_category": sub_category, "line_key": line_key,
                 "reason": str(args.get("reason") or "")}
        summary = f"Map account {account_code} to '{info['label']}' ({format_type} Schedule III)"
        if sub_category:
            summary += f", sub-category '{sub_category}'"
        return clean, summary

    async def _ai_tool(tid: str, user: dict, name: str, args: dict, proposals: list) -> dict:
        pov = _ai_pov(args)
        if name == "get_context":
            cyc = await _cycle(tid)
            dims = {}
            async for d in db.epbcs_dimensions.find(
                    {"tenant_id": tid},
                    {"_id": 0, "dim_type": 1, "code": 1, "name": 1, "attrs": 1, "parent_code": 1}):
                dims.setdefault(d["dim_type"], []).append(
                    {"code": d["code"], "name": d["name"],
                     **({"parent_code": d["parent_code"]} if d.get("parent_code") else {}),
                     **({"attrs": d["attrs"]} if d.get("attrs") else {})})
            return {"cycle": cyc, "settings": await get_settings(user=user),
                    "dimensions": dims, "grid_forms": list(GRID_FORMS),
                    "custom_grid_forms": list(CUSTOM_GRID_FORMS), "hosp_forms": list(HOSP_FORMS),
                    "contract_forms": list(CONTRACT_FORMS), "your_role": await _get_role(user)}
        if name == "get_budget_grid":
            form = str(args.get("form") or "")
            custom_fns = {"revenue_product": _compute_product_grid, "opex_material": _compute_material_grid,
                         "opex_fuel": _compute_fuel_grid, "opex_fleet": _compute_fleet_grid}
            if form not in GRID_FORMS and form not in custom_fns:
                return {"error": f"form must be one of {list(GRID_FORMS) + list(custom_fns)}"}
            codes = await _ai_dim_codes(tid)
            pov_err = _ai_pov_error(pov, codes, POV_KEYS)
            if pov_err:
                return {"error": pov_err}
            if form in custom_fns:
                grid = await custom_fns[form](tid, pov)
                return {"months": grid["months"], "actuals_through": grid["actuals_through"],
                        "rows": _compact_rows(grid["rows"], grid["months"])}
            grid = await _compute_grid(tid, form, pov)
            return {"months": grid["months"], "actuals_through": grid["actuals_through"],
                    "rows": _compact_rows(grid["rows"], grid["months"])}
        if name == "get_hospitality_grid":
            form = str(args.get("form") or "revenue_hosp_form1")
            if form not in HOSP_FORMS:
                return {"error": f"form must be one of {list(HOSP_FORMS)}"}
            hpov = {k: str((args.get("pov") or {}).get(k) or "").strip() for k in HOSP_POV_KEYS}
            codes = await _ai_dim_codes(tid)
            pov_err = _ai_pov_error(hpov, codes, HOSP_POV_KEYS)
            if pov_err:
                return {"error": pov_err}
            grid = await _compute_hosp_grid(tid, form, hpov)
            return {"months": grid["months"], "scenario_by_month": grid["scenario_by_month"],
                    "py_year": grid["py_year"], "cy_year": grid["cy_year"], "by_year": grid["by_year"],
                    "groups": grid["groups"]}
        if name == "get_driver_setup":
            return await driver_setup(user=user)
        if name == "list_bom_master":
            return await list_bom(body={"entity": str(args.get("entity") or "")}, user=user)
        if name == "list_transport_setup":
            expenses = await list_transport_expenses(user=user)
            vehicles = await list_vehicles_setup(user=user)
            return {"expenses": expenses["expenses"], "expense_accounts": expenses["accounts"],
                    "vehicles": vehicles["vehicles"], "fuel_types": vehicles["fuel_types"]}
        if name == "get_pay_scales":
            p = args.get("pov") or {}
            spov = {k: str(p.get(k) or "").strip() for k in _CAPEX_POV_KEYS}
            codes = await _ai_dim_codes(tid)
            pov_err = _ai_pov_error(spov, codes, _CAPEX_POV_KEYS)
            if pov_err:
                return {"error": pov_err}
            if not str(p.get("year") or "").strip():
                return {"error": "year is required, e.g. the current budget cycle's year from get_context"}
            rows = await list_pay_scales(entity=spov["entity"], line_of_business=spov["line_of_business"],
                                         department=spov["department"], version=spov["version"],
                                         year=str(p.get("year") or ""), user=user)
            return {"pay_scales": rows}
        if name == "list_contracts":
            form = str(args.get("form") or "")
            if form not in CONTRACT_FORMS:
                return {"error": f"form must be one of {list(CONTRACT_FORMS)}"}
            codes = await _ai_dim_codes(tid)
            pov_err = _ai_pov_error(pov, codes, POV_KEYS)
            if pov_err:
                return {"error": pov_err}
            rows = await db.epbcs_contracts.find(
                {"tenant_id": tid, "form": form, "pov_key": _pov_key(pov)}, {"_id": 0}).to_list(300)
            return {"contracts": rows}
        if name == "list_capex":
            raw = args.get("pov") or {}
            q = {"tenant_id": tid}
            for k in _CAPEX_POV_KEYS:
                v = str(raw.get(k) or "").strip()
                if v:
                    q[f"pov.{k}"] = v
            projects = await db.epbcs_projects.find(q, {"_id": 0}).to_list(200)
            assets = await db.epbcs_assets.find(q, {"_id": 0}).to_list(300)
            return {"projects": projects, "assets": assets,
                    "note": "Filtered by the POV fields provided; each item carries its full pov. "
                            "If results span several POVs, tell the user which POV each belongs to."}
        if name == "get_capex_summary":
            pov = await _ai_capex_pov(tid, args)
            data = await _capex_review_data(tid, _capex_pk(pov))
            rows = []
            for r in data["rows"][:100]:
                rows.append({"source": r["source"], "code": r["code"], "name": r["name"],
                             "division": r["division"], "asset_category": r["asset_category"],
                             "total_cost": r["total_cost"],
                             "capex": {m: v for m, v in r["capex"].items() if v},
                             "depreciation": {m: round(v, 2) for m, v in r["depreciation"].items() if v}})
            return {"pov": pov,
                    "total_budgeted_capex": round(sum(r["total_cost"] for r in rows), 2),
                    "total_depreciation": round(sum(sum(r["depreciation"].values()) for r in rows), 2),
                    "rows": rows}
        if name == "list_valid_combos":
            combos = await db.epbcs_valid_combos.find({"tenant_id": tid}, {"_id": 0}).to_list(500)
            return {"valid_combinations": combos}
        if name == "list_workforce":
            wpov = await _ai_capex_pov(tid, args)
            emp_resp = await list_employees(body={"form": "wf_existing", "pov": wpov}, user=user)
            hire_resp = await list_new_hires(body={"pov": wpov}, user=user)
            return {"employees": emp_resp["employees"], "salary_accounts": emp_resp["salary_accounts"],
                    "forecast_months": emp_resp["forecast_months"], "budget_year_months": emp_resp["budget_year_months"],
                    "new_hires": hire_resp["hires"]}
        if name == "list_approvals":
            return await list_approvals(body={"pov": pov}, user=user)
        if name == "get_dashboard":
            return await dashboard(body={"pov": pov}, user=user)
        if name == "get_role_matrix":
            saved = await db.epbcs_role_matrix.find_one({"tenant_id": tid})
            assigned = await db.epbcs_user_roles.find({"tenant_id": tid}, {"_id": 0}).to_list(300)
            return {"matrix": (saved or {}).get("matrix") or _default_matrix(),
                    "user_roles": assigned}
        if name == "list_schedule3_trial_balances":
            tbs = await db.epm_trial_balances.find({"tenant_id": tid}, {"_id": 0}).sort("period", -1).to_list(200)
            return {"trial_balances": [{"id": t["id"], "ledger_name": t.get("ledger_name", ""),
                                        "period": t.get("period", ""), "currency": t.get("currency", ""),
                                        "balanced": t.get("balanced", False)} for t in tbs]}
        if name == "get_schedule3_catalog":
            format_type = str(args.get("format_type") or "standard").strip()
            if format_type not in _S3_CATALOG:
                return {"error": "format_type must be 'standard' or 'banking'"}
            idx = _s3_line_index(format_type, "balance_sheet")
            idx.update(_s3_line_index(format_type, "profit_loss"))
            return {"format_type": format_type,
                    "lines": [{"line_key": k, "label": v["label"], "section": v["section_label"],
                               "side": v["side"]} for k, v in idx.items()]}
        if name == "list_schedule3_mapping":
            format_type = str(args.get("format_type") or "standard").strip()
            if format_type not in _S3_CATALOG:
                return {"error": "format_type must be 'standard' or 'banking'"}
            rows = await db.fin_schedule3_mapping.find(
                {"tenant_id": tid, "format_type": format_type}, {"_id": 0}
            ).sort("account_code", 1).to_list(2000)
            return {"mappings": rows}
        if name == "get_schedule3_unmapped":
            format_type = str(args.get("format_type") or "standard").strip()
            tb_id = str(args.get("tb_id") or "").strip()
            if format_type not in _S3_CATALOG:
                return {"error": "format_type must be 'standard' or 'banking'"}
            if not tb_id:
                return {"error": "tb_id is required — call list_schedule3_trial_balances first"}
            tb = await db.epm_trial_balances.find_one({"id": tb_id, "tenant_id": tid})
            if not tb:
                return {"error": "Trial balance not found"}
            codes = [c for c in await db.epm_trial_balance_lines.distinct(
                "account", {"tb_id": tb_id, "tenant_id": tid}) if c]
            mapped_all = set(await db.fin_schedule3_mapping.distinct(
                "account_code", {"tenant_id": tid, "format_type": format_type}))
            return {"unmapped": sorted(c for c in codes if c not in mapped_all),
                    "total_accounts": len(codes),
                    "mapped_count": len([c for c in codes if c in mapped_all])}
        if name == "get_schedule3_balance_sheet":
            format_type = str(args.get("format_type") or "standard").strip()
            tb_id = str(args.get("tb_id") or "").strip()
            if format_type not in _S3_CATALOG:
                return {"error": "format_type must be 'standard' or 'banking'"}
            if not tb_id:
                return {"error": "tb_id is required — call list_schedule3_trial_balances first"}
            tb = await db.epm_trial_balances.find_one({"id": tb_id, "tenant_id": tid}, {"_id": 0})
            if not tb:
                return {"error": "Trial balance not found"}
            data = await _fin_reports.build_statement(db, tid, format_type, "balance_sheet", [tb_id])
            data["tb"] = {"period": tb.get("period", ""), "ledger_name": tb.get("ledger_name", ""),
                          "currency": tb.get("currency", "")}
            return data
        if name == "get_schedule3_profit_loss":
            format_type = str(args.get("format_type") or "standard").strip()
            tb_ids = args.get("tb_ids") or []
            if format_type not in _S3_CATALOG:
                return {"error": "format_type must be 'standard' or 'banking'"}
            if not tb_ids:
                return {"error": "tb_ids (a list) is required — call list_schedule3_trial_balances first"}
            tbs = await db.epm_trial_balances.find(
                {"id": {"$in": tb_ids}, "tenant_id": tid}, {"_id": 0}).sort("period", 1).to_list(500)
            if not tbs:
                return {"error": "No matching trial balances found"}
            data = await _fin_reports.build_statement(db, tid, format_type, "profit_loss",
                                                       [t["id"] for t in tbs])
            data["periods"] = [t.get("period", "") for t in tbs]
            return data
        if name == "list_schedule3_schedules":
            format_type = str(args.get("format_type") or "standard").strip()
            if format_type not in _S3_CATALOG:
                return {"error": "format_type must be 'standard' or 'banking'"}
            return {"schedules": [{"key": k, "label": v["label"], "line_keys": v["line_keys"].get(format_type, [])}
                                  for k, v in _S3_SCHEDULES.items()]}
        if name == "get_schedule3_schedule_detail":
            format_type = str(args.get("format_type") or "standard").strip()
            schedule_key = str(args.get("schedule_key") or "").strip()
            closing_tb_id = str(args.get("closing_tb_id") or "").strip()
            opening_tb_id = str(args.get("opening_tb_id") or "").strip()
            if format_type not in _S3_CATALOG:
                return {"error": "format_type must be 'standard' or 'banking'"}
            if schedule_key not in _S3_SCHEDULES:
                return {"error": f"schedule_key must be one of {list(_S3_SCHEDULES)}"}
            if not closing_tb_id:
                return {"error": "closing_tb_id is required — call list_schedule3_trial_balances first"}
            if opening_tb_id and opening_tb_id == closing_tb_id:
                return {"error": "Opening and Closing Trial Balance must be different periods"}
            closing_tb = await db.epm_trial_balances.find_one({"id": closing_tb_id, "tenant_id": tid}, {"_id": 0})
            if not closing_tb:
                return {"error": "Closing Trial Balance not found"}
            if opening_tb_id and not await db.epm_trial_balances.find_one(
                    {"id": opening_tb_id, "tenant_id": tid}, {"_id": 0}):
                return {"error": "Opening Trial Balance not found"}
            data = await _fin_reports.build_schedule_detail(
                db, tid, schedule_key, format_type, closing_tb_id, opening_tb_id)
            data["closing_period"] = closing_tb.get("period", "")
            return data
        if name in ("propose_budget_update", "propose_master_create", "propose_master_update",
                    "propose_project_create", "propose_asset_create", "propose_cycle_update",
                    "propose_hospitality_update", "propose_bom_line", "propose_transport_expense",
                    "propose_vehicle", "propose_contract", "propose_employee",
                    "propose_employee_increment", "propose_employee_attrition",
                    "propose_new_hire", "propose_pay_scale", "propose_valid_combo",
                    "propose_schedule3_mapping"):
            kind = name.replace("propose_", "")
            validate = {"budget_update": _ai_validate_budget,
                        "master_create": _ai_validate_master_create,
                        "master_update": _ai_validate_master,
                        "project_create": _ai_validate_project_create,
                        "asset_create": _ai_validate_asset_create,
                        "cycle_update": _ai_validate_cycle,
                        "hospitality_update": _ai_validate_hosp_update,
                        "bom_line": _ai_validate_bom,
                        "transport_expense": _ai_validate_transport_expense,
                        "vehicle": _ai_validate_vehicle,
                        "contract": _ai_validate_contract,
                        "employee": _ai_validate_employee,
                        "employee_increment": _ai_validate_increment,
                        "employee_attrition": _ai_validate_attrition,
                        "new_hire": _ai_validate_new_hire,
                        "pay_scale": _ai_validate_pay_scale,
                        "valid_combo": _ai_validate_valid_combo,
                        "schedule3_mapping": _ai_validate_schedule3_mapping}[kind]
            clean, summary = await validate(tid, args)
            doc = {"id": new_id(), "tenant_id": tid, "user_email": user.get("email", ""),
                   "kind": kind, "args": clean, "summary": summary, "reason": clean.get("reason", ""),
                   "status": "pending", "created_at": _iso_now()}
            await db.epbcs_ai_proposals.insert_one(dict(doc))
            doc.pop("_id", None)
            proposals.append(doc)
            return {"proposal_id": doc["id"], "status": "pending", "summary": summary,
                    "note": "Proposal card shown to the user — awaiting their confirmation."}
        return {"error": f"Unknown tool '{name}'"}

    @api.post("/epbcs/ai/chat")
    async def ai_chat(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if not emergent_key:
            raise HTTPException(500, "AI assistant is not configured (missing LLM key)")
        message = (body.get("message") or "").strip()
        if not message:
            raise HTTPException(400, "message required")
        sid = (body.get("session_id") or "").strip() or new_id()
        lang = (body.get("lang") or "en").strip().lower()
        tid = _tid(user)
        history = await db.epbcs_ai_messages.find(
            {"tenant_id": tid, "session_id": sid}, {"_id": 0}).sort("at", 1).to_list(50)
        proposals: list = []

        async def _exec(name, targs):
            return await _ai_tool(tid, user, name, targs, proposals)

        from qwen_llm import resolve_qwen_config
        out = await _ai_run(emergent_key, history, message, _exec, lang=lang,
                            qwen=await resolve_qwen_config(db))
        engine = out.get("engine", "")
        if lang == "ar" and out.get("reply"):
            from watsonx_llm import allam_arabic_polish
            ar = await allam_arabic_polish(db, message, out["reply"])
            if ar:
                out["reply"], engine = ar, "allam"
        await db.epbcs_ai_messages.insert_many([
            {"tenant_id": tid, "session_id": sid, "role": "user", "text": message,
             "by": user.get("email", ""), "at": _iso_now()},
            {"tenant_id": tid, "session_id": sid, "role": "assistant", "text": out["reply"],
             "engine": engine,
             "proposal_ids": [p["id"] for p in proposals], "at": _iso_now()}])
        return {"session_id": sid, "reply": out["reply"], "engine": engine,
                "proposals": [{k: p[k] for k in ("id", "kind", "summary", "reason", "status")}
                              for p in proposals]}

    @api.get("/epbcs/ai/history")
    async def ai_history(session_id: str = "", user: dict = Depends(get_current_user)):
        tid = _tid(user)
        msgs = await db.epbcs_ai_messages.find(
            {"tenant_id": tid, "session_id": session_id}, {"_id": 0}).sort("at", 1).to_list(200)
        pids = [pid for m in msgs for pid in m.get("proposal_ids", [])]
        pmap = {}
        if pids:
            async for p in db.epbcs_ai_proposals.find(
                    {"tenant_id": tid, "id": {"$in": pids}}, {"_id": 0}):
                pmap[p["id"]] = {k: p[k] for k in ("id", "kind", "summary", "reason", "status")}
        for m in msgs:
            m["proposals"] = [pmap[pid] for pid in m.pop("proposal_ids", []) if pid in pmap]
        return {"messages": msgs}

    @api.post("/epbcs/ai/confirm")
    async def ai_confirm(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        p = await db.epbcs_ai_proposals.find_one({"tenant_id": tid, "id": body.get("proposal_id", "")})
        if not p:
            raise HTTPException(404, "Proposal not found")
        if p["status"] != "pending":
            raise HTTPException(400, f"Proposal is already {p['status']}")
        a = p["args"]
        if p["kind"] == "budget_update":
            existing = await db.epbcs_budget_lines.find_one(
                {"tenant_id": tid, "form": a["form"], "pov_key": _pov_key(a["pov"]),
                 "code": a["account"]}) or {}
            merged = {**(existing.get("values") or {}), **a["values"]}
            await save_budget_line(body={"form": a["form"], "pov": a["pov"], "code": a["account"],
                                         "method": "manual",
                                         "values": merged}, user=user)
        elif p["kind"] == "master_create":
            if await db.epbcs_dimensions.find_one(
                    {"tenant_id": tid, "dim_type": a["dim_type"], "code": a["code"]}):
                raise HTTPException(400, f"A {a['dim_type']} member with code '{a['code']}' "
                                         "was created in the meantime — codes must be unique")
            await upsert_dimension(body={"dim_type": a["dim_type"], "code": a["code"],
                                         "name": a["name"], "parent_code": "",
                                         "attrs": a.get("attrs") or {}}, user=user)
        elif p["kind"] == "master_update":
            d = await db.epbcs_dimensions.find_one(
                {"tenant_id": tid, "dim_type": a["dim_type"], "code": a["code"]})
            if not d:
                raise HTTPException(400, f"Member {a['code']} no longer exists")
            await upsert_dimension(body={"id": d["id"], "dim_type": a["dim_type"], "code": a["code"],
                                         "name": a["name"] or d["name"],
                                         "parent_code": d.get("parent_code", ""),
                                         "attrs": {**(d.get("attrs") or {}), **(a.get("attrs") or {})}},
                                   user=user)
        elif p["kind"] == "project_create":
            proj = await upsert_project(body={"pov": a["pov"], "project_name": a["project_name"],
                                              "division": a["division"],
                                              "description": a.get("description", "")}, user=user)
            for t in a.get("tasks") or []:
                await upsert_task(pid=proj["id"], body=t, user=user)
        elif p["kind"] == "asset_create":
            await upsert_asset(body={"pov": a["pov"], **{k: v for k, v in a.items()
                                                         if k not in ("pov", "reason")}}, user=user)
        elif p["kind"] == "cycle_update":
            s = await get_settings(user=user)
            await save_settings(body={**{k: s.get(k) for k in _CYCLE_KEYS}, **a["changes"]}, user=user)
        elif p["kind"] == "hospitality_update":
            await save_hospitality_line(body={"form": a["form"], "pov": a["pov"], "code": a["code"],
                                              "month": a["month"], "value": a["value"]}, user=user)
        elif p["kind"] == "bom_line":
            await upsert_bom(body={"entity": a["entity"], "finished_good": a["finished_good"],
                                   "raw_material": a["raw_material"], "qty": a["qty"]}, user=user)
        elif p["kind"] == "transport_expense":
            await upsert_transport_expense(body={"expense_name": a["expense_name"],
                                                 "account_code": a["account_code"],
                                                 "fuel_type": a.get("fuel_type", "")}, user=user)
        elif p["kind"] == "vehicle":
            await upsert_vehicle(body={"name": a["name"], "fuel_type": a["fuel_type"]}, user=user)
        elif p["kind"] == "contract":
            await upsert_contract(body={k: v for k, v in a.items() if k != "reason"}, user=user)
        elif p["kind"] == "employee":
            await upsert_employee(body={k: v for k, v in a.items() if k != "reason"}, user=user)
        elif p["kind"] == "employee_increment":
            await upsert_increment(body={"id": a["id"], "increment_pct": a["increment_pct"],
                                         "effective_from": a["effective_from"],
                                         "comments": a.get("comments", "")}, user=user)
        elif p["kind"] == "employee_attrition":
            await upsert_attrition(body={"id": a["id"], "serving_notice": a["serving_notice"],
                                         "last_working_date": a["last_working_date"],
                                         "comments": a.get("comments", "")}, user=user)
        elif p["kind"] == "new_hire":
            await upsert_new_hire(body={k: v for k, v in a.items() if k != "reason"}, user=user)
        elif p["kind"] == "pay_scale":
            await upsert_pay_scale(body={k: v for k, v in a.items() if k != "reason"}, user=user)
        elif p["kind"] == "valid_combo":
            await toggle_combo(body={"division": a["division"], "asset_category": a["asset_category"],
                                     "valid": a["valid"]}, user=user)
        elif p["kind"] == "schedule3_mapping":
            await _fin_reports.require_admin(db, user)
            await _fin_reports.upsert_mapping_row(
                db, tid, user.get("email", ""), new_id,
                format_type=a["format_type"], account_code=a["account_code"],
                account_name=a.get("account_name", ""), sub_category=a.get("sub_category", ""),
                line_key=a["line_key"])
        else:
            raise HTTPException(400, "Unknown proposal kind")
        await db.epbcs_ai_proposals.update_one(
            {"id": p["id"]}, {"$set": {"status": "applied", "applied_at": _iso_now(),
                                       "applied_by": user.get("email", "")}})
        return {"ok": True, "status": "applied"}

    @api.post("/epbcs/ai/dismiss")
    async def ai_dismiss(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        r = await db.epbcs_ai_proposals.update_one(
            {"tenant_id": tid, "id": body.get("proposal_id", ""), "status": "pending"},
            {"$set": {"status": "dismissed", "dismissed_at": _iso_now()}})
        if not r.matched_count:
            raise HTTPException(404, "Pending proposal not found")
        return {"ok": True, "status": "dismissed"}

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
            body_set = {k: v for k, v in doc.items() if k != "id"}
            res = await db.epbcs_dimensions.update_one(
                {"tenant_id": tid, "dim_type": doc["dim_type"], "code": doc["code"]},
                {"$set": body_set, "$setOnInsert": {"id": doc["id"]}}, upsert=True)
            if res.upserted_id:
                created += 1
        for entity, fg, rm, qty in (
                ("E100", "FG_BREAD", "RM_SUGAR", 0.3), ("E100", "FG_BREAD", "RM_COFFEE", 0.1),
                ("E100", "FG_BREAD", "RM_SPARES", 0.05)):
            await db.epbcs_bom_master.update_one(
                {"tenant_id": tid, "entity": entity, "finished_good": fg, "raw_material": rm},
                {"$set": {"qty": qty, "updated_at": _iso_now(), "updated_by": user.get("email", "")},
                 "$setOnInsert": {"id": new_id(), "tenant_id": tid, "entity": entity,
                                  "finished_good": fg, "raw_material": rm}},
                upsert=True)
        for code, name, fuel in (("VEH001", "Delivery Truck 1", "diesel"),
                                 ("VEH002", "Delivery Truck 2", "diesel"),
                                 ("VEH003", "Sales Car 1", "petrol")):
            await db.epbcs_vehicles.update_one(
                {"tenant_id": tid, "code": code},
                {"$set": {"name": name, "fuel_type": fuel, "updated_at": _iso_now(),
                          "updated_by": user.get("email", "")},
                 "$setOnInsert": {"id": new_id(), "tenant_id": tid, "code": code}},
                upsert=True)
        for name, fuel, acct in (("Diesel Expense", "diesel", "520001"), ("Petrol Expense", "petrol", "520002")):
            await db.epbcs_transport_expenses.update_one(
                {"tenant_id": tid, "expense_name": name},
                {"$set": {"fuel_type": fuel, "account_code": acct, "updated_at": _iso_now(),
                          "updated_by": user.get("email", "")},
                 "$setOnInsert": {"id": new_id(), "tenant_id": tid, "expense_name": name}},
                upsert=True)
        for name, acct in (("Inspection Fee", "530001"), ("Renewal Fee", "530002"),
                          ("Maintenance Expense", "530003"), ("GPS & Other Charges", "530004")):
            await db.epbcs_transport_expenses.update_one(
                {"tenant_id": tid, "expense_name": name},
                {"$set": {"fuel_type": "", "account_code": acct, "updated_at": _iso_now(),
                          "updated_by": user.get("email", "")},
                 "$setOnInsert": {"id": new_id(), "tenant_id": tid, "expense_name": name}},
                upsert=True)
        return {"ok": True, "created": created, "total": len(DEMO_DIMENSIONS)}

    return _epbcs_sla_tick_impl

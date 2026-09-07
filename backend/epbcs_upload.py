"""EPBCS Phase E/V2 — Excel template generation + upload parsing (masters & budget data).

Masters workbooks use ONE SHEET PER DIMENSION with only that dimension's fields.
"""
import io

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

_HDR_FILL = PatternFill("solid", fgColor="0B1E3F")
_HDR_FONT = Font(bold=True, color="FFFFFF", size=10)

BUDGET_COLS = ["Form", "Entity", "Division", "Line of Business", "Department", "Currency", "Version", "Account"]

# dim_type -> (sheet name, {column label: attr key})
DIM_SHEETS = {
    "entity":         ("Entities",         {"Base Currency": "base_currency"}),
    "division":       ("Divisions",        {}),
    "line_of_business": ("Lines of Business", {}),
    "department":     ("Departments",      {}),
    "account":        ("Accounts",         {"Account Type": "account_type",
                                            "Budget Method": "budget_method",
                                            "Driver Formula": "driver_formula"}),
    "currency":       ("Currencies",       {"Symbol": "symbol"}),
    "scenario":       ("Scenarios",        {}),
    "version":        ("Versions",         {}),
    "driver":         ("Drivers",          {"Unit": "unit", "Formula Hint": "formula_hint"}),
    "asset_category": ("Asset Categories", {"Useful Life Months": "useful_life_months",
                                            "Deprn Expense Account": "depreciation_expense_account",
                                            "Asset Cost Account": "asset_cost_account",
                                            "Accum Deprn Account": "accum_deprn_account",
                                            "CIP Cost Account": "cip_cost_account"}),
    "grade":          ("Grades",           {}),
    "position":       ("Positions",        {}),
    "product":        ("Products",         {"Type": "type", "Account Mapping": "account_mapping",
                                            "Unit": "unit"}),
}
SHEET_TO_DIM = {name.lower(): dt for dt, (name, _) in DIM_SHEETS.items()}

_SAMPLES = {
    "entity":         ["E900", "New Entity", "USD"],
    "division":       ["D90", "New Division"],
    "line_of_business": ["LOB9", "New Line of Business"],
    "department":     ["DEPT9", "New Department"],
    "account":        ["49999", "New Revenue Account", "Revenue", "other", ""],
    "currency":       ["GBP", "Pound Sterling", "£"],
    "scenario":       ["SC9", "New Scenario"],
    "version":        ["V9", "New Version"],
    "driver":         ["DRV99", "New Driver", "count", ""],
    "asset_category": ["VEH", "Vehicles", 60, "70100", "15100", "15900", "15500"],
    "grade":          ["G9", "New Grade"],
    "position":       ["P9", "New Position"],
    "product":        ["PROD99", "New Product", "FG", "49999", "units"],
}


def _header(ws, cols):
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=1, column=i, value=c)
        cell.fill, cell.font = _HDR_FILL, _HDR_FONT
        ws.column_dimensions[cell.column_letter].width = max(14, len(c) + 3)


def _dim_cols(dim_type: str) -> list[str]:
    return ["Code", "Name"] + list(DIM_SHEETS[dim_type][1].keys())


def build_masters_template() -> Workbook:
    """One sheet per dimension with only that dimension's fields + a sample row."""
    wb = Workbook()
    wb.remove(wb.active)
    for dt, (sheet, _) in DIM_SHEETS.items():
        ws = wb.create_sheet(sheet)
        _header(ws, _dim_cols(dt))
        for c, v in enumerate(_SAMPLES.get(dt, []), 1):
            ws.cell(row=2, column=c, value=v)
    return wb


def build_masters_export(dims: list[dict]) -> Workbook:
    """Current masters pre-filled, one sheet per dimension (offline edit + re-upload)."""
    wb = Workbook()
    wb.remove(wb.active)
    by_type = {}
    for d in dims:
        by_type.setdefault(d.get("dim_type", ""), []).append(d)
    for dt, (sheet, attr_map) in DIM_SHEETS.items():
        ws = wb.create_sheet(sheet)
        _header(ws, _dim_cols(dt))
        for r, d in enumerate(by_type.get(dt, []), 2):
            ws.cell(row=r, column=1, value=d.get("code", ""))
            ws.cell(row=r, column=2, value=d.get("name", ""))
            attrs = d.get("attrs") or {}
            for c, key in enumerate(attr_map.values(), 3):
                if attrs.get(key) not in (None, ""):
                    ws.cell(row=r, column=c, value=attrs[key])
    return wb


def _cell(row, idx):
    v = row[idx] if idx < len(row) else None
    return "" if v is None else str(v).strip()


def parse_masters(data: bytes) -> list[dict]:
    """Reads every recognised dimension sheet.
    Yields {row: 'Sheet!N', dim_type, code, name, parent_code, attrs} per data row."""
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        dt = SHEET_TO_DIM.get(ws.title.strip().lower())
        if not dt:
            continue
        attr_map = DIM_SHEETS[dt][1]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        hdr = [str(h or "").strip() for h in rows[0]]
        idx = {h: i for i, h in enumerate(hdr)}
        for n, row in enumerate(rows[1:], 2):
            if not any(str(v or "").strip() for v in row):
                continue
            attrs = {}
            for col, key in attr_map.items():
                if col in idx:
                    v = _cell(row, idx[col])
                    if v:
                        attrs[key] = v
            if "useful_life_months" in attrs:
                try:
                    attrs["useful_life_months"] = int(float(attrs["useful_life_months"]))
                except ValueError:
                    pass
            out.append({"row": f"{ws.title}!{n}", "dim_type": dt,
                        "code": _cell(row, idx.get("Code", 0)),
                        "name": _cell(row, idx.get("Name", 1)),
                        "parent_code": "", "attrs": attrs})
    order = {"currency": 0, "division": 1, "entity": 2, "line_of_business": 3, "department": 4}
    out.sort(key=lambda r: order.get(r["dim_type"], 9))
    return out


def build_budget_template(months: list[str], forms: list[str],
                          prefill: list[dict] | None = None) -> Workbook:
    """prefill rows: {form, entity, division, line_of_business, department, currency, version, account}."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Budget Data"
    _header(ws, BUDGET_COLS + months)
    if prefill:
        for r, p in enumerate(prefill, 2):
            for c, k in enumerate(("form", "entity", "division", "line_of_business", "department",
                                   "currency", "version", "account"), 1):
                ws.cell(row=r, column=c, value=p.get(k, ""))
    else:
        ws.cell(row=2, column=1, value=forms[0] if forms else "revenue_other")
    ws2 = wb.create_sheet("Valid Forms")
    ws2.cell(row=1, column=1, value="Form codes").font = Font(bold=True)
    for i, f in enumerate(forms, 2):
        ws2.cell(row=i, column=1, value=f)
    return wb


CAPEX_WBS_COLS = ["Entity", "Line of Business", "Department", "Version", "Division",
                  "Project Name", "Project Code (blank = auto)",
                  "Task Name", "Description", "Supplier", "Start Date (YYYY-MM-DD)",
                  "End Date (YYYY-MM-DD)", "Asset Category", "Currency",
                  "Spread Method (even/manual)", "Total Budget"]


def build_capex_wbs_template(months: list[str]) -> Workbook:
    """One row per Task. Repeat Project Name/Code to add several tasks to one project."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Projects & Tasks"
    _header(ws, CAPEX_WBS_COLS + months)
    ws2 = wb.create_sheet("Instructions")
    cell = ws2.cell(row=1, column=1, value=(
        "One row per Task. Repeat the same Project Name/Code across rows to add multiple "
        "tasks to the same project. Leave Project Code blank to auto-generate a new project "
        "on its first row. Spread Method 'even' spreads Total Budget evenly across the task's "
        "Start-End Date; 'manual' requires the monthly value columns to be filled for months "
        "within the task period (their sum becomes the Total Budget)."))
    cell.font = Font(italic=True)
    ws2.column_dimensions["A"].width = 100
    sample = ["E100", "LOB01", "DEPT01", "V1", "D30", "New Fibre Rollout", "",
              "Trenching Phase 1", "Civil works", "Acme Contractors",
              "2027-01-01", "2027-06-30", "NETW", "AED", "even", 600000]
    ws3 = ws2
    ws3.cell(row=3, column=1, value="Example row (for reference only — copy into the Projects & Tasks sheet, do not upload this sheet):").font = Font(bold=True)
    for c, v in enumerate(sample, 1):
        ws3.cell(row=4, column=c, value=v)
    return wb


def parse_capex_wbs(data: bytes) -> list[dict]:
    """Returns one dict per Task row: {row, pov, division, project_name, project_code, ...}."""
    ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    hdr = [str(h or "").strip() for h in rows[0]]
    idx = {h: i for i, h in enumerate(hdr)}
    month_cols = [(h, i) for i, h in enumerate(hdr) if len(h) == 7 and h[4] == "-" and h[:4].isdigit()]
    out = []
    for n, row in enumerate(rows[1:], 2):
        if not any(str(v or "").strip() for v in row):
            continue
        allocations = {}
        for m, i in month_cols:
            raw = row[i] if i < len(row) else None
            if raw is None or str(raw).strip() == "":
                continue
            allocations[m] = raw
        out.append({
            "row": n,
            "pov": {k: _cell(row, idx.get(lbl, -1)) for k, lbl in
                    (("entity", "Entity"), ("line_of_business", "Line of Business"),
                     ("department", "Department"), ("version", "Version"))},
            "division": _cell(row, idx.get("Division", -1)),
            "project_name": _cell(row, idx.get("Project Name", -1)),
            "project_code": _cell(row, idx.get("Project Code (blank = auto)", -1)),
            "task_name": _cell(row, idx.get("Task Name", -1)),
            "description": _cell(row, idx.get("Description", -1)),
            "supplier": _cell(row, idx.get("Supplier", -1)),
            "start_date": _cell(row, idx.get("Start Date (YYYY-MM-DD)", -1)),
            "end_date": _cell(row, idx.get("End Date (YYYY-MM-DD)", -1)),
            "asset_category": _cell(row, idx.get("Asset Category", -1)),
            "currency": _cell(row, idx.get("Currency", -1)),
            "spread_method": (_cell(row, idx.get("Spread Method (even/manual)", -1)) or "even").lower(),
            "total_budget": _cell(row, idx.get("Total Budget", -1)),
            "allocations": allocations,
        })
    return out


def parse_budget(data: bytes) -> tuple[list[dict], list[str]]:
    """Returns (rows, month_columns). Row = {row, form, pov, code, values}."""
    ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return [], []
    hdr = [str(h or "").strip() for h in rows[0]]
    idx = {h: i for i, h in enumerate(hdr)}
    month_cols = [(h, i) for i, h in enumerate(hdr)
                  if len(h) == 7 and h[4] == "-" and h[:4].isdigit()]
    out = []
    for n, row in enumerate(rows[1:], 2):
        if not any(str(v or "").strip() for v in row):
            continue
        values = {}
        for m, i in month_cols:
            raw = row[i] if i < len(row) else None
            if raw is None or str(raw).strip() == "":
                continue
            values[m] = raw
        if not values:
            continue
        out.append({
            "row": n,
            "form": _cell(row, idx.get("Form", 0)),
            "pov": {k: _cell(row, idx.get(lbl, -1)) for k, lbl in
                    (("entity", "Entity"), ("division", "Division"),
                     ("line_of_business", "Line of Business"), ("department", "Department"),
                     ("currency", "Currency"), ("version", "Version"))},
            "code": _cell(row, idx.get("Account", 7)),
            "values": values,
        })
    return out, [m for m, _ in month_cols]

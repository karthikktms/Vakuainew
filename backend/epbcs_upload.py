"""EPBCS Phase E — Excel template generation + upload parsing (masters & budget data)."""
import io

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

_HDR_FILL = PatternFill("solid", fgColor="0B1E3F")
_HDR_FONT = Font(bold=True, color="FFFFFF", size=10)

MASTERS_COLS = ["Dim Type", "Code", "Name", "Parent Code", "Base Currency", "Account Type",
                "Budget Method", "Useful Life Months", "Deprn Expense Account", "Symbol",
                "Scenario Type", "Version Type", "Driver Formula", "Asset Cost Account",
                "Accum Deprn Account", "CIP Cost Account", "Unit", "Formula Hint"]
BUDGET_COLS = ["Form", "Entity", "Division", "Cost Centre", "Currency", "Scenario", "Version", "Account"]

ATTR_MAP = {
    "entity": {"Base Currency": "base_currency"},
    "account": {"Account Type": "account_type", "Budget Method": "budget_method",
                "Driver Formula": "driver_formula"},
    "asset_category": {"Useful Life Months": "useful_life_months",
                       "Deprn Expense Account": "depreciation_expense_account",
                       "Asset Cost Account": "asset_cost_account",
                       "Accum Deprn Account": "accum_deprn_account",
                       "CIP Cost Account": "cip_cost_account"},
    "currency": {"Symbol": "symbol"},
    "scenario": {"Scenario Type": "scenario_type"},
    "version": {"Version Type": "version_type"},
    "driver": {"Unit": "unit", "Formula Hint": "formula_hint"},
}


def _header(ws, cols):
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=1, column=i, value=c)
        cell.fill, cell.font = _HDR_FILL, _HDR_FONT
        ws.column_dimensions[cell.column_letter].width = max(14, len(c) + 3)


def build_masters_template() -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Masters"
    _header(ws, MASTERS_COLS)
    samples = [
        ["currency", "USD", "US Dollar", "", "", "", "", "", "", "$", "", ""],
        ["entity", "E900", "New Entity", "", "USD", "", "", "", "", "", "", ""],
        ["division", "D90", "New Division", "", "", "", "", "", "", "", "", ""],
        ["cost_centre", "CC900", "New Cost Centre", "D90", "", "", "", "", "", "", "", ""],
        ["account", "49999", "New Revenue Account", "", "", "Revenue", "other", "", "", "", "", ""],
        ["asset_category", "VEH", "Vehicles", "", "", "", "", 60, "70100", "", "", ""],
    ]
    for r, row in enumerate(samples, 2):
        for c, v in enumerate(row, 1):
            ws.cell(row=r, column=c, value=v)
    return wb


def build_masters_export(dims: list[dict]) -> Workbook:
    """Current masters pre-filled in the upload template format (offline edit + re-upload)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Masters"
    _header(ws, MASTERS_COLS)
    inv = {dt: {v: k for k, v in m.items()} for dt, m in ATTR_MAP.items()}
    col_idx = {c: i for i, c in enumerate(MASTERS_COLS, 1)}
    for r, d in enumerate(dims, 2):
        ws.cell(row=r, column=1, value=d.get("dim_type", ""))
        ws.cell(row=r, column=2, value=d.get("code", ""))
        ws.cell(row=r, column=3, value=d.get("name", ""))
        ws.cell(row=r, column=4, value=d.get("parent_code", ""))
        for k, v in (d.get("attrs") or {}).items():
            col = inv.get(d.get("dim_type", ""), {}).get(k)
            if col:
                ws.cell(row=r, column=col_idx[col], value=v)
    return wb


def build_budget_template(months: list[str], forms: list[str]) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Budget Data"
    _header(ws, BUDGET_COLS + months)
    ws.cell(row=2, column=1, value=forms[0] if forms else "revenue_other")
    ws2 = wb.create_sheet("Valid Forms")
    ws2.cell(row=1, column=1, value="Form codes").font = Font(bold=True)
    for i, f in enumerate(forms, 2):
        ws2.cell(row=i, column=1, value=f)
    return wb


def _cell(row, idx):
    v = row[idx] if idx < len(row) else None
    return "" if v is None else str(v).strip()


def parse_masters(data: bytes) -> list[dict]:
    """Yield {row, dim_type, code, name, parent_code, attrs} per data row."""
    ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    hdr = [str(h or "").strip() for h in rows[0]]
    idx = {h: i for i, h in enumerate(hdr)}
    out = []
    for n, row in enumerate(rows[1:], 2):
        dim_type = _cell(row, idx.get("Dim Type", 0)).lower()
        if not dim_type and not any(str(v or "").strip() for v in row):
            continue
        attrs = {}
        for col, key in ATTR_MAP.get(dim_type, {}).items():
            if col in idx:
                v = _cell(row, idx[col])
                if v:
                    attrs[key] = v
        if "useful_life_months" in attrs:
            try:
                attrs["useful_life_months"] = int(float(attrs["useful_life_months"]))
            except ValueError:
                pass
        out.append({"row": n, "dim_type": dim_type,
                    "code": _cell(row, idx.get("Code", 1)),
                    "name": _cell(row, idx.get("Name", 2)),
                    "parent_code": _cell(row, idx.get("Parent Code", 3)),
                    "attrs": attrs})
    order = {"currency": 0, "division": 1, "entity": 2, "cost_centre": 3}
    out.sort(key=lambda r: (order.get(r["dim_type"], 9), r["row"]))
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
        out.append({
            "row": n,
            "form": _cell(row, idx.get("Form", 0)),
            "pov": {k: _cell(row, idx.get(lbl, -1)) for k, lbl in
                    (("entity", "Entity"), ("division", "Division"), ("cost_centre", "Cost Centre"),
                     ("currency", "Currency"), ("scenario", "Scenario"), ("version", "Version"))},
            "code": _cell(row, idx.get("Account", 7)),
            "values": values,
        })
    return out, [m for m, _ in month_cols]

"""EPBCS Excel exports (openpyxl) — Income Statement, Balance Sheet, CapEx Review."""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = "0B1E3F"
GOLD = "C8A24B"
GREY = "F1F5F9"

_thin = Side(style="thin", color="D9E2EC")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
H_FONT = Font(bold=True, color="FFFFFF", size=10)
H_FILL = PatternFill("solid", fgColor=NAVY)
SEC_FONT = Font(bold=True, color=NAVY, size=10)
TOT_FILL = PatternFill("solid", fgColor=GREY)
NUM_FMT = "#,##0.00"


def _fmt_month(m: str) -> str:
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{names[int(m[5:7]) - 1]}-{m[2:4]}"


def _title_block(ws, title: str, pov: dict, n_cols: int):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=min(n_cols, 12))
    c = ws.cell(row=1, column=1, value=title)
    c.font = Font(bold=True, size=14, color=NAVY)
    pov_str = " · ".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in pov.items() if v)
    p = ws.cell(row=2, column=1, value=pov_str)
    p.font = Font(size=9, color="64748B")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=min(n_cols, 12))


def _header_row(ws, row: int, labels: list):
    for i, lbl in enumerate(labels, start=1):
        c = ws.cell(row=row, column=i, value=lbl)
        c.font = H_FONT
        c.fill = H_FILL
        c.border = BORDER
        c.alignment = Alignment(horizontal="right" if i > 2 else "left")
    ws.freeze_panes = ws.cell(row=row + 1, column=3)


def _num(ws, row: int, col: int, val, bold=False, fill=None):
    c = ws.cell(row=row, column=col, value=round(float(val or 0), 2))
    c.number_format = NUM_FMT
    c.border = BORDER
    if bold:
        c.font = Font(bold=True)
    if fill:
        c.fill = fill
    return c


def _txt(ws, row: int, col: int, val, bold=False, fill=None, color=None):
    c = ws.cell(row=row, column=col, value=val)
    c.border = BORDER
    if bold or color:
        c.font = Font(bold=bold, color=color or "000000")
    if fill:
        c.fill = fill
    return c


def _autosize(ws, widths: dict):
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


def wb_income_statement(data: dict, pov: dict) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Income Statement"
    months = data["months"]
    _title_block(ws, "Budgeted Income Statement", pov, 2 + len(months))
    _header_row(ws, 4, ["Code", "Line"] + [_fmt_month(m) for m in months])
    r = 5
    for sec in data["sections"]:
        _txt(ws, r, 1, sec["title"].upper(), bold=True, color=NAVY)
        r += 1
        for row in sec["rows"]:
            _txt(ws, r, 1, row["code"])
            _txt(ws, r, 2, row["name"])
            for i, m in enumerate(months):
                _num(ws, r, 3 + i, row["values"].get(m, 0))
            r += 1
        _txt(ws, r, 1, "", fill=TOT_FILL)
        _txt(ws, r, 2, f"Total {sec['title']}", bold=True, fill=TOT_FILL)
        for i, m in enumerate(months):
            _num(ws, r, 3 + i, sec["total"].get(m, 0), bold=True, fill=TOT_FILL)
        r += 1
    gold_fill = PatternFill("solid", fgColor="FBF3DF")
    _txt(ws, r, 1, "", fill=gold_fill)
    _txt(ws, r, 2, "NET INCOME", bold=True, fill=gold_fill, color=NAVY)
    for i, m in enumerate(months):
        _num(ws, r, 3 + i, data["net_income"].get(m, 0), bold=True, fill=gold_fill)
    _autosize(ws, {1: 10, 2: 34, **{i: 12 for i in range(3, 3 + len(months))}})
    return wb


def wb_grid(grid: dict, title: str, pov: dict) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    months = grid["months"]
    _title_block(ws, title, pov, 5 + len(months))
    _header_row(ws, 4, ["Code", "Account", "Method", "Baseline (Fcst)", "Incr % (Fcst)",
                        "Baseline (Bud)", "Incr % (Bud)"] +
                [_fmt_month(m) for m in months])
    r = 5
    for row in grid["rows"]:
        calc = row.get("method") == "calculated"
        _txt(ws, r, 1, row["code"])
        _txt(ws, r, 2, row["name"])
        _txt(ws, r, 3, row.get("method", ""))
        _txt(ws, r, 4, row.get("baseline_fc", "") if calc else "")
        _txt(ws, r, 5, row.get("increment_fc", 0) if calc else "")
        _txt(ws, r, 6, row.get("baseline_bud", "") if calc else "")
        _txt(ws, r, 7, row.get("increment_bud", 0) if calc else "")
        for i, m in enumerate(months):
            _num(ws, r, 8 + i, row["values"].get(m, 0))
        r += 1
    _autosize(ws, {1: 10, 2: 30, 3: 11, 4: 14, 5: 12, 6: 14, 7: 12,
                   **{i: 12 for i in range(8, 8 + len(months))}})
    return wb


def wb_schedule3(data: dict, title: str, meta: dict) -> Workbook:
    """Schedule III Balance Sheet or Profit & Loss — Line / Schedule /
    Current Period / Comparative (PY) / Movement (MoM) columns, grouped
    exactly as rendered on screen. The Comparative/Movement columns are
    only present when the source data actually resolved a sibling period."""
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    has_c, has_m = data.get("has_comparative"), data.get("has_movement")
    headers = ["Line", "Schedule", "Current Period"]
    if has_c:
        headers.append("Comparative (Prior Year)")
    if has_m:
        headers.append("Movement (MoM)")
    _title_block(ws, title, meta, len(headers))
    _header_row(ws, 4, headers)
    r = 5
    for sec in data["sections"]:
        _txt(ws, r, 1, sec["label"].upper(), bold=True, color=NAVY)
        r += 1
        for row in sec["rows"]:
            _txt(ws, r, 1, f"   {row['label']}")
            _txt(ws, r, 2, row.get("schedule_label", ""))
            _num(ws, r, 3, row["amount"])
            col = 4
            if has_c:
                _num(ws, r, col, row.get("comparative")); col += 1
            if has_m:
                _num(ws, r, col, row.get("movement"))
            r += 1
        col = 3
        _txt(ws, r, 1, f"Total {sec['label']}", bold=True, fill=TOT_FILL)
        _txt(ws, r, 2, "", fill=TOT_FILL)
        _num(ws, r, col, sec["total"], bold=True, fill=TOT_FILL); col += 1
        if has_c:
            _num(ws, r, col, sec.get("comparative_total"), bold=True, fill=TOT_FILL); col += 1
        if has_m:
            _num(ws, r, col, sec.get("movement_total"), bold=True, fill=TOT_FILL)
        r += 1
    gold_fill = PatternFill("solid", fgColor="FBF3DF")
    for gt in data.get("grand_totals", []):
        _txt(ws, r, 1, gt["label"], bold=True, fill=gold_fill, color=NAVY)
        _txt(ws, r, 2, "", fill=gold_fill)
        col = 3
        _num(ws, r, col, gt["amount"], bold=True, fill=gold_fill); col += 1
        if has_c:
            _num(ws, r, col, gt.get("comparative"), bold=True, fill=gold_fill); col += 1
        if has_m:
            _num(ws, r, col, gt.get("movement"), bold=True, fill=gold_fill)
        r += 1
    _autosize(ws, {1: 42, 2: 30, 3: 18, 4: 18, 5: 18})
    return wb


def wb_schedule_detail(data: dict, title: str, meta: dict) -> Workbook:
    """Supporting schedule — one row per underlying account / sub-category,
    with an optional Opening/Movement/Closing breakdown and an optional
    Comparative (prior-year, same closing period) column."""
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    has_movement = data.get("has_movement")
    has_comparative = data.get("has_comparative")
    headers = ["Account / Sub-category"]
    if has_movement:
        headers += ["Opening", "Movement"]
    headers.append("Closing")
    if has_comparative:
        headers.append("Comparative (Prior Year)")
    _title_block(ws, title, meta, len(headers))
    _header_row(ws, 4, headers)
    r = 5
    for row in data["rows"]:
        _txt(ws, r, 1, row["label"])
        col = 2
        if has_movement:
            _num(ws, r, col, row.get("opening", 0)); col += 1
            _num(ws, r, col, row.get("movement", 0)); col += 1
        _num(ws, r, col, row["closing"]); col += 1
        if has_comparative:
            _num(ws, r, col, row.get("comparative", 0))
        r += 1
    _txt(ws, r, 1, "Total", bold=True, fill=TOT_FILL)
    col = 2
    if has_movement:
        _num(ws, r, col, data["total"].get("opening", 0), bold=True, fill=TOT_FILL); col += 1
        _num(ws, r, col, data["total"].get("movement", 0), bold=True, fill=TOT_FILL); col += 1
    _num(ws, r, col, data["total"]["closing"], bold=True, fill=TOT_FILL); col += 1
    if has_comparative:
        _num(ws, r, col, data["total"].get("comparative", 0), bold=True, fill=TOT_FILL)
    _autosize(ws, {1: 44, 2: 16, 3: 16, 4: 16, 5: 20})
    return wb


def wb_capex_review(data: dict, pov: dict) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "CapEx Review"
    months = data["months"]
    _title_block(ws, "CapEx & Depreciation Review", pov, 7 + len(months))
    _header_row(ws, 4, ["Type", "Code", "Name", "Cost Centre", "Asset Category", "Measure",
                        "Total Asset Cost"] + [_fmt_month(m) for m in months])
    r = 5
    totals = {"capex": {}, "depreciation": {}}
    total_cost = 0.0
    for row in data["rows"]:
        total_cost += float(row.get("total_cost", 0) or 0)
        for key, label in (("capex", "CapEx"), ("depreciation", "Depreciation")):
            vals = row.get(key) or {}
            first = key == "capex"
            _txt(ws, r, 1, row.get("source", "") if first else "")
            _txt(ws, r, 2, row.get("code", "") if first else "")
            _txt(ws, r, 3, row.get("name", "") if first else "")
            _txt(ws, r, 4, row["cost_centre"] if first else "")
            _txt(ws, r, 5, row["asset_category"] if first else "")
            _txt(ws, r, 6, label, color=NAVY if first else "B45309")
            if first:
                _num(ws, r, 7, row.get("total_cost", 0), bold=True)
            for i, m in enumerate(months):
                _num(ws, r, 8 + i, vals.get(m, 0))
                totals[key][m] = totals[key].get(m, 0) + float(vals.get(m, 0) or 0)
            r += 1
    for key, label in (("capex", "Total CapEx"), ("depreciation", "Total Depreciation")):
        _txt(ws, r, 1, label, bold=True, fill=TOT_FILL)
        for c in range(2, 7):
            _txt(ws, r, c, "", fill=TOT_FILL)
        _num(ws, r, 7, total_cost if key == "capex" else 0, bold=True, fill=TOT_FILL)
        for i, m in enumerate(months):
            _num(ws, r, 8 + i, totals[key].get(m, 0), bold=True, fill=TOT_FILL)
        r += 1
    _autosize(ws, {1: 14, 2: 16, 3: 20, 4: 13, 5: 16, 6: 14, 7: 15,
                   **{i: 12 for i in range(8, 8 + len(months))}})
    return wb

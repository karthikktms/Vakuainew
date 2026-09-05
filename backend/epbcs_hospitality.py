"""EPBCS — Hospitality Revenue Budgeting (Form I: CY Forecast, Form II: Budget Year).

Row catalog + calc engine per "Vaku_Planning&Budgeting_MHI" doc, generalised:
every "Loaded" driver/revenue row is either manually entered for its actual
window, or extrapolated via a base-metric ratio:
  - CY forecast months (after actuals_through, same CY year): ratio from the
    immediately PRIOR month ("Prior Month X / Prior Month <base> × Forecast <base>").
  - Budget Year months: ratio from the SAME calendar month of CY (or an
    average / max of PY & CY same-month ratios for a few rows, per by_mode).
"""
import hashlib

from epbcs_calc import month_range, prev_month

# code, label, group, kind ('flat' | 'ratio' | 'derived'), base, window ('py_cy'|'cy_only'), by_mode
ROW_DEFS = [
    {"code": "room_nights", "label": "Room Nights Loaded", "group": "room", "kind": "flat", "unit": "nights"},
    {"code": "avg_room_rate", "label": "Avg. Room Rate Loaded", "group": "room", "kind": "flat", "unit": "rate"},
    {"code": "guests", "label": "Guests Loaded", "group": "room", "kind": "ratio",
     "base": "room_nights", "window": "py_cy", "fc_mode": "avg_actual_ratio", "by_mode": "avg_py_cy", "unit": "count"},
    {"code": "guests_per_room_night", "label": "Guests / Room Night", "group": "room", "kind": "derived", "unit": "ratio"},

    {"code": "cc_desert_gate", "label": "Desert Gate Cover Count Loaded", "group": "fnb_driver", "kind": "ratio",
     "base": "guests", "window": "py_cy", "by_mode": "avg_py_cy", "unit": "count"},
    {"code": "cc_pool_bar", "label": "Pool Bar Cover Count Loaded", "group": "fnb_driver", "kind": "ratio",
     "base": "guests", "window": "py_cy", "by_mode": "avg_py_cy", "unit": "count"},
    {"code": "cc_room_service", "label": "Room Service Cover Count Loaded", "group": "fnb_driver", "kind": "ratio",
     "base": "guests", "window": "py_cy", "by_mode": "avg_py_cy", "unit": "count"},
    {"code": "cc_minibar", "label": "Minibar Cover Count Loaded", "group": "fnb_driver", "kind": "ratio",
     "base": "guests", "window": "py_cy", "by_mode": "avg_py_cy", "unit": "count"},
    {"code": "cc_banquet", "label": "Banquet Cover Count Loaded", "group": "fnb_driver", "kind": "ratio",
     "base": "guests", "window": "py_cy", "by_mode": "avg_py_cy", "unit": "count"},
    {"code": "total_cc", "label": "Total Cover Count", "group": "fnb_driver", "kind": "derived", "unit": "count"},

    {"code": "rooms_revenue", "label": "Rooms Revenue Loaded", "group": "room_rev", "kind": "hybrid",
     "window": "py_cy", "unit": "amount"},
    {"code": "gt_revenue", "label": "GT Revenue Loaded", "group": "room_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "fc_mode": "fixed_share", "by_mode": "annual_total", "unit": "amount"},
    {"code": "room_service_charge", "label": "Service Charge", "group": "room_rev", "kind": "derived", "unit": "amount"},
    {"code": "total_rooms_revenue", "label": "Total Rooms Revenue", "group": "room_rev", "kind": "derived", "unit": "amount"},

    {"code": "fnb_revenue", "label": "F&B Revenue Loaded", "group": "fnb_rev", "kind": "ratio",
     "base": "total_cc", "window": "py_cy", "by_mode": "max_py_cy", "unit": "amount"},
    {"code": "fnb_other_income", "label": "Other Income Loaded", "group": "fnb_rev", "kind": "ratio",
     "base": "total_cc", "window": "py_cy", "by_mode": "cy_same", "unit": "amount"},
    {"code": "fnb_service_charge", "label": "Service Charge", "group": "fnb_rev", "kind": "derived", "unit": "amount"},
    {"code": "total_fnb_revenue", "label": "Total F&B Revenue", "group": "fnb_rev", "kind": "derived", "unit": "amount"},

    {"code": "hv_activities_revenue", "label": "Activities Revenue Loaded", "group": "hv_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "hv_other_income", "label": "Other Income Loaded", "group": "hv_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "hv_service_charge", "label": "Service Charge", "group": "hv_rev", "kind": "derived", "unit": "amount"},
    {"code": "total_hv_revenue", "label": "Total Heritage Village Revenue", "group": "hv_rev", "kind": "derived", "unit": "amount"},

    {"code": "hc_membership_revenue", "label": "Membership Revenue Loaded", "group": "hc_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "hc_massage_revenue", "label": "Massage & Body Treatment Revenue Loaded", "group": "hc_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "hc_recreation_revenue", "label": "Recreational Activities Revenue Loaded", "group": "hc_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "hc_retail_revenue", "label": "Retail Revenue Loaded", "group": "hc_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "hc_service_charge", "label": "Service Charge", "group": "hc_rev", "kind": "derived", "unit": "amount"},
    {"code": "total_hc_revenue", "label": "Total Health Club Revenue", "group": "hc_rev", "kind": "derived", "unit": "amount"},

    {"code": "other_fx_profit", "label": "Foreign Exchange Profit Loaded", "group": "other_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "other_commission", "label": "Commission on Paid Out Loaded", "group": "other_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "other_admin_fees", "label": "Admin Fees Loaded", "group": "other_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "other_income", "label": "Other Income Loaded", "group": "other_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "other_service_charge", "label": "Service Charge Loaded", "group": "other_rev", "kind": "ratio",
     "base": "guests", "window": "cy_only", "by_mode": "cy_same", "unit": "amount"},
    {"code": "total_other_revenue", "label": "Total Other Income", "group": "other_rev", "kind": "derived", "unit": "amount"},

    {"code": "total_hospitality_revenue", "label": "TOTAL HOSPITALITY REVENUE", "group": "total", "kind": "derived", "unit": "amount"},

    # ---- PART B: Hospitality EXPENSE budgeting (opex_hosp_form1/2) ----
    {"code": "occupancy_rooms", "label": "Occupancy Rooms", "group": "exp_occ", "kind": "flat",
     "unit": "count", "domain": "expense"},
    {"code": "available_rooms", "label": "Available Rooms", "group": "exp_occ", "kind": "flat",
     "unit": "count", "domain": "expense"},
    {"code": "occupancy_rate", "label": "Occupancy Rate", "group": "exp_occ", "kind": "derived",
     "unit": "ratio", "domain": "expense"},

    {"code": "rooms_expense", "label": "Rooms Expense Loaded", "group": "exp_rooms", "kind": "ratio",
     "base": "guests", "window": "cy_only", "fc_mode": "ytd_share", "by_mode": "annual_total", "unit": "amount", "domain": "expense"},
    {"code": "fnb_expense", "label": "F&B Expense Loaded", "group": "exp_fnb", "kind": "ratio",
     "base": "total_cc", "window": "cy_only", "fc_mode": "ytd_share", "by_mode": "annual_total", "unit": "amount", "domain": "expense"},
    {"code": "hv_rooms_expense", "label": "Heritage Village Rooms Expense Loaded", "group": "exp_hv", "kind": "ratio",
     "base": "guests", "window": "cy_only", "fc_mode": "ytd_share", "by_mode": "annual_total", "unit": "amount", "domain": "expense"},
    {"code": "hc_rooms_expense", "label": "Health Club Rooms Expense Loaded", "group": "exp_hc", "kind": "ratio",
     "base": "guests", "window": "cy_only", "fc_mode": "ytd_share", "by_mode": "annual_total", "unit": "amount", "domain": "expense"},

    {"code": "admin_general_expense", "label": "Admin & General Expense", "group": "exp_other", "kind": "ratio",
     "window": "py_cy", "fc_mode": "ytd_avg", "by_mode": "cy_avg_flat", "unit": "amount", "domain": "expense"},
    {"code": "security_expense", "label": "Security Expense", "group": "exp_other", "kind": "ratio",
     "window": "py_cy", "fc_mode": "ytd_avg", "by_mode": "cy_avg_flat", "unit": "amount", "domain": "expense"},
    {"code": "sales_marketing_expense", "label": "Sales & Marketing Expense", "group": "exp_other", "kind": "ratio",
     "window": "py_cy", "fc_mode": "ytd_avg", "by_mode": "cy_avg_flat", "unit": "amount", "domain": "expense"},
    {"code": "hr_expense", "label": "Human Resources Expense", "group": "exp_other", "kind": "ratio",
     "window": "py_cy", "fc_mode": "ytd_avg", "by_mode": "cy_avg_flat", "unit": "amount", "domain": "expense"},

    {"code": "is_expense", "label": "Information System Expense Loaded", "group": "exp_is_eng", "kind": "ratio",
     "base": "occupancy_rate", "by_base": "guests", "window": "cy_only", "fc_mode": "ytd_share", "by_mode": "annual_total",
     "unit": "amount", "domain": "expense"},
    {"code": "engineering_expense", "label": "Engineering Expense Loaded", "group": "exp_is_eng", "kind": "ratio",
     "base": "occupancy_rate", "by_base": "guests", "window": "cy_only", "fc_mode": "ytd_share", "by_mode": "annual_total",
     "unit": "amount", "domain": "expense"},

    {"code": "total_hospitality_expense", "label": "TOTAL HOSPITALITY EXPENSE", "group": "exp_total",
     "kind": "derived", "unit": "amount", "domain": "expense"},
]
ROW_BY_CODE = {r["code"]: r for r in ROW_DEFS}
GROUP_LABELS = {
    "room": "A. Room Drivers", "fnb_driver": "B. F&B Drivers",
    "room_rev": "A. Rooms Revenue", "fnb_rev": "B. F&B Revenue",
    "hv_rev": "C. Heritage Village Activities Revenue", "hc_rev": "D. Health Club Revenue",
    "other_rev": "E. Rental & Other Income", "total": "Total Hospitality Revenue",
    "exp_occ": "A. Occupancy Drivers", "exp_rooms": "B. Rooms Expense", "exp_fnb": "C. F&B Expense",
    "exp_hv": "D. Heritage Village Expense", "exp_hc": "E. Health Club Expense",
    "exp_other": "F. Admin, Security, Sales & Marketing, HR Expense",
    "exp_is_eng": "G. IS & Engineering Expense", "exp_total": "Total Hospitality Expense",
}
CC_CODES = ["cc_desert_gate", "cc_pool_bar", "cc_room_service", "cc_minibar", "cc_banquet"]
HC_CODES = ["hc_membership_revenue", "hc_massage_revenue", "hc_recreation_revenue", "hc_retail_revenue"]
OTHER_CODES = ["other_fx_profit", "other_commission", "other_admin_fees", "other_income", "other_service_charge"]
EXPENSE_TOTAL_CODES = ["rooms_expense", "fnb_expense", "hv_rooms_expense", "hc_rooms_expense",
                       "admin_general_expense", "security_expense", "sales_marketing_expense",
                       "hr_expense", "is_expense", "engineering_expense"]


def is_hosp_manual(row: dict, month: str, yrs: dict) -> bool:
    """Whether this (row, month) is user-editable (else it's auto-calculated)."""
    if row["kind"] == "flat":
        return True
    if row["kind"] == "hybrid":
        y = int(month[:4])
        return y == yrs["py"] or (y == yrs["cy"] and month <= yrs["actuals_through"])
    if row["kind"] != "ratio":
        return False
    y = int(month[:4])
    if y == yrs["py"]:
        return row.get("window") == "py_cy"
    if y == yrs["cy"]:
        return month <= yrs["actuals_through"]
    return False  # Budget Year is always calculated


def _ratio(own: dict, base: dict, month: str) -> float:
    b = base.get(month, 0)
    return (own.get(month, 0) / b) if b else 0.0


def _sum_range(series: dict, months: list) -> float:
    return sum(series.get(m, 0) for m in months)


def _annual_ratio(own: dict, base: dict, months: list) -> float:
    b = _sum_range(base, months)
    return (_sum_range(own, months) / b) if b else 0.0


def _compute_derived_month(values: dict, m: str, yrs: dict) -> None:
    g = lambda c: values[c].get(m, 0)  # noqa: E731
    values["guests_per_room_night"][m] = round(g("guests") / g("room_nights"), 4) if g("room_nights") else 0
    y = int(m[:4])
    if not (y == yrs["py"] or (y == yrs["cy"] and m <= yrs["actuals_through"])):
        values["rooms_revenue"][m] = round(g("room_nights") * g("avg_room_rate"), 2)
    values["room_service_charge"][m] = round(g("rooms_revenue") * 0.10, 2)
    values["total_rooms_revenue"][m] = round(g("rooms_revenue") + g("gt_revenue") + g("room_service_charge"), 2)
    values["fnb_service_charge"][m] = round(g("fnb_revenue") * 0.10, 2)
    values["total_fnb_revenue"][m] = round(g("fnb_revenue") + g("fnb_other_income") + g("fnb_service_charge"), 2)
    values["hv_service_charge"][m] = round(g("hv_activities_revenue") * 0.10, 2)
    values["total_hv_revenue"][m] = round(g("hv_activities_revenue") + g("hv_other_income") + g("hv_service_charge"), 2)
    hc_sum = sum(g(c) for c in HC_CODES)
    values["hc_service_charge"][m] = round(hc_sum * 0.10, 2)
    values["total_hc_revenue"][m] = round(hc_sum + values["hc_service_charge"][m], 2)
    values["total_other_revenue"][m] = round(sum(g(c) for c in OTHER_CODES), 2)
    values["total_hospitality_revenue"][m] = round(
        values["total_rooms_revenue"][m] + values["total_fnb_revenue"][m]
        + values["total_hv_revenue"][m] + values["total_hc_revenue"][m]
        + values["total_other_revenue"][m], 2)
    values["total_hospitality_expense"][m] = round(sum(g(c) for c in EXPENSE_TOTAL_CODES), 2)


def compute_hospitality(*, stored: dict, months: list, py_year: int, cy_year: int,
                        by_year: int, actuals_through: str) -> dict:
    yrs = {"py": py_year, "cy": cy_year, "by": by_year, "actuals_through": actuals_through}
    py_months = month_range(f"{py_year}-01", f"{py_year}-12")
    cy_months = month_range(f"{cy_year}-01", f"{cy_year}-12")
    cy_actual_months = [x for x in cy_months if x <= actuals_through]
    values = {r["code"]: {} for r in ROW_DEFS}
    for m in sorted(months):
        y = int(m[:4])
        for r in ROW_DEFS:
            code = r["code"]
            if code == "total_cc":
                values[code][m] = round(sum(values[c].get(m, 0) for c in CC_CODES), 2)
                continue
            if code == "occupancy_rate":
                rooms, avail = values["occupancy_rooms"].get(m, 0), values["available_rooms"].get(m, 0)
                values[code][m] = round(rooms / avail, 4) if avail else 0
                continue
            if r["kind"] == "derived":
                continue
            if is_hosp_manual(r, m, yrs):
                values[code][m] = round(float((stored.get(code) or {}).get(m, 0) or 0), 2)
                continue
            if r["kind"] == "hybrid":
                continue  # non-manual months computed in the derived pass below
            own_series = values[code]
            base_code = (r.get("by_base") or r.get("base")) if y == by_year else r.get("base")
            base_series = values.get(base_code) if base_code else None
            if y == by_year:
                mode = r.get("by_mode", "cy_same")
                if mode == "cy_avg_flat":
                    values[code][m] = round(_sum_range(own_series, cy_months) / 12.0, 2)
                    continue
                if mode == "annual_total":
                    ratio = _annual_ratio(own_series, base_series, cy_months)
                elif mode == "avg_py_cy":
                    r_py, r_cy = _annual_ratio(own_series, base_series, py_months), _annual_ratio(own_series, base_series, cy_months)
                    ratios = [x for x in (r_py, r_cy) if x]
                    ratio = sum(ratios) / len(ratios) if ratios else 0
                elif mode == "max_py_cy":
                    cy_m, py_m = f"{cy_year}-{m[5:7]}", f"{py_year}-{m[5:7]}"
                    ratios = [_ratio(own_series, base_series, rm) for rm in (py_m, cy_m) if base_series.get(rm)]
                    ratio = max(ratios) if ratios else 0
                else:  # cy_same
                    cy_m = f"{cy_year}-{m[5:7]}"
                    ratio = _ratio(own_series, base_series, cy_m)
                values[code][m] = round(ratio * base_series.get(m, 0), 2)
            else:
                mode = r.get("fc_mode", "prev_month")
                ytd = [x for x in cy_months if x <= prev_month(m)]
                if mode == "ytd_avg":
                    values[code][m] = round((_sum_range(own_series, ytd) / len(ytd)) if ytd else 0, 2)
                elif mode == "ytd_share":
                    b_sum = _sum_range(base_series, ytd)
                    values[code][m] = round((base_series.get(m, 0) / b_sum * _sum_range(own_series, ytd)) if b_sum else 0, 2)
                elif mode == "fixed_share":
                    b_sum = _sum_range(base_series, cy_actual_months)
                    values[code][m] = round((base_series.get(m, 0) / b_sum * _sum_range(own_series, cy_actual_months)) if b_sum else 0, 2)
                elif mode == "avg_actual_ratio":
                    ratios = [_ratio(own_series, base_series, am) for am in cy_actual_months if base_series.get(am)]
                    ratio = sum(ratios) / len(ratios) if ratios else 0
                    values[code][m] = round(ratio * base_series.get(m, 0), 2)
                else:  # prev_month
                    ratio = _ratio(own_series, base_series, prev_month(m))
                    values[code][m] = round(ratio * base_series.get(m, 0), 2)
        _compute_derived_month(values, m, yrs)
    return values


def _demo_val(code: str, month: str, base: float, spread: float) -> float:
    h = int(hashlib.sha1(f"hosp|{code}|{month}".encode()).hexdigest(), 16)
    return round(base + (h % 1000) / 1000.0 * spread, 2)


DEMO_BASE = {
    "room_nights": (450, 250), "avg_room_rate": (220, 120), "guests": (700, 400),
    "rooms_revenue": (95000, 60000),
    "cc_desert_gate": (180, 120), "cc_pool_bar": (140, 100), "cc_room_service": (90, 60),
    "cc_minibar": (60, 40), "cc_banquet": (70, 90),
    "gt_revenue": (8000, 6000), "fnb_revenue": (60000, 40000), "fnb_other_income": (4000, 3000),
    "hv_activities_revenue": (15000, 10000), "hv_other_income": (2000, 1500),
    "hc_membership_revenue": (9000, 6000), "hc_massage_revenue": (7000, 5000),
    "hc_recreation_revenue": (5000, 4000), "hc_retail_revenue": (4000, 3000),
    "other_fx_profit": (1500, 1200), "other_commission": (1000, 800),
    "other_admin_fees": (800, 600), "other_income": (2500, 2000), "other_service_charge": (500, 400),
    "occupancy_rooms": (260, 100), "available_rooms": (400, 0),
    "rooms_expense": (25000, 15000), "fnb_expense": (30000, 20000),
    "hv_rooms_expense": (6000, 4000), "hc_rooms_expense": (5000, 3000),
    "admin_general_expense": (18000, 6000), "security_expense": (7000, 2000),
    "sales_marketing_expense": (12000, 5000), "hr_expense": (9000, 3000),
    "is_expense": (5000, 2000), "engineering_expense": (8000, 3000),
}


def demo_seed_hospitality(yrs: dict) -> list:
    py_months = month_range(f"{yrs['py']}-01", f"{yrs['py']}-12")
    cy_months = month_range(f"{yrs['cy']}-01", f"{yrs['cy']}-12")
    by_months = month_range(f"{yrs['by']}-01", f"{yrs['by']}-12")
    cy_actual = [m for m in cy_months if m <= yrs["actuals_through"]]
    out = []
    for r in ROW_DEFS:
        code = r["code"]
        if code not in DEMO_BASE:
            continue
        base, spread = DEMO_BASE[code]
        # flat rows (room nights / rate) are planning assumptions — seed the whole
        # 3-year window so a fresh demo tenant shows a fully computed forecast+budget.
        if r["kind"] == "flat":
            months = py_months + cy_months + by_months
        elif r.get("window") == "py_cy":
            months = py_months + cy_actual
        else:
            months = cy_actual
        for m in months:
            out.append((code, m, _demo_val(code, m, base, spread)))
    return out

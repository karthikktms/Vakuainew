"""EPBCS Phase 2 — budgeting calculation engine.

Trend/increment series, driver formula evaluation and contract spreads.
"""
import hashlib
import re

BASELINES = ["prior_month", "cy_budget", "cy_actual", "cy_avg"]
FC_BASELINES = ["prior_month", "cy_budget", "cy_avg"]


def month_range(start: str, end: str) -> list[str]:
    y, m = int(start[:4]), int(start[5:7])
    ey, em = int(end[:4]), int(end[5:7])
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def prev_month(m: str) -> str:
    y, mm = int(m[:4]), int(m[5:7])
    return f"{y - 1}-12" if mm == 1 else f"{y}-{mm - 1:02d}"


def compute_series(*, method: str, stored: dict, actuals: dict, months: list[str],
                   actuals_through: str, cy_year: int,
                   baseline_fc: str = "prior_month", inc_fc: float = 0,
                   baseline_bud: str = "prior_month", inc_bud: float = 0) -> dict:
    """Return {month: value} for every month in `months`.

    Months <= actuals_through are actuals (read-only). Remaining current-year
    months are the *forecast* window (uses baseline_fc / inc_fc); later months
    are the *budget* window (uses baseline_bud / inc_bud).
    Baselines (method='calculated'):
      prior_month — immediately preceding month's value (actual/forecast/budget chain)
      cy_budget   — the stored CY budget value of the corresponding CY month
      cy_actual   — the CY value (actual or forecast) of the corresponding CY month (budget window only)
      cy_avg      — forecast months: average of preceding CY values;
                    budget months: average of all CY values (actuals + forecasts)
    """
    values = {}
    actual_months = [m for m in months if m <= actuals_through]
    plannable = [m for m in months if m > actuals_through]
    for m in actual_months:
        values[m] = round(float(actuals.get(m, 0) or 0), 2)
    if method != "calculated":
        for m in plannable:
            values[m] = round(float(stored.get(m, 0) or 0), 2)
        return values
    cy_months = [m for m in months if int(m[:4]) == cy_year]
    for m in plannable:
        in_cy = int(m[:4]) == cy_year
        baseline, inc = (baseline_fc, inc_fc) if in_cy else (baseline_bud, inc_bud)
        factor = 1 + float(inc or 0) / 100.0
        if baseline == "cy_avg":
            pool = ([values[x] for x in cy_months if x < m and x in values] if in_cy
                    else [values[x] for x in cy_months if x in values])
            base = (sum(pool) / len(pool)) if pool else 0.0
            values[m] = round(base * factor, 2)
        elif baseline == "cy_actual":
            if in_cy:
                values[m] = round(float(stored.get(m, 0) or 0), 2)
            else:
                ref = f"{cy_year}-{m[5:7]}"
                values[m] = round(float(values.get(ref, 0) or 0) * factor, 2)
        elif baseline == "cy_budget":
            if in_cy:
                values[m] = round(float(stored.get(m, 0) or 0), 2)
            else:
                ref = f"{cy_year}-{m[5:7]}"
                values[m] = round(float(stored.get(ref, 0) or 0) * factor, 2)
        else:  # prior_month
            values[m] = round(float(values.get(prev_month(m), 0) or 0) * factor, 2)
    return values


_FORMULA_OK = re.compile(r"^[\w\s\.\+\-\*\/\(\)]+$")
_TOKEN = re.compile(r"[A-Za-z_]\w*|\d+\.?\d*")


def eval_formula(formula: str, lookup: dict):
    """Evaluate a driver formula like 'DRV01 * DRV02' against driver values."""
    if not formula or not _FORMULA_OK.match(formula):
        return None
    def _sub(tok):
        t = tok.group(0)
        try:
            float(t)
            return t
        except ValueError:
            return repr(float(lookup.get(t, 0) or 0))
    expr = _TOKEN.sub(_sub, formula)
    try:
        return round(float(eval(expr, {"__builtins__": {}}, {})), 2)  # noqa: S307
    except Exception:
        return None


def even_spread(value: float, start_date: str, end_date: str, window_months: list[str]) -> dict:
    s, e = (start_date or "")[:7], (end_date or "")[:7]
    months = [m for m in window_months if (not s or m >= s) and (not e or m <= e)]
    if not months or not value:
        return {}
    per = round(float(value) / len(months), 2)
    alloc = {m: per for m in months}
    alloc[months[-1]] = round(float(value) - per * (len(months) - 1), 2)
    return alloc


def months_since(start: str, m: str) -> int:
    return (int(m[:4]) - int(start[:4])) * 12 + int(m[5:7]) - int(start[5:7])


def depreciation_series(asset_cost, salvage, life_months, start_month: str,
                        window_months: list[str]) -> dict:
    """Straight-line: (cost − salvage) / life, from start_month for life months."""
    life = int(life_months or 0)
    cost = float(asset_cost or 0)
    if life <= 0 or not start_month or not cost:
        return {}
    monthly = round((cost - float(salvage or 0)) / life, 2)
    return {m: monthly for m in window_months
            if m >= start_month and months_since(start_month, m) < life}


def demo_actual(entity: str, code: str, month: str, kind: str) -> float:
    h = int(hashlib.sha1(f"{entity}|{code}".encode()).hexdigest(), 16)
    wob = (int(hashlib.sha1(f"{code}|{month}".encode()).hexdigest(), 16) % 21 - 10) / 100.0
    if kind == "driver_count":
        base = 50 + h % 500
    elif kind == "driver_amount":
        base = 100 + h % 2000
    elif kind == "revenue":
        base = 80000 + h % 400000
    else:
        base = 20000 + h % 120000
    return round(base * (1 + wob), 2)

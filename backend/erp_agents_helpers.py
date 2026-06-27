"""Helpers shared by the ERP agent routes — schedule cadence math and
human-readable default formatting."""
from datetime import datetime, timedelta, timezone
from typing import Optional


def _next_run(cadence: str, day_of_week: int, day_of_month: int, hour_utc: int,
              from_dt: Optional[datetime] = None) -> datetime:
    """Compute the next run timestamp (UTC) for a schedule.

    - daily   : every day at hour_utc:00
    - weekly  : on day_of_week (0=Mon..6=Sun) at hour_utc:00
    - monthly : on day_of_month (capped at 28 to avoid Feb edge cases) at hour_utc:00
    """
    now = from_dt or datetime.now(timezone.utc)
    hour_utc = max(0, min(23, hour_utc))
    if cadence == "daily":
        nxt = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        return nxt
    if cadence == "weekly":
        dow = max(0, min(6, day_of_week))
        anchor = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
        days_ahead = (dow - anchor.weekday()) % 7
        if days_ahead == 0 and anchor <= now:
            days_ahead = 7
        return anchor + timedelta(days=days_ahead)
    # monthly
    dom = max(1, min(28, day_of_month))
    year, month = now.year, now.month
    cand = datetime(year, month, dom, hour_utc, 0, 0, tzinfo=timezone.utc)
    if cand <= now:
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
        cand = datetime(year, month, dom, hour_utc, 0, 0, tzinfo=timezone.utc)
    return cand


def _defaults_text(defaults: dict) -> str:
    labels = {
        "procurement_bu": "ProcurementBU", "business_unit": "BusinessUnit",
        "legal_employer": "LegalEmployerName", "ledger_name": "LedgerName",
        "default_currency": "Currency", "default_country": "Country",
    }
    lines = [f"- {labels[k]}: {defaults[k]}" for k in labels if defaults.get(k)]
    return "\n".join(lines) if lines else "(none provided — infer sensible Oracle Fusion defaults)"

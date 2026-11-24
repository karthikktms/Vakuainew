"""Schedule III Financial Statements — Planning & Budgeting module.

Generates a statutory-style Balance Sheet and Profit & Loss statement from
an existing EPM Trial Balance (``epm_trial_balances`` / ``epm_trial_balance_lines``,
pulled from Oracle Fusion or uploaded as CSV/Excel under EPM -> Trial
Balances), using a Schedule III account mapping maintained here.

Collections (tenant-tagged):
  fin_schedule3_mapping — one row per (account_code, format_type): which
                           Schedule III section/line that GL account rolls
                           up into.

Nothing here duplicates the EPM Trial Balance pipeline — Trial Balances are
read directly from ``epm_trial_balances``/``epm_trial_balance_lines``. A
lightweight "quick upload" endpoint is provided purely for convenience so a
user does not have to leave this module to get a TB in, but it writes into
the exact same collections EPM already uses.

The core read/write helpers below are module-level (not nested in
``register()``) so the Planning AI assistant (``routes/epbcs.py``) can call
the exact same logic as the REST endpoints — no duplicated business rules.
"""
import io
import csv
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, File, Form as _Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from fin_reports_catalog import (
    SCHEDULE3_CATALOG, SUPPORTING_SCHEDULES, get_statement_catalog, line_index, schedule_line_keys,
    line_schedule_label,
)
from epbcs_excel import wb_schedule3, wb_schedule_detail


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


_PERIOD_RE = re.compile(r"^(\d{4})-(\d{2})$")


def _shift_period(period: str, months: int):
    """'2026-09' shifted by `months` (may be negative) -> 'YYYY-MM', or
    None if `period` isn't in the standard YYYY-MM shape (e.g. a one-off
    test/legacy period label) — callers then simply skip Comparative/Movement
    instead of crashing."""
    m = _PERIOD_RE.match(period or "")
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    idx = y * 12 + (mo - 1) + months
    ny, nm = divmod(idx, 12)
    return f"{ny:04d}-{nm + 1:02d}"


def _prior_year_period(period: str):
    return _shift_period(period, -12)


def _prior_month_period(period: str):
    return _shift_period(period, -1)


_MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _fmt_as_on(period: str) -> str:
    """'2026-09' -> '30-Sep-2026' (last day of that month) — same display
    convention as the on-screen 'As on <date>' sub-label; falls back to the
    raw period string for non-YYYY-MM values (e.g. a legacy test period)."""
    m = _PERIOD_RE.match(period or "")
    if not m:
        return period or ""
    y, mo = int(m.group(1)), int(m.group(2))
    from calendar import monthrange
    last_day = monthrange(y, mo)[1]
    return f"{last_day}-{_MONTH_NAMES[mo - 1]}-{y}"


async def _find_sibling_tb(db, tid: str, ledger_id: str, period):
    """Looks up the Trial Balance for the same ledger at a different period
    (used to auto-resolve the Comparative/Movement columns — no manual
    picker needed). If more than one TB exists for that exact ledger+period
    (a re-upload), the most recently uploaded one wins."""
    if not period:
        return None
    cur = db.epm_trial_balances.find(
        {"tenant_id": tid, "ledger_id": ledger_id, "period": period}, {"_id": 0}
    ).sort("uploaded_at", -1).limit(1)
    docs = await cur.to_list(1)
    return docs[0] if docs else None


def _wb_response(wb: Workbook, filename: str) -> StreamingResponse:
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    # HTTP headers must be latin-1: give an ASCII fallback + RFC 5987 UTF-8 name
    # (Ind AS schedule labels contain en-dashes which previously caused a 500).
    ascii_name = filename.encode("ascii", "ignore").decode().replace('"', "") or "export.xlsx"
    from urllib.parse import quote
    return StreamingResponse(
        buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"})


def validate_format(format_type: str):
    if format_type not in SCHEDULE3_CATALOG:
        valid = "', '".join(SCHEDULE3_CATALOG.keys())
        raise HTTPException(400, f"Unknown format_type '{format_type}'. Use '{valid}'.")


async def get_role(db, user: dict) -> str:
    if user.get("role") in ("admin", "product_admin"):
        return "admin"
    rec = await db.epbcs_user_roles.find_one(
        {"tenant_id": _tid(user), "user_email": user.get("email", "")})
    return rec["epbcs_role"] if rec else "viewer"


async def require_admin(db, user: dict):
    if await get_role(db, user) != "admin":
        raise HTTPException(403, "EPBCS admin role required")


# ===== Trial balance aggregation (shared by REST endpoints and the AI tools) =
async def tb_account_sums(db, tid: str, tb_ids: list) -> dict:
    """Returns {account_code: {debit, credit, description}} aggregated
    across every line of the given TB id(s)."""
    sums: dict = {}
    async for l in db.epm_trial_balance_lines.find(
            {"tb_id": {"$in": tb_ids}, "tenant_id": tid}):
        code = (l.get("account") or "").strip()
        if not code:
            continue
        row = sums.setdefault(code, {"debit": 0.0, "credit": 0.0, "description": l.get("description", "")})
        row["debit"] += float(l.get("debit", 0) or 0)
        row["credit"] += float(l.get("credit", 0) or 0)
        if not row["description"] and l.get("description"):
            row["description"] = l["description"]
    return sums


def _compute_amounts(sums: dict, acct_to_line: dict, idx: dict):
    """Pure aggregation: {account: {debit,credit}} -> ({line_key: amount}, unmapped_total, unmapped_accounts)."""
    line_amounts = {lk: 0.0 for lk in idx}
    unmapped_total = 0.0
    unmapped_accounts = []
    for code, s in sums.items():
        line_key = acct_to_line.get(code)
        if line_key is None:
            # No mapping at all for this account in this format — surface
            # it so it never silently vanishes from the statement, even
            # if its net happens to be zero.
            unmapped_accounts.append(code)
            unmapped_total += s["debit"] - s["credit"]
            continue
        if line_key not in idx:
            # Mapped, but to a line that belongs to the *other* statement
            # (e.g. a P&L account while building the Balance Sheet) —
            # correctly excluded from this statement, not "unmapped".
            continue
        info = idx[line_key]
        amount = (s["debit"] - s["credit"]) if info["side"] == "debit" else (s["credit"] - s["debit"])
        line_amounts[line_key] += amount
    return line_amounts, round(unmapped_total, 2), unmapped_accounts


def _net_profit_for_sums(sums: dict, acct_to_line: dict, format_type: str) -> float:
    """Net profit (Income - Expenses) computed from the *same* account sums
    used to build a Balance Sheet — lets `build_statement` auto-transfer the
    current period's running P&L into a designated equity line (see
    `auto_transfer_profit_to_line` in the catalog) for formats whose Trial
    Balance never carries a year-end closing journal."""
    pl_idx = line_index(format_type, "profit_loss")
    pl_amounts, _, _ = _compute_amounts(sums, acct_to_line, pl_idx)
    income = sum(amt for key, amt in pl_amounts.items() if pl_idx[key]["group"] == "income")
    expenses = sum(amt for key, amt in pl_amounts.items() if pl_idx[key]["group"] == "expenses")
    return round(income - expenses, 2)


async def build_statement(db, tid: str, format_type: str, statement: str, tb_ids: list = None, *,
                           compare_tb_ids: list = None, movement_tb_ids: list = None,
                           sums_override: dict = None) -> dict:
    """Builds one face statement (Balance Sheet or P&L).

    ``tb_ids`` is the normal "current period" source. ``compare_tb_ids`` /
    ``movement_tb_ids`` are optional sibling-period TB sets (same ledger,
    auto-resolved by the caller) used to populate the "Comparative" (same
    period last year) and "Movement" (vs immediately preceding month)
    columns — when omitted, those columns are simply absent (``None``) so
    existing callers (the Planning AI tools) are unaffected.
    ``sums_override`` lets a consolidated, multi-ledger view feed in an
    already-aggregated {account: {debit,credit}} dict instead of tb_ids.
    """
    sections_catalog = get_statement_catalog(format_type, statement)
    if not sections_catalog:
        raise HTTPException(400, "Unknown format_type/statement combination")
    idx = line_index(format_type, statement)
    mapping_rows = await db.fin_schedule3_mapping.find(
        {"tenant_id": tid, "format_type": format_type}, {"_id": 0}).to_list(5000)
    acct_to_line = {m["account_code"]: m["line_key"] for m in mapping_rows}

    sums = sums_override if sums_override is not None else await tb_account_sums(db, tid, tb_ids or [])
    line_amounts, unmapped_total, unmapped_accounts = _compute_amounts(sums, acct_to_line, idx)

    comparative_amounts = comparative_unmapped = None
    if compare_tb_ids:
        c_sums = await tb_account_sums(db, tid, compare_tb_ids)
        comparative_amounts, comparative_unmapped, _ = _compute_amounts(c_sums, acct_to_line, idx)

    movement_amounts = movement_unmapped = None
    if movement_tb_ids:
        m_sums = await tb_account_sums(db, tid, movement_tb_ids)
        movement_amounts, movement_unmapped, _ = _compute_amounts(m_sums, acct_to_line, idx)

    transfer_line = SCHEDULE3_CATALOG[format_type].get("auto_transfer_profit_to_line")
    if statement == "balance_sheet" and transfer_line and transfer_line in idx:
        line_amounts[transfer_line] = round(line_amounts.get(transfer_line, 0.0) + _net_profit_for_sums(sums, acct_to_line, format_type), 2)
        if comparative_amounts is not None:
            comparative_amounts[transfer_line] = round(comparative_amounts.get(transfer_line, 0.0) + _net_profit_for_sums(c_sums, acct_to_line, format_type), 2)
        if movement_amounts is not None:
            movement_amounts[transfer_line] = round(movement_amounts.get(transfer_line, 0.0) + _net_profit_for_sums(m_sums, acct_to_line, format_type), 2)

    sched_labels = line_schedule_label(format_type)
    sections_out = []
    group_totals, comparative_group_totals, movement_group_totals = {}, {}, {}
    for sec in sections_catalog:
        rows = []
        for ln in sec["lines"]:
            amt = round(line_amounts.get(ln["key"], 0.0), 2)
            row = {"key": ln["key"], "label": ln["label"], "schedule_label": sched_labels.get(ln["key"], ""),
                   "amount": amt,
                   "comparative": round(comparative_amounts[ln["key"]], 2) if comparative_amounts is not None else None,
                   "movement": round(amt - movement_amounts[ln["key"]], 2) if movement_amounts is not None else None}
            rows.append(row)
        total = round(sum(r["amount"] for r in rows), 2)
        sec_out = {"key": sec["key"], "label": sec["label"], "group": sec["group"], "rows": rows, "total": total,
                   "comparative_total": round(sum(r["comparative"] for r in rows), 2) if comparative_amounts is not None else None,
                   "movement_total": round(sum(r["movement"] for r in rows), 2) if movement_amounts is not None else None}
        sections_out.append(sec_out)
        group_totals[sec["group"]] = group_totals.get(sec["group"], 0.0) + total
        if comparative_amounts is not None:
            comparative_group_totals[sec["group"]] = comparative_group_totals.get(sec["group"], 0.0) + sec_out["comparative_total"]
        if movement_amounts is not None:
            movement_group_totals[sec["group"]] = movement_group_totals.get(sec["group"], 0.0) + sec_out["movement_total"]

    if unmapped_accounts:
        group_totals["unmapped"] = unmapped_total
        urow = {"key": "unmapped", "label": f"{len(unmapped_accounts)} account(s) without a Schedule III mapping",
                "amount": unmapped_total,
                "comparative": comparative_unmapped if comparative_amounts is not None else None,
                "movement": round(unmapped_total - movement_unmapped, 2) if movement_amounts is not None else None}
        sections_out.append({"key": "unmapped", "label": "Unmapped Accounts", "group": "unmapped",
                              "rows": [urow], "total": unmapped_total,
                              "comparative_total": urow["comparative"], "movement_total": urow["movement"]})
        if comparative_amounts is not None:
            comparative_group_totals["unmapped"] = comparative_unmapped
        if movement_amounts is not None:
            movement_group_totals["unmapped"] = round(unmapped_total - movement_unmapped, 2)

    liabilities_labels = {"standard": "Total Equity and Liabilities", "banking": "Total Capital and Liabilities",
                           "ind_as": "Total Liabilities"}
    expenses_labels = {"standard": "Total Expenses", "banking": "Total Expenditure", "ind_as": "Total Expenses"}

    def _grand(fn):
        comp = round(fn(comparative_group_totals), 2) if comparative_amounts is not None else None
        mov = round(fn(movement_group_totals), 2) if movement_amounts is not None else None
        return comp, mov

    if statement == "balance_sheet":
        left = round(group_totals.get("liabilities", 0.0) + group_totals.get("unmapped", 0.0), 2)
        right = round(group_totals.get("assets", 0.0), 2)
        left_c, left_m = _grand(lambda g: g.get("liabilities", 0.0) + g.get("unmapped", 0.0))
        right_c, right_m = _grand(lambda g: g.get("assets", 0.0))
        grand_totals = [
            {"label": liabilities_labels.get(format_type, "Total Liabilities"), "amount": left, "comparative": left_c, "movement": left_m},
            {"label": "Total Assets", "amount": right, "comparative": right_c, "movement": right_m},
        ]
        balanced = abs(left - right) < 0.5
    else:
        income = round(group_totals.get("income", 0.0), 2)
        expenses = round(group_totals.get("expenses", 0.0) + group_totals.get("unmapped", 0.0), 2)
        net = round(income - expenses, 2)
        income_c, income_m = _grand(lambda g: g.get("income", 0.0))
        expenses_c, expenses_m = _grand(lambda g: g.get("expenses", 0.0) + g.get("unmapped", 0.0))
        net_c = round(income_c - expenses_c, 2) if comparative_amounts is not None else None
        net_m = round(income_m - expenses_m, 2) if movement_amounts is not None else None
        grand_totals = [
            {"label": "Total Income", "amount": income, "comparative": income_c, "movement": income_m},
            {"label": expenses_labels.get(format_type, "Total Expenses"), "amount": expenses, "comparative": expenses_c, "movement": expenses_m},
            {"label": "Net Profit / (Loss)", "amount": net, "comparative": net_c, "movement": net_m},
        ]
        balanced = True

    return {"format_type": format_type, "statement": statement, "sections": sections_out,
            "grand_totals": grand_totals, "balanced": balanced,
            "has_comparative": comparative_amounts is not None, "has_movement": movement_amounts is not None,
            "unmapped_accounts": unmapped_accounts}


async def build_schedule_detail(db, tid: str, schedule_key: str, format_type: str,
                                 closing_tb_id: str = "", opening_tb_id: str = "", comparative_tb_id: str = "", *,
                                 closing_sums: dict = None, opening_sums: dict = None,
                                 comparative_sums: dict = None) -> dict:
    """``closing_sums``/``opening_sums``/``comparative_sums`` let a
    consolidated, multi-ledger view feed in an already-aggregated
    {account: {debit,credit}} dict instead of a single tb id — same pattern
    as ``build_statement``'s ``sums_override``."""
    line_keys = schedule_line_keys(schedule_key, format_type)
    if not line_keys:
        raise HTTPException(400, f"Unknown schedule '{schedule_key}' for format '{format_type}'")
    sch_label = SUPPORTING_SCHEDULES[schedule_key]["label"]
    idx = line_index(format_type, "balance_sheet")
    idx.update(line_index(format_type, "profit_loss"))
    has_movement = bool(opening_tb_id) or opening_sums is not None
    has_comparative = bool(comparative_tb_id) or comparative_sums is not None

    mapping_rows = await db.fin_schedule3_mapping.find(
        {"tenant_id": tid, "format_type": format_type, "line_key": {"$in": line_keys}},
        {"_id": 0}).to_list(5000)
    if not mapping_rows:
        return {"schedule_key": schedule_key, "label": sch_label, "has_movement": has_movement,
                "has_comparative": has_comparative, "rows": [], "total": {"closing": 0.0}}

    closing_sums = closing_sums if closing_sums is not None else await tb_account_sums(db, tid, [closing_tb_id])
    opening_sums = opening_sums if opening_sums is not None else (
        await tb_account_sums(db, tid, [opening_tb_id]) if opening_tb_id else {})
    comparative_sums = comparative_sums if comparative_sums is not None else (
        await tb_account_sums(db, tid, [comparative_tb_id]) if comparative_tb_id else {})

    def amount(sums, code, side):
        s = sums.get(code)
        if not s:
            return 0.0
        return (s["debit"] - s["credit"]) if side == "debit" else (s["credit"] - s["debit"])

    # group by sub_category if the user set one, else one row per account
    groups: dict = {}
    for m in mapping_rows:
        side = idx[m["line_key"]]["side"]
        key = m.get("sub_category") or f"{m['account_code']} — {m['account_name'] or m['account_code']}"
        g = groups.setdefault(key, {"key": key, "label": key, "closing": 0.0, "opening": 0.0, "comparative": 0.0})
        g["closing"] += amount(closing_sums, m["account_code"], side)
        if has_movement:
            g["opening"] += amount(opening_sums, m["account_code"], side)
        if has_comparative:
            g["comparative"] += amount(comparative_sums, m["account_code"], side)

    rows = []
    total_closing, total_opening, total_comparative = 0.0, 0.0, 0.0
    for g in sorted(groups.values(), key=lambda x: x["label"]):
        row = {"key": g["key"], "label": g["label"], "closing": round(g["closing"], 2)}
        total_closing += g["closing"]
        if has_movement:
            row["opening"] = round(g["opening"], 2)
            row["movement"] = round(g["closing"] - g["opening"], 2)
            total_opening += g["opening"]
        if has_comparative:
            row["comparative"] = round(g["comparative"], 2)
            total_comparative += g["comparative"]
        rows.append(row)

    total = {"closing": round(total_closing, 2)}
    if has_movement:
        total["opening"] = round(total_opening, 2)
        total["movement"] = round(total_closing - total_opening, 2)
    if has_comparative:
        total["comparative"] = round(total_comparative, 2)

    return {"schedule_key": schedule_key, "label": sch_label, "has_movement": has_movement,
            "has_comparative": has_comparative, "rows": rows, "total": total}


async def upsert_mapping_row(db, tid: str, user_email: str, new_id, *, format_type: str, account_code: str,
                              account_name: str = "", sub_category: str = "", line_key: str,
                              mapping_id: str = "") -> dict:
    """Validates line_key against the catalog and upserts one mapping row.
    Shared by the REST endpoint and the AI assistant's confirm flow."""
    validate_format(format_type)
    account_code = (account_code or "").strip()
    line_key = (line_key or "").strip()
    if not account_code:
        raise HTTPException(400, "account_code required")
    idx = line_index(format_type, "balance_sheet")
    idx.update(line_index(format_type, "profit_loss"))
    info = idx.get(line_key)
    if not info:
        raise HTTPException(400, f"Unknown line_key '{line_key}' for format '{format_type}'")
    doc = {
        "id": mapping_id or new_id(),
        "tenant_id": tid,
        "format_type": format_type,
        "account_code": account_code,
        "account_name": (account_name or "").strip(),
        "sub_category": (sub_category or "").strip(),
        "section_key": info["section_key"],
        "line_key": line_key,
        "updated_at": _iso_now(),
        "updated_by": user_email,
    }
    await db.fin_schedule3_mapping.update_one(
        {"tenant_id": tid, "format_type": format_type, "account_code": account_code},
        {"$set": doc}, upsert=True)
    return doc


def register(api: APIRouter, db, get_current_user, *, new_id) -> None:

    # ===== Catalog ============================================================
    @api.get("/epbcs/fin-reports/formats")
    async def list_formats(user: dict = Depends(get_current_user)):
        return [{"key": k, "label": v["label"]} for k, v in SCHEDULE3_CATALOG.items()]

    @api.get("/epbcs/fin-reports/catalog")
    async def catalog(format_type: str = "standard", statement: str = "balance_sheet",
                       user: dict = Depends(get_current_user)):
        validate_format(format_type)
        if statement not in ("balance_sheet", "profit_loss"):
            raise HTTPException(400, "statement must be balance_sheet or profit_loss")
        return get_statement_catalog(format_type, statement)

    # ===== Account mapping =====================================================
    @api.get("/epbcs/fin-reports/mapping")
    async def list_mapping(format_type: str = "standard", user: dict = Depends(get_current_user)):
        validate_format(format_type)
        rows = await db.fin_schedule3_mapping.find(
            {"tenant_id": _tid(user), "format_type": format_type}, {"_id": 0}
        ).sort("account_code", 1).to_list(5000)
        return rows

    @api.post("/epbcs/fin-reports/mapping")
    async def upsert_mapping(body: dict = Body(...), user: dict = Depends(get_current_user)):
        await require_admin(db, user)
        return await upsert_mapping_row(
            db, _tid(user), user.get("email", ""), new_id,
            format_type=(body.get("format_type") or "standard").strip(),
            account_code=body.get("account_code") or "",
            account_name=body.get("account_name") or "",
            sub_category=body.get("sub_category") or "",
            line_key=body.get("line_key") or "",
            mapping_id=body.get("id") or "")

    @api.delete("/epbcs/fin-reports/mapping/{mapping_id}")
    async def delete_mapping(mapping_id: str, user: dict = Depends(get_current_user)):
        await require_admin(db, user)
        r = await db.fin_schedule3_mapping.delete_one({"id": mapping_id, "tenant_id": _tid(user)})
        if r.deleted_count == 0:
            raise HTTPException(404, "Mapping not found")
        return {"ok": True}

    @api.post("/epbcs/fin-reports/mapping/bulk-upload")
    async def bulk_upload_mapping(file: UploadFile = File(...), format_type: str = _Form("standard"),
                                   user: dict = Depends(get_current_user)):
        await require_admin(db, user)
        validate_format(format_type)
        tid = _tid(user)
        idx = line_index(format_type, "balance_sheet")
        idx.update(line_index(format_type, "profit_loss"))
        data = await file.read()
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            # Read the "Mapping" sheet by name, not whichever sheet Excel
            # happened to leave "active" (e.g. if the user last clicked the
            # "Valid line_key values" reference tab before saving, that sheet
            # becomes active and would otherwise be read instead, silently
            # producing zero real mapping rows).
            ws = wb["Mapping"] if "Mapping" in wb.sheetnames else wb.active
            rows = list(ws.iter_rows(min_row=2, values_only=True))
        except Exception:
            raise HTTPException(400, "Could not read the file — upload the .xlsx mapping template")

        def _cell_str(v):
            """Normalises an openpyxl cell value to text — in particular an
            account code typed into a numeric-formatted Excel cell comes back
            as a float (e.g. 101010101.0), which must not grow a trailing
            '.0' that would never match the real account code."""
            if v is None:
                return ""
            if isinstance(v, float) and v.is_integer():
                return str(int(v))
            return str(v).strip()

        created, updated, errors = 0, 0, []
        rows_with_data = 0
        for i, r in enumerate(rows, start=2):
            if not r or not _cell_str(r[0]):
                continue
            rows_with_data += 1
            account_code = _cell_str(r[0])
            account_name = _cell_str(r[1] if len(r) > 1 else None)
            line_key = _cell_str(r[2] if len(r) > 2 else None)
            sub_category = _cell_str(r[3]) if len(r) > 3 else ""
            info = idx.get(line_key)
            if not info:
                errors.append({"row": i, "error": f"Unknown line_key '{line_key}' for account '{account_code}'"})
                continue
            existing = await db.fin_schedule3_mapping.find_one(
                {"tenant_id": tid, "format_type": format_type, "account_code": account_code}, {"id": 1})
            doc = {
                "id": existing["id"] if existing else new_id(),
                "tenant_id": tid, "format_type": format_type,
                "account_code": account_code, "account_name": account_name, "sub_category": sub_category,
                "section_key": info["section_key"], "line_key": line_key,
                "updated_at": _iso_now(), "updated_by": user.get("email", ""),
            }
            await db.fin_schedule3_mapping.update_one(
                {"tenant_id": tid, "format_type": format_type, "account_code": account_code},
                {"$set": doc}, upsert=True)
            updated += 1 if existing else 0
            created += 0 if existing else 1
        if rows_with_data == 0:
            raise HTTPException(
                400,
                "No account rows were found in this file — make sure the data is on the "
                "'Mapping' sheet (the first sheet in the downloaded template), starting at row 2, "
                "with an account code in column A.",
            )
        return {"created": created, "updated": updated, "failed": len(errors), "errors": errors[:100]}

    @api.get("/epbcs/fin-reports/mapping/template")
    async def mapping_template(format_type: str = "standard", user: dict = Depends(get_current_user)):
        validate_format(format_type)
        wb = Workbook()
        ws = wb.active
        ws.title = "Mapping"
        headers = ["account_code", "account_name", "line_key", "sub_category (optional)"]
        for i, h in enumerate(headers, start=1):
            c = ws.cell(row=1, column=i, value=h)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="0B1E3F")
        ws2 = wb.create_sheet("Valid line_key values")
        ws2.append(["statement", "section", "line_key", "label"])
        for statement in ("balance_sheet", "profit_loss"):
            for sec in get_statement_catalog(format_type, statement):
                for ln in sec["lines"]:
                    ws2.append([statement, sec["label"], ln["key"], ln["label"]])
        return _wb_response(wb, f"schedule3_mapping_template_{format_type}.xlsx")

    @api.get("/epbcs/fin-reports/unmapped")
    async def unmapped_accounts(tb_id: str, format_type: str = "standard",
                                 user: dict = Depends(get_current_user)):
        validate_format(format_type)
        tid = _tid(user)
        tb = await db.epm_trial_balances.find_one({"id": tb_id, "tenant_id": tid})
        if not tb:
            raise HTTPException(404, "Trial balance not found")
        codes = [c for c in await db.epm_trial_balance_lines.distinct(
            "account", {"tb_id": tb_id, "tenant_id": tid}) if c]
        mapped_all = set(await db.fin_schedule3_mapping.distinct(
            "account_code", {"tenant_id": tid, "format_type": format_type}))
        return {"unmapped": sorted(c for c in codes if c not in mapped_all),
                "total_accounts": len(codes),
                "mapped_count": len([c for c in codes if c in mapped_all])}

    # ===== Statements ==========================================================
    @api.post("/epbcs/fin-reports/balance-sheet")
    async def balance_sheet(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        format_type = (body.get("format_type") or "standard").strip()
        tb_id = (body.get("tb_id") or "").strip()
        validate_format(format_type)
        if not tb_id:
            raise HTTPException(400, "tb_id required")
        tb = await db.epm_trial_balances.find_one({"id": tb_id, "tenant_id": tid}, {"_id": 0})
        if not tb:
            raise HTTPException(404, "Trial balance not found")
        # Auto-resolve Comparative (same period, prior year) and Movement
        # (immediately preceding month) from the same ledger — no manual
        # picker, just whatever Trial Balances already exist for it.
        comparative_tb = await _find_sibling_tb(db, tid, tb["ledger_id"], _prior_year_period(tb["period"]))
        movement_tb = await _find_sibling_tb(db, tid, tb["ledger_id"], _prior_month_period(tb["period"]))
        data = await build_statement(
            db, tid, format_type, "balance_sheet", [tb_id],
            compare_tb_ids=[comparative_tb["id"]] if comparative_tb else None,
            movement_tb_ids=[movement_tb["id"]] if movement_tb else None)
        data["tb"] = tb
        data["comparative_tb"] = comparative_tb
        data["movement_tb"] = movement_tb
        return data

    @api.post("/epbcs/fin-reports/profit-loss")
    async def profit_loss(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        format_type = (body.get("format_type") or "standard").strip()
        tb_ids = body.get("tb_ids") or []
        validate_format(format_type)
        if not tb_ids:
            raise HTTPException(400, "tb_ids required (one or more Trial Balance periods)")
        tbs = await db.epm_trial_balances.find(
            {"id": {"$in": tb_ids}, "tenant_id": tid}, {"_id": 0}).sort("period", 1).to_list(500)
        if not tbs:
            raise HTTPException(404, "No matching trial balances found")
        # Comparative/Movement only make sense when every selected period has
        # a same-ledger sibling TB a year back / a month back — if even one
        # period is missing its sibling, we show "—" rather than a partial,
        # misleading comparison.
        ledger_id = tbs[0]["ledger_id"]
        comparative_tbs = [await _find_sibling_tb(db, tid, ledger_id, _prior_year_period(t["period"])) for t in tbs]
        movement_tbs = [await _find_sibling_tb(db, tid, ledger_id, _prior_month_period(t["period"])) for t in tbs]
        comparative_tb_ids = [t["id"] for t in comparative_tbs if t] if all(comparative_tbs) else None
        movement_tb_ids = [t["id"] for t in movement_tbs if t] if all(movement_tbs) else None
        data = await build_statement(
            db, tid, format_type, "profit_loss", [t["id"] for t in tbs],
            compare_tb_ids=comparative_tb_ids, movement_tb_ids=movement_tb_ids)
        data["tbs"] = tbs
        return data

    @api.get("/epbcs/fin-reports/balance-sheet/export")
    async def export_balance_sheet(tb_id: str, format_type: str = "standard",
                                    user: dict = Depends(get_current_user)):
        data = await balance_sheet(body={"tb_id": tb_id, "format_type": format_type}, user=user)
        tb = data["tb"]
        titles = {"standard": "Schedule III Balance Sheet", "banking": "Balance Sheet (Banking Format)",
                  "ind_as": "Balance Sheet (Ind AS Schedule III)"}
        title = titles.get(format_type, "Balance Sheet")
        wb = wb_schedule3(data, title, {"Ledger": tb.get("ledger_name", ""), "Period": tb.get("period", ""),
                                         "Currency": tb.get("currency", ""), "Format": format_type.title()})
        return _wb_response(wb, f"Balance_Sheet_{tb.get('period', '')}.xlsx")

    @api.get("/epbcs/fin-reports/profit-loss/export")
    async def export_profit_loss(tb_ids: str, format_type: str = "standard",
                                  user: dict = Depends(get_current_user)):
        ids = [x for x in tb_ids.split(",") if x]
        data = await profit_loss(body={"tb_ids": ids, "format_type": format_type}, user=user)
        tbs = data["tbs"]
        periods = ", ".join(t["period"] for t in tbs)
        titles = {"standard": "Schedule III Profit & Loss", "banking": "Profit & Loss (Banking Format)",
                  "ind_as": "Statement of Profit & Loss (Ind AS Schedule III)"}
        title = titles.get(format_type, "Profit & Loss")
        wb = wb_schedule3(data, title, {"Ledger": tbs[0].get("ledger_name", "") if tbs else "",
                                         "Periods": periods, "Format": format_type.title()})
        return _wb_response(wb, f"Profit_and_Loss_{tbs[0].get('period', '') if tbs else ''}.xlsx")

    # ===== Supporting schedules (Phase 2) =====================================
    @api.get("/epbcs/fin-reports/schedules")
    async def list_schedules(format_type: str = "standard", user: dict = Depends(get_current_user)):
        validate_format(format_type)
        return [{"key": k, "label": v["label"], "line_keys": v["line_keys"][format_type]}
                for k, v in SUPPORTING_SCHEDULES.items() if v["line_keys"].get(format_type)]

    @api.post("/epbcs/fin-reports/schedule-detail")
    async def schedule_detail(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        format_type = (body.get("format_type") or "standard").strip()
        schedule_key = (body.get("schedule_key") or "").strip()
        closing_tb_id = (body.get("closing_tb_id") or "").strip()
        opening_tb_id = (body.get("opening_tb_id") or "").strip()
        validate_format(format_type)
        if not closing_tb_id:
            raise HTTPException(400, "closing_tb_id required")
        if opening_tb_id and opening_tb_id == closing_tb_id:
            raise HTTPException(400, "Opening and Closing Trial Balance must be different periods")
        closing_tb = await db.epm_trial_balances.find_one({"id": closing_tb_id, "tenant_id": tid}, {"_id": 0})
        if not closing_tb:
            raise HTTPException(404, "Closing Trial Balance not found")
        opening_tb = None
        if opening_tb_id:
            opening_tb = await db.epm_trial_balances.find_one({"id": opening_tb_id, "tenant_id": tid}, {"_id": 0})
            if not opening_tb:
                raise HTTPException(404, "Opening Trial Balance not found")
        # Auto-resolve Comparative (same closing period, prior year) from the
        # same ledger — same auto behaviour as the face statements.
        comparative_tb = await _find_sibling_tb(db, tid, closing_tb["ledger_id"], _prior_year_period(closing_tb["period"]))
        comparative_tb_id = comparative_tb["id"] if comparative_tb else ""
        data = await build_schedule_detail(db, tid, schedule_key, format_type, closing_tb_id, opening_tb_id, comparative_tb_id)
        data["closing_tb"] = closing_tb
        data["opening_tb"] = opening_tb
        data["comparative_tb"] = comparative_tb
        return data

    @api.get("/epbcs/fin-reports/schedule-detail/export")
    async def export_schedule_detail(schedule_key: str, closing_tb_id: str, format_type: str = "standard",
                                      opening_tb_id: str = "", user: dict = Depends(get_current_user)):
        data = await schedule_detail(body={"schedule_key": schedule_key, "closing_tb_id": closing_tb_id,
                                            "opening_tb_id": opening_tb_id, "format_type": format_type}, user=user)
        closing_tb = data["closing_tb"]
        meta = {"Ledger": closing_tb.get("ledger_name", ""), "As On": _fmt_as_on(closing_tb.get("period", "")),
                "Format": format_type.title()}
        if data.get("opening_tb"):
            meta["Opening Period"] = data["opening_tb"].get("period", "")
        if data.get("comparative_tb"):
            meta["Comparative Period"] = data["comparative_tb"].get("period", "")
        wb = wb_schedule_detail(data, f"Schedule — {data['label']}", meta)
        return _wb_response(wb, f"Schedule_{data['label'].replace(' ', '_')}_{closing_tb.get('period', '')}.xlsx")

    # ===== Convenience TB quick-upload (writes into the EPM TB collections) ===
    @api.post("/epbcs/fin-reports/tb-quick-upload")
    async def tb_quick_upload(file: UploadFile = File(...), ledger_id: str = _Form(...),
                               period: str = _Form(...), currency: str = _Form(""),
                               tb_type: str = _Form("period"),
                               user: dict = Depends(get_current_user)):
        """Upload a Trial Balance file directly from the Financial Statements
        screen. Writes into the exact same ``epm_trial_balances`` /
        ``epm_trial_balance_lines`` collections the EPM module uses, so the
        same TB is immediately visible there too.

        ``tb_type='opening_balance'`` marks a one-time baseline period (e.g.
        the very first month before this ledger started getting monthly
        closing Trial Balances) — purely a label so it's shown distinctly
        in TB pickers; every month after it is uploaded exactly as before.
        """
        await require_admin(db, user)
        if tb_type not in ("period", "opening_balance"):
            raise HTTPException(400, "tb_type must be 'period' or 'opening_balance'")
        tid = _tid(user)
        ledger = await db.epm_ledgers.find_one({"id": ledger_id, "tenant_id": tid})
        if not ledger:
            raise HTTPException(400, "Unknown ledger_id")
        data = await file.read()
        name = (file.filename or "").lower()
        lines = []
        if name.endswith(".csv"):
            text = data.decode("utf-8-sig", errors="ignore")
            reader = csv.DictReader(io.StringIO(text))
            if not reader.fieldnames:
                raise HTTPException(400, "Empty file")
            reader.fieldnames = [str(c or "").strip().lower().replace(" ", "_") for c in reader.fieldnames]
            for row in reader:
                lines.append({k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()})
        else:
            try:
                ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
            except Exception:
                raise HTTPException(400, "Could not read the file — upload a .csv or .xlsx Trial Balance")
            header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
            cols = [str(c or "").strip().lower().replace(" ", "_") for c in header_row]
            for row in ws.iter_rows(min_row=2, values_only=True):
                if not any(row):
                    continue
                lines.append({c: row[i] if i < len(row) else "" for i, c in enumerate(cols)})
        norm_lines = []
        for row_num, l in enumerate(lines, start=2):
            account = str(l.get("account", "")).strip()
            if not account:
                continue
            try:
                debit = float(l.get("debit", 0) or 0)
                credit = float(l.get("credit", 0) or 0)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Row {row_num}: debit/credit must be numbers (account '{account}')")
            norm_lines.append({
                "company": l.get("company", ""), "cost_center": l.get("cost_center", ""),
                "intercompany": l.get("intercompany", ""), "account": account,
                "sub_account": l.get("sub_account", ""),
                "description": l.get("description") or l.get("account_name") or "",
                "debit": debit, "credit": credit,
            })
        if not norm_lines:
            raise HTTPException(400, "No usable rows found — columns must include account, debit, credit")
        tb_id = new_id()
        total_dr = sum(l["debit"] for l in norm_lines)
        total_cr = sum(l["credit"] for l in norm_lines)
        header = {
            "id": tb_id, "tenant_id": tid, "ledger_id": ledger_id, "ledger_name": ledger["name"],
            "period": period, "currency": currency or ledger["currency"], "source": "csv", "tb_type": tb_type,
            "line_count": len(norm_lines), "total_debit": total_dr, "total_credit": total_cr,
            "balanced": abs(total_dr - total_cr) < 0.01,
            "uploaded_at": _iso_now(), "uploaded_by": user.get("email", ""),
        }
        await db.epm_trial_balances.update_one({"id": tb_id, "tenant_id": tid}, {"$set": header}, upsert=True)
        await db.epm_trial_balance_lines.insert_many([
            {"id": new_id(), "tenant_id": tid, "tb_id": tb_id, **l} for l in norm_lines])
        return header

    # ===== Ledger Consolidation ================================================
    # Combine two or more existing ledgers' Trial Balances for the same
    # period into one Schedule III view, while every ledger keeps reporting
    # on its own exactly as before. Same-currency ledgers sum directly
    # (rate 1.0); different-currency ledgers need an FX rate supplied by
    # the caller. No eliminations here — that's a separate EPM concept;
    # this is a straight combined balance, as asked for.
    async def _consolidated_sums(tid: str, ledger_ids: list, periods: list, target_currency: str, fx_rates: dict):
        sums: dict = {}
        legs = []
        for lid in ledger_ids:
            ledger = await db.epm_ledgers.find_one({"id": lid, "tenant_id": tid}, {"_id": 0})
            if not ledger:
                raise HTTPException(400, f"Unknown ledger_id '{lid}'")
            rate = 1.0 if ledger["currency"] == target_currency else float(fx_rates.get(ledger["currency"], 0) or 0)
            if rate <= 0:
                raise HTTPException(400, f"Missing FX rate for {ledger['currency']} \u2192 {target_currency} (ledger '{ledger['name']}')")
            for period in periods:
                tb = await _find_sibling_tb(db, tid, lid, period)
                legs.append({"ledger_id": lid, "ledger_name": ledger["name"], "currency": ledger["currency"],
                             "period": period, "rate": rate, "found": bool(tb)})
                if not tb:
                    continue
                tb_sums = await tb_account_sums(db, tid, [tb["id"]])
                for code, s in tb_sums.items():
                    row = sums.setdefault(code, {"debit": 0.0, "credit": 0.0, "description": s.get("description", "")})
                    row["debit"] += s["debit"] * rate
                    row["credit"] += s["credit"] * rate
        return sums, legs

    @api.post("/epbcs/fin-reports/consolidated-balance-sheet")
    async def consolidated_balance_sheet(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        format_type = (body.get("format_type") or "standard").strip()
        ledger_ids = list(dict.fromkeys(body.get("ledger_ids") or []))
        period = (body.get("period") or "").strip()
        target_currency = (body.get("target_currency") or "").strip().upper()
        fx_rates = body.get("fx_rates") or {}
        validate_format(format_type)
        if len(ledger_ids) < 2:
            raise HTTPException(400, "Select at least 2 distinct ledgers to consolidate")
        if not period or not target_currency:
            raise HTTPException(400, "period and target_currency required")
        sums, legs = await _consolidated_sums(tid, ledger_ids, [period], target_currency, fx_rates)
        if not any(l["found"] for l in legs):
            raise HTTPException(404, f"No ledger has a Trial Balance for period {period}")
        data = await build_statement(db, tid, format_type, "balance_sheet", sums_override=sums)
        data["tb"] = {"ledger_name": " + ".join(dict.fromkeys(l["ledger_name"] for l in legs)), "period": period,
                      "currency": target_currency}
        data["legs"] = legs
        return data

    @api.post("/epbcs/fin-reports/consolidated-schedule-detail")
    async def consolidated_schedule_detail(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """Supporting-schedule drill-down for a consolidated view — same
        idea as /epbcs/fin-reports/schedule-detail but fed by the combined,
        FX-converted sums of two or more ledgers instead of one Trial
        Balance, so a consolidated Balance Sheet/P&L line can be broken
        down into its underlying accounts exactly like a normal statement."""
        tid = _tid(user)
        format_type = (body.get("format_type") or "standard").strip()
        ledger_ids = list(dict.fromkeys(body.get("ledger_ids") or []))
        periods = body.get("periods") or []
        schedule_key = (body.get("schedule_key") or "").strip()
        target_currency = (body.get("target_currency") or "").strip().upper()
        fx_rates = body.get("fx_rates") or {}
        validate_format(format_type)
        if len(ledger_ids) < 2:
            raise HTTPException(400, "Select at least 2 distinct ledgers to consolidate")
        if not periods or not target_currency or not schedule_key:
            raise HTTPException(400, "periods, target_currency and schedule_key required")
        sums, legs = await _consolidated_sums(tid, ledger_ids, periods, target_currency, fx_rates)
        if not any(l["found"] for l in legs):
            raise HTTPException(404, "No ledger has a Trial Balance for the selected period(s)")
        data = await build_schedule_detail(db, tid, schedule_key, format_type, closing_sums=sums)
        data["tb"] = {"ledger_name": " + ".join(dict.fromkeys(l["ledger_name"] for l in legs)),
                      "period": ", ".join(periods), "currency": target_currency}
        data["legs"] = legs
        return data

    @api.post("/epbcs/fin-reports/consolidated-profit-loss")
    async def consolidated_profit_loss(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        format_type = (body.get("format_type") or "standard").strip()
        ledger_ids = list(dict.fromkeys(body.get("ledger_ids") or []))
        periods = body.get("periods") or []
        target_currency = (body.get("target_currency") or "").strip().upper()
        fx_rates = body.get("fx_rates") or {}
        validate_format(format_type)
        if len(ledger_ids) < 2:
            raise HTTPException(400, "Select at least 2 distinct ledgers to consolidate")
        if not periods or not target_currency:
            raise HTTPException(400, "periods and target_currency required")
        sums, legs = await _consolidated_sums(tid, ledger_ids, periods, target_currency, fx_rates)
        if not any(l["found"] for l in legs):
            raise HTTPException(404, "No ledger has a Trial Balance for the selected period(s)")
        data = await build_statement(db, tid, format_type, "profit_loss", sums_override=sums)
        data["tbs"] = [{"ledger_name": " + ".join(dict.fromkeys(l["ledger_name"] for l in legs)),
                        "period": ", ".join(periods), "currency": target_currency}]
        data["legs"] = legs
        return data

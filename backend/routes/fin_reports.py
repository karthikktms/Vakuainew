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
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, File, Form as _Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from fin_reports_catalog import (
    SCHEDULE3_CATALOG, SUPPORTING_SCHEDULES, get_statement_catalog, line_index, schedule_line_keys,
)
from epbcs_excel import wb_schedule3, wb_schedule_detail


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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


async def build_statement(db, tid: str, format_type: str, statement: str, tb_ids: list) -> dict:
    sections_catalog = get_statement_catalog(format_type, statement)
    if not sections_catalog:
        raise HTTPException(400, "Unknown format_type/statement combination")
    sums = await tb_account_sums(db, tid, tb_ids)
    mapping_rows = await db.fin_schedule3_mapping.find(
        {"tenant_id": tid, "format_type": format_type}, {"_id": 0}).to_list(5000)
    acct_to_line = {m["account_code"]: m["line_key"] for m in mapping_rows}
    idx = line_index(format_type, statement)

    # line_key -> running amount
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

    sections_out = []
    group_totals: dict = {}
    for sec in sections_catalog:
        rows = [{"key": ln["key"], "label": ln["label"], "amount": round(line_amounts.get(ln["key"], 0.0), 2)}
                for ln in sec["lines"]]
        total = round(sum(r["amount"] for r in rows), 2)
        sections_out.append({"key": sec["key"], "label": sec["label"], "group": sec["group"],
                              "rows": rows, "total": total})
        group_totals[sec["group"]] = group_totals.get(sec["group"], 0.0) + total

    if unmapped_accounts:
        unmapped_total = round(unmapped_total, 2)
        group_totals["unmapped"] = unmapped_total
        sections_out.append({"key": "unmapped", "label": "Unmapped Accounts", "group": "unmapped",
                              "rows": [{"key": "unmapped", "label": f"{len(unmapped_accounts)} account(s) without a Schedule III mapping",
                                         "amount": unmapped_total}],
                              "total": unmapped_total})

    liabilities_labels = {"standard": "Total Equity and Liabilities", "banking": "Total Capital and Liabilities",
                           "ind_as": "Total Liabilities"}
    expenses_labels = {"standard": "Total Expenses", "banking": "Total Expenditure", "ind_as": "Total Expenses"}
    if statement == "balance_sheet":
        left = round(group_totals.get("liabilities", 0.0) + group_totals.get("unmapped", 0.0), 2)
        right = round(group_totals.get("assets", 0.0), 2)
        grand_totals = [[liabilities_labels.get(format_type, "Total Liabilities"), left],
                        ["Total Assets", right]]
        balanced = abs(left - right) < 0.5
    else:
        income = round(group_totals.get("income", 0.0), 2)
        expenses = round(group_totals.get("expenses", 0.0) + group_totals.get("unmapped", 0.0), 2)
        net = round(income - expenses, 2)
        grand_totals = [["Total Income", income], [expenses_labels.get(format_type, "Total Expenses"), expenses],
                        ["Net Profit / (Loss)", net]]
        balanced = True

    return {"format_type": format_type, "statement": statement, "sections": sections_out,
            "grand_totals": grand_totals, "balanced": balanced,
            "unmapped_accounts": unmapped_accounts}


async def build_schedule_detail(db, tid: str, schedule_key: str, format_type: str,
                                 closing_tb_id: str, opening_tb_id: str = "") -> dict:
    line_keys = schedule_line_keys(schedule_key, format_type)
    if not line_keys:
        raise HTTPException(400, f"Unknown schedule '{schedule_key}' for format '{format_type}'")
    sch_label = SUPPORTING_SCHEDULES[schedule_key]["label"]
    idx = line_index(format_type, "balance_sheet")
    idx.update(line_index(format_type, "profit_loss"))

    mapping_rows = await db.fin_schedule3_mapping.find(
        {"tenant_id": tid, "format_type": format_type, "line_key": {"$in": line_keys}},
        {"_id": 0}).to_list(5000)
    if not mapping_rows:
        return {"schedule_key": schedule_key, "label": sch_label, "has_movement": bool(opening_tb_id),
                "rows": [], "total": {"closing": 0.0}}

    closing_sums = await tb_account_sums(db, tid, [closing_tb_id])
    opening_sums = await tb_account_sums(db, tid, [opening_tb_id]) if opening_tb_id else {}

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
        g = groups.setdefault(key, {"key": key, "label": key, "closing": 0.0, "opening": 0.0})
        g["closing"] += amount(closing_sums, m["account_code"], side)
        if opening_tb_id:
            g["opening"] += amount(opening_sums, m["account_code"], side)

    rows = []
    total_closing, total_opening = 0.0, 0.0
    for g in sorted(groups.values(), key=lambda x: x["label"]):
        row = {"key": g["key"], "label": g["label"], "closing": round(g["closing"], 2)}
        total_closing += g["closing"]
        if opening_tb_id:
            row["opening"] = round(g["opening"], 2)
            row["movement"] = round(g["closing"] - g["opening"], 2)
            total_opening += g["opening"]
        rows.append(row)

    total = {"closing": round(total_closing, 2)}
    if opening_tb_id:
        total["opening"] = round(total_opening, 2)
        total["movement"] = round(total_closing - total_opening, 2)

    return {"schedule_key": schedule_key, "label": sch_label, "has_movement": bool(opening_tb_id),
            "rows": rows, "total": total}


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
            ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
            rows = list(ws.iter_rows(min_row=2, values_only=True))
        except Exception:
            raise HTTPException(400, "Could not read the file — upload the .xlsx mapping template")
        created, updated, errors = 0, 0, []
        for i, r in enumerate(rows, start=2):
            if not r or not r[0]:
                continue
            account_code = str(r[0]).strip()
            account_name = str(r[1] or "").strip()
            line_key = str(r[2] or "").strip()
            sub_category = str(r[3] or "").strip() if len(r) > 3 else ""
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
        data = await build_statement(db, tid, format_type, "balance_sheet", [tb_id])
        data["tb"] = tb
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
        data = await build_statement(db, tid, format_type, "profit_loss", [t["id"] for t in tbs])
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
        data = await build_schedule_detail(db, tid, schedule_key, format_type, closing_tb_id, opening_tb_id)
        data["closing_tb"] = closing_tb
        data["opening_tb"] = opening_tb
        return data

    @api.get("/epbcs/fin-reports/schedule-detail/export")
    async def export_schedule_detail(schedule_key: str, closing_tb_id: str, format_type: str = "standard",
                                      opening_tb_id: str = "", user: dict = Depends(get_current_user)):
        data = await schedule_detail(body={"schedule_key": schedule_key, "closing_tb_id": closing_tb_id,
                                            "opening_tb_id": opening_tb_id, "format_type": format_type}, user=user)
        closing_tb = data["closing_tb"]
        meta = {"Ledger": closing_tb.get("ledger_name", ""), "Closing Period": closing_tb.get("period", ""),
                "Format": format_type.title()}
        if data.get("opening_tb"):
            meta["Opening Period"] = data["opening_tb"].get("period", "")
        wb = wb_schedule_detail(data, f"Schedule — {data['label']}", meta)
        return _wb_response(wb, f"Schedule_{data['label'].replace(' ', '_')}_{closing_tb.get('period', '')}.xlsx")

    # ===== Convenience TB quick-upload (writes into the EPM TB collections) ===
    @api.post("/epbcs/fin-reports/tb-quick-upload")
    async def tb_quick_upload(file: UploadFile = File(...), ledger_id: str = _Form(...),
                               period: str = _Form(...), currency: str = _Form(""),
                               user: dict = Depends(get_current_user)):
        """Upload a Trial Balance file directly from the Financial Statements
        screen. Writes into the exact same ``epm_trial_balances`` /
        ``epm_trial_balance_lines`` collections the EPM module uses, so the
        same TB is immediately visible there too."""
        await require_admin(db, user)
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
            "period": period, "currency": currency or ledger["currency"], "source": "csv",
            "line_count": len(norm_lines), "total_debit": total_dr, "total_credit": total_cr,
            "balanced": abs(total_dr - total_cr) < 0.01,
            "uploaded_at": _iso_now(), "uploaded_by": user.get("email", ""),
        }
        await db.epm_trial_balances.update_one({"id": tb_id, "tenant_id": tid}, {"$set": header}, upsert=True)
        await db.epm_trial_balance_lines.insert_many([
            {"id": new_id(), "tenant_id": tid, "tb_id": tb_id, **l} for l in norm_lines])
        return header

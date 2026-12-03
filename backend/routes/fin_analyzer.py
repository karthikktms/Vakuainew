"""Financial Analyzer — standalone module (separate from Schedule III Reports):
  - upload monthly data maintained outside Oracle Fusion (reuses the same
    Ledger/Trial Balance model Schedule III already uses)
  - variance (vs same period last year), movement (vs prior month) and
    ratio analysis, with an optional AI-generated narrative
  - drill down into live Oracle Fusion journal entries for a given account
  - reconcile a Trial Balance's mapped accounts against the live Oracle
    Fusion ledger balance for the same account/period
"""
import base64
import hashlib
from datetime import datetime, timezone

import httpx
from cryptography.fernet import Fernet
from fastapi import APIRouter, Body, Depends, HTTPException

from erp_agents_catalog import default_menus_for_role
from fin_reports_catalog import SCHEDULE3_CATALOG
from routes.fin_reports import (
    _find_sibling_tb, _prior_month_period, _prior_year_period, _tid,
    build_statement, validate_format,
)

_VERIFY_ORACLE_SSL = False
import os as _os  # noqa: E402
_VERIFY_ORACLE_SSL = _os.environ.get("ORACLE_VERIFY_SSL", "false").lower() in ("1", "true", "yes")

_MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _require_menu(user: dict) -> None:
    allowed = user.get("allowed_menus") or default_menus_for_role(user.get("role", "user"))
    if "fin_analyzer" not in allowed:
        raise HTTPException(403, "Financial Analyzer is not enabled for your account")



def _oracle_period(period: str) -> str:
    """'2026-09' -> 'Sep-26' — Oracle Fusion's AccountingPeriod display name."""
    y, m = period.split("-")
    return f"{_MONTH_ABBR[int(m) - 1]}-{y[2:]}"


def _compute_ratios(bs: dict, pl: dict) -> list[dict]:
    sec_by_key = {s["key"]: s for s in bs["sections"]}
    total_assets = next((g["amount"] for g in bs["grand_totals"] if g["label"] == "Total Assets"), 0.0)
    net_profit = next((g["amount"] for g in pl["grand_totals"] if "Net Profit" in g["label"]), 0.0)
    total_income = next((g["amount"] for g in pl["grand_totals"] if g["label"] == "Total Income"), 0.0)

    ratios = [
        {"key": "net_margin", "label": "Net Profit Margin", "formula": "Net Profit ÷ Total Income",
         "value": round(net_profit / total_income, 4) if total_income else None},
        {"key": "roa", "label": "Return on Assets (ROA)", "formula": "Net Profit ÷ Total Assets",
         "value": round(net_profit / total_assets, 4) if total_assets else None},
    ]

    has_split = all(k in sec_by_key for k in ("current_assets", "current_liabilities", "shareholders_funds"))
    if has_split:
        ca = sec_by_key["current_assets"]["total"]
        cl = sec_by_key["current_liabilities"]["total"]
        equity = sec_by_key["shareholders_funds"]["total"]
        total_liab = round(total_assets - equity, 2)
        ratios += [
            {"key": "current_ratio", "label": "Current Ratio", "formula": "Current Assets ÷ Current Liabilities",
             "value": round(ca / cl, 2) if cl else None},
            {"key": "working_capital", "label": "Working Capital", "formula": "Current Assets − Current Liabilities",
             "value": round(ca - cl, 2)},
            {"key": "debt_to_equity", "label": "Debt to Equity", "formula": "Total Liabilities ÷ Total Equity",
             "value": round(total_liab / equity, 2) if equity else None},
            {"key": "equity_ratio", "label": "Equity Ratio", "formula": "Total Equity ÷ Total Assets",
             "value": round(equity / total_assets, 4) if total_assets else None},
            {"key": "roe", "label": "Return on Equity (ROE)", "formula": "Net Profit ÷ Total Equity",
             "value": round(net_profit / equity, 4) if equity else None},
        ]
    else:
        ratios.append({"key": "liquidity_leverage", "label": "Liquidity & Leverage ratios", "formula": "",
                        "value": None, "unavailable": True,
                        "reason": "This format's catalog has no Current Assets/Liabilities or Equity split to compute these from."})
    return ratios


def _variance_lines(statement: dict, limit: int = 8) -> list[dict]:
    """Biggest movers vs the Comparative column, across every row of a built statement."""
    out = []
    for sec in statement["sections"]:
        for r in sec["rows"]:
            if r.get("comparative") is None:
                continue
            delta = round(r["amount"] - r["comparative"], 2)
            pct = round((delta / abs(r["comparative"])) * 100, 1) if r["comparative"] else None
            if delta == 0:
                continue
            out.append({"key": r["key"], "label": r["label"], "section": sec["label"],
                        "current": r["amount"], "comparative": r["comparative"], "delta": delta, "pct": pct})
    out.sort(key=lambda x: abs(x["delta"]), reverse=True)
    return out[:limit]


def _movement_lines(statement: dict, limit: int = 8) -> list[dict]:
    out = []
    for sec in statement["sections"]:
        for r in sec["rows"]:
            if r.get("movement") is None or r["movement"] == 0:
                continue
            out.append({"key": r["key"], "label": r["label"], "section": sec["label"],
                        "current": r["amount"], "movement": r["movement"]})
    out.sort(key=lambda x: abs(x["movement"]), reverse=True)
    return out[:limit]


def register(api: APIRouter, db, get_current_user, *, new_id, jwt_secret: str,
             emergent_key: str = "", oracle_base: str = "", oracle_user: str = "", oracle_pass: str = "") -> None:
    fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(jwt_secret.encode()).digest()))

    def dec_secret(token: str) -> str:
        if not token:
            return ""
        try:
            return fernet.decrypt(token.encode()).decode()
        except Exception:
            return ""

    async def _oracle_creds(user: dict):
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = (profile.get("oracle_base_url") or oracle_base).rstrip("/")
        return o_user, o_pass, o_base

    async def _settings(tid: str) -> dict:
        return await db.fin_analyzer_settings.find_one({"tenant_id": tid}, {"_id": 0}) or {
            "ledger_name": "", "currency": "USD", "coa_segments": 5, "account_segment_position": 3,
        }

    # ===== Settings (Oracle ledger name / chart-of-accounts shape for this tenant) =====
    @api.get("/fin-analyzer/settings")
    async def get_settings(user: dict = Depends(get_current_user)):
        _require_menu(user)
        return await _settings(_tid(user))

    @api.post("/fin-analyzer/settings")
    async def save_settings(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_menu(user)
        tid = _tid(user)
        doc = {
            "tenant_id": tid,
            "ledger_name": (body.get("ledger_name") or "").strip(),
            "currency": (body.get("currency") or "USD").strip().upper(),
            "coa_segments": int(body.get("coa_segments") or 5),
            "account_segment_position": int(body.get("account_segment_position") or 3),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        await db.fin_analyzer_settings.update_one({"tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    # ===== Variance / Movement / Ratio analysis =====
    @api.post("/fin-analyzer/analysis")
    async def analysis(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_menu(user)
        tid = _tid(user)
        format_type = (body.get("format_type") or "standard").strip()
        tb_id = (body.get("tb_id") or "").strip()
        validate_format(format_type)
        if not tb_id:
            raise HTTPException(400, "tb_id required")
        tb = await db.epm_trial_balances.find_one({"id": tb_id, "tenant_id": tid}, {"_id": 0})
        if not tb:
            raise HTTPException(404, "Trial balance not found")
        comparative_tb = await _find_sibling_tb(db, tid, tb["ledger_id"], _prior_year_period(tb["period"]))
        movement_tb = await _find_sibling_tb(db, tid, tb["ledger_id"], _prior_month_period(tb["period"]))
        compare_ids = [comparative_tb["id"]] if comparative_tb else None
        movement_ids = [movement_tb["id"]] if movement_tb else None

        bs = await build_statement(db, tid, format_type, "balance_sheet", [tb_id],
                                    compare_tb_ids=compare_ids, movement_tb_ids=movement_ids)
        pl = await build_statement(db, tid, format_type, "profit_loss", [tb_id],
                                    compare_tb_ids=compare_ids, movement_tb_ids=movement_ids)

        return {
            "tb": tb, "comparative_tb": comparative_tb, "movement_tb": movement_tb,
            "balance_sheet": bs, "profit_loss": pl,
            "ratios": _compute_ratios(bs, pl),
            "variance": {"balance_sheet": _variance_lines(bs), "profit_loss": _variance_lines(pl)},
            "movement": {"balance_sheet": _movement_lines(bs), "profit_loss": _movement_lines(pl)},
        }

    @api.post("/fin-analyzer/ai-insights")
    async def ai_insights(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_menu(user)
        if not emergent_key:
            raise HTTPException(400, "AI insights are not configured for this environment")
        a = body.get("analysis") or {}
        tb = a.get("tb") or {}
        prompt = (
            f"You are a financial analyst. Here is a Schedule III-style financial analysis for "
            f"{tb.get('ledger_name', 'this entity')}, period {tb.get('period', '')} "
            f"(format: {a.get('balance_sheet', {}).get('format_type', '')}).\n\n"
            f"Balance Sheet grand totals: {a.get('balance_sheet', {}).get('grand_totals')}\n"
            f"P&L grand totals: {a.get('profit_loss', {}).get('grand_totals')}\n"
            f"Ratios: {a.get('ratios')}\n"
            f"Biggest year-on-year variances (BS): {a.get('variance', {}).get('balance_sheet')}\n"
            f"Biggest year-on-year variances (P&L): {a.get('variance', {}).get('profit_loss')}\n"
            f"Biggest month-on-month movements (BS): {a.get('movement', {}).get('balance_sheet')}\n"
            f"Biggest month-on-month movements (P&L): {a.get('movement', {}).get('profit_loss')}\n\n"
            "In under 200 words, write a plain-English narrative covering: overall financial health, "
            "the 2-3 most important variances/movements and a plausible business reason for each, and "
            "what the ratios imply about liquidity/leverage/profitability. No headings, just prose."
        )
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        import uuid as _uuid
        chat = LlmChat(api_key=emergent_key, session_id=f"fin-analyzer-{_uuid.uuid4()}",
                        system_message="You are a concise, accurate financial analyst.").with_model("anthropic", "claude-sonnet-4-6")
        reply = await chat.send_message(UserMessage(text=prompt))
        return {"narrative": str(reply)}

    # ===== Oracle Fusion: journal drill-down =====
    @api.post("/fin-analyzer/journal-drilldown")
    async def journal_drilldown(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_menu(user)
        tid = _tid(user)
        account_code = (body.get("account_code") or "").strip()
        period = (body.get("period") or "").strip()
        if not account_code or not period:
            raise HTTPException(400, "account_code and period (YYYY-MM) required")
        o_user, o_pass, o_base = await _oracle_creds(user)
        if not (o_user and o_pass and o_base):
            raise HTTPException(400, "No Oracle Fusion connection — set up your Oracle Profile first")
        settings = await _settings(tid)
        oracle_period = _oracle_period(period)

        lines: list[dict] = []
        try:
            async with httpx.AsyncClient(timeout=20, verify=_VERIFY_ORACLE_SSL) as cx:
                batches_r = await cx.get(
                    f"{o_base}/fscmRestApi/resources/11.13.18.05/journalBatches",
                    auth=(o_user, o_pass), headers={"Accept": "application/json"},
                    params={"q": f"DefaultPeriodName='{oracle_period}'", "limit": 5, "onlyData": "true"})
                if batches_r.status_code in (401, 403):
                    raise HTTPException(400, "Oracle Fusion rejected these credentials — check your Oracle Profile")
                if batches_r.status_code >= 400:
                    raise HTTPException(502, f"Oracle Fusion error ({batches_r.status_code}) while listing journal batches")
                batches = (batches_r.json() or {}).get("items", [])

                for batch in batches[:5]:
                    jebatch_id = batch.get("JeBatchId")
                    if not jebatch_id:
                        continue
                    headers_r = await cx.get(
                        f"{o_base}/fscmRestApi/resources/11.13.18.05/journalBatches/{jebatch_id}/child/journalHeaders",
                        auth=(o_user, o_pass), headers={"Accept": "application/json"},
                        params={"limit": 10, "onlyData": "true"})
                    if headers_r.status_code >= 400:
                        continue
                    for h in (headers_r.json() or {}).get("items", [])[:10]:
                        header_id = h.get("journalHeadersUniqID") or h.get("JeHeaderId")
                        if not header_id:
                            continue
                        lines_r = await cx.get(
                            f"{o_base}/fscmRestApi/resources/11.13.18.05/journalBatches/{jebatch_id}/child/journalHeaders/{header_id}/child/journalLines",
                            auth=(o_user, o_pass), headers={"Accept": "application/json"},
                            params={"q": f"AccountCombination LIKE '%{account_code}%'", "limit": 20, "onlyData": "true"})
                        if lines_r.status_code >= 400:
                            continue
                        for ln in (lines_r.json() or {}).get("items", []):
                            lines.append({
                                "batch_name": batch.get("BatchName"), "journal_name": h.get("Name"),
                                "line_number": ln.get("JeLineNumber"), "description": ln.get("Description"),
                                "account_combination": ln.get("AccountCombination"),
                                "debit": ln.get("EnteredDr"), "credit": ln.get("EnteredCr"),
                                "currency": ln.get("CurrencyCode"),
                            })
                        if len(lines) >= 50:
                            break
                    if len(lines) >= 50:
                        break
        except httpx.TimeoutException:
            raise HTTPException(504, "Oracle Fusion did not respond in time")
        except httpx.ConnectError:
            raise HTTPException(502, "Could not reach Oracle Fusion — check the base URL in your Oracle Profile")

        return {"account_code": account_code, "period": period, "oracle_period": oracle_period,
                "lines": lines, "truncated": len(lines) >= 50,
                "ledger_name": settings.get("ledger_name", "")}

    # ===== Oracle Fusion: reconcile a Trial Balance's mapped accounts =====
    @api.post("/fin-analyzer/reconcile")
    async def reconcile(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_menu(user)
        tid = _tid(user)
        tb_id = (body.get("tb_id") or "").strip()
        format_type = (body.get("format_type") or "standard").strip()
        validate_format(format_type)
        if not tb_id:
            raise HTTPException(400, "tb_id required")
        tb = await db.epm_trial_balances.find_one({"id": tb_id, "tenant_id": tid}, {"_id": 0})
        if not tb:
            raise HTTPException(404, "Trial balance not found")
        settings = await _settings(tid)
        if not settings.get("ledger_name"):
            raise HTTPException(400, "Set the Oracle ledger name in Financial Analyzer settings first")
        o_user, o_pass, o_base = await _oracle_creds(user)
        if not (o_user and o_pass and o_base):
            raise HTTPException(400, "No Oracle Fusion connection — set up your Oracle Profile first")

        mapping_rows = await db.fin_schedule3_mapping.find(
            {"tenant_id": tid, "format_type": format_type}, {"_id": 0}).to_list(5000)
        tb_sums: dict[str, float] = {}
        async for ln in db.epm_trial_balance_lines.find({"tb_id": tb_id, "tenant_id": tid}, {"_id": 0}):
            tb_sums[ln["account"]] = tb_sums.get(ln["account"], 0.0) + float(ln.get("debit") or 0) - float(ln.get("credit") or 0)

        oracle_period = _oracle_period(tb["period"])
        segs = ["%"] * settings["coa_segments"]
        results = []
        try:
            async with httpx.AsyncClient(timeout=20, verify=_VERIFY_ORACLE_SSL) as cx:
                for m in mapping_rows[:100]:
                    code = m["account_code"]
                    combo_segs = list(segs)
                    combo_segs[settings["account_segment_position"] - 1] = code
                    combo = "-".join(combo_segs)
                    finder = (f"AccountBalanceFinder;accountCombination={combo},accountingPeriod={oracle_period},"
                              f"currency={settings['currency']},ledgerName={settings['ledger_name']},mode=Summary")
                    r = await cx.get(f"{o_base}/fscmRestApi/resources/11.13.18.05/ledgerBalances",
                                      auth=(o_user, o_pass), headers={"Accept": "application/json"},
                                      params={"finder": finder, "fields": "EndingBalance", "onlyData": "true"})
                    if r.status_code in (401, 403):
                        raise HTTPException(400, "Oracle Fusion rejected these credentials — check your Oracle Profile")
                    if r.status_code >= 400:
                        continue
                    items = (r.json() or {}).get("items", [])
                    oracle_balance = float(items[0]["EndingBalance"]) if items and items[0].get("EndingBalance") is not None else None
                    our_balance = round(tb_sums.get(code, 0.0), 2)
                    delta = round(our_balance - oracle_balance, 2) if oracle_balance is not None else None
                    results.append({
                        "account_code": code, "account_name": m.get("account_name", ""),
                        "our_balance": our_balance, "oracle_balance": oracle_balance,
                        "delta": delta, "matched": (delta is not None and abs(delta) < 0.5),
                    })
        except httpx.TimeoutException:
            raise HTTPException(504, "Oracle Fusion did not respond in time")
        except httpx.ConnectError:
            raise HTTPException(502, "Could not reach Oracle Fusion — check the base URL in your Oracle Profile")

        matched = sum(1 for r in results if r["matched"])
        return {"tb": tb, "results": results, "matched_count": matched,
                "mismatched_count": len(results) - matched, "checked_count": len(results)}

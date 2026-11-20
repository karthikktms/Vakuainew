"""EPM — Entity Consolidation module.

Collections (all tenant-tagged):
  epm_coa_structures      — chart of accounts definitions
  epm_segment_values      — member list per segment
  epm_ledgers             — ledger master (links to a COA + base currency)
  epm_trial_balances      — TB header (ledger, period, currency, source)
  epm_trial_balance_lines — TB detail (one row per segment combination)
  epm_consolidation_setup — rollup config (target currency, child ledgers)
  epm_elimination_rules   — IC pairs that cancel during consolidation
  epm_consolidation_runs  — output of a consolidation run
"""
from datetime import datetime, timezone
from typing import Optional
import hashlib
import re

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException

from oracle_epm_client import resolve_oracle_auth, fusion_get, fusion_get_all
from oracle_otbi import parse_report
from oracle_epm_client import _VERIFY_ORACLE_SSL
from oracle_bip_catalog import list_tb_reports
from epm_planning import compute_plan, FormulaError


# Per-account cache TTL (seconds). When the operator re-pulls a TB in
# per-account mode, accounts touched within this window are served from the
# previous TB row rather than re-fetched from Fusion. ``force_refresh=true`` in
# the body bypasses the cache.
_TB_CACHE_TTL_SECONDS = 60 * 60  # 1 hour


def _line_hash(line: dict) -> str:
    """Stable content hash of a TB line — same hash means the row didn't
    change since the last pull. We ignore mutable per-row metadata (id, tb_id,
    tenant_id) and hash only the financial-meaningful fields."""
    payload = "|".join(str(line.get(k, "")) for k in (
        "company", "cost_center", "intercompany", "account",
        "sub_account", "description", "debit", "credit",
    ))
    return hashlib.sha1(payload.encode()).hexdigest()


def _diff_lines(prev_lines: list[dict], new_lines: list[dict]) -> dict:
    """Compare two lists of TB lines and return a diff stat block.

    Keying: ``(company, cost_center, intercompany, account, sub_account)``.
    Returned dict::

        {new: int, changed: int, unchanged: int, removed: int}
    """
    def _key(l):
        return (l.get("company", ""), l.get("cost_center", ""),
                l.get("intercompany", ""), l.get("account", ""),
                l.get("sub_account", ""))
    prev = {_key(l): _line_hash(l) for l in prev_lines}
    new = {_key(l): _line_hash(l) for l in new_lines}
    new_count = sum(1 for k in new if k not in prev)
    changed = sum(1 for k in new if k in prev and prev[k] != new[k])
    unchanged = sum(1 for k in new if k in prev and prev[k] == new[k])
    removed = sum(1 for k in prev if k not in new)
    return {"new": new_count, "changed": changed,
            "unchanged": unchanged, "removed": removed}


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def register(api: APIRouter, db, get_current_user, *, new_id,
             jwt_secret: str = "",
             oracle_base: str = "",
             oracle_user: str = "",
             oracle_pass: str = "") -> None:

    # ===== Chart of Accounts =================================================
    @api.get("/epm/coa")
    async def list_coa(user: dict = Depends(get_current_user)):
        return await db.epm_coa_structures.find({"tenant_id": _tid(user)}, {"_id": 0}).to_list(500)

    @api.post("/epm/coa")
    async def upsert_coa(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """body: {id?, name, source ('manual'|'fusion'|'ebs'), segments:[{key,label,qualifier,order}]}"""
        if not body.get("name"):
            raise HTTPException(400, "name required")
        doc = {
            "id":         body.get("id") or new_id(),
            "tenant_id":  _tid(user),
            "name":       body["name"].strip(),
            "source":     body.get("source", "manual"),
            "segments":   body.get("segments", []),
            "updated_at": _iso_now(),
            "updated_by": user.get("email", ""),
        }
        await db.epm_coa_structures.update_one(
            {"id": doc["id"], "tenant_id": doc["tenant_id"]}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/coa/{coa_id}")
    async def delete_coa(coa_id: str, user: dict = Depends(get_current_user)):
        await db.epm_coa_structures.delete_one({"id": coa_id, "tenant_id": _tid(user)})
        await db.epm_segment_values.delete_many({"coa_id": coa_id, "tenant_id": _tid(user)})
        return {"ok": True}

    # ===== Segment Values ====================================================
    @api.get("/epm/coa/{coa_id}/values")
    async def list_segment_values(coa_id: str, user: dict = Depends(get_current_user)):
        return await db.epm_segment_values.find(
            {"tenant_id": _tid(user), "coa_id": coa_id}, {"_id": 0}).to_list(5000)

    @api.post("/epm/coa/{coa_id}/values")
    async def add_segment_value(coa_id: str, body: dict = Body(...),
                                 user: dict = Depends(get_current_user)):
        """body: {segment_key, code, description, parent_code?}"""
        doc = {
            "id":          body.get("id") or new_id(),
            "tenant_id":   _tid(user),
            "coa_id":      coa_id,
            "segment_key": body["segment_key"],
            "code":        body["code"],
            "description": body.get("description", ""),
            "parent_code": body.get("parent_code", ""),
            "created_at":  _iso_now(),
        }
        await db.epm_segment_values.update_one(
            {"tenant_id": doc["tenant_id"], "coa_id": coa_id,
             "segment_key": doc["segment_key"], "code": doc["code"]},
            {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/coa/{coa_id}/values/{value_id}")
    async def delete_segment_value(coa_id: str, value_id: str,
                                    user: dict = Depends(get_current_user)):
        await db.epm_segment_values.delete_one(
            {"id": value_id, "tenant_id": _tid(user), "coa_id": coa_id})
        return {"ok": True}

    # ===== Ledgers ===========================================================
    @api.get("/epm/ledgers")
    async def list_ledgers(user: dict = Depends(get_current_user)):
        return await db.epm_ledgers.find({"tenant_id": _tid(user)}, {"_id": 0}).to_list(500)

    @api.post("/epm/ledgers")
    async def upsert_ledger(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """body: {id?, name, coa_id, currency, company_code?, source}"""
        tid = _tid(user)
        name = body["name"].strip()
        if not body.get("id"):
            existing = await db.epm_ledgers.find_one(
                {"tenant_id": tid, "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}})
            if existing:
                raise HTTPException(400, f"A ledger named '{name}' already exists")
        doc = {
            "id":           body.get("id") or new_id(),
            "tenant_id":    tid,
            "name":         name,
            "coa_id":       body.get("coa_id", ""),
            "currency":     body.get("currency", "USD"),
            "company_code": body.get("company_code", ""),
            "source":       body.get("source", "manual"),
            "updated_at":   _iso_now(),
        }
        await db.epm_ledgers.update_one(
            {"id": doc["id"], "tenant_id": doc["tenant_id"]}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/ledgers/{ledger_id}")
    async def delete_ledger(ledger_id: str, user: dict = Depends(get_current_user)):
        await db.epm_ledgers.delete_one({"id": ledger_id, "tenant_id": _tid(user)})
        return {"ok": True}

    # ===== Trial Balances ====================================================
    @api.get("/epm/trial-balances")
    async def list_tbs(user: dict = Depends(get_current_user)):
        return await db.epm_trial_balances.find({"tenant_id": _tid(user)}, {"_id": 0}).sort("period", -1).to_list(500)

    @api.post("/epm/trial-balances")
    async def upsert_tb(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """body: {id?, ledger_id, period (YYYY-MM), currency, source ('csv'|'oracle'|'manual'), lines:[{...}]}"""
        tid = _tid(user)
        tb_id = body.get("id") or new_id()
        ledger = await db.epm_ledgers.find_one({"id": body["ledger_id"], "tenant_id": tid})
        if not ledger:
            raise HTTPException(400, "Unknown ledger_id")
        # Validate + normalise lines
        lines = body.get("lines", [])
        total_dr = sum(float(l.get("debit", 0) or 0) for l in lines)
        total_cr = sum(float(l.get("credit", 0) or 0) for l in lines)
        header = {
            "id":         tb_id,
            "tenant_id":  tid,
            "ledger_id":  body["ledger_id"],
            "ledger_name": ledger["name"],
            "period":     body["period"],
            "currency":   body.get("currency", ledger["currency"]),
            "source":     body.get("source", "manual"),
            "line_count": len(lines),
            "total_debit":  total_dr,
            "total_credit": total_cr,
            "balanced":   abs(total_dr - total_cr) < 0.01,
            "uploaded_at": _iso_now(),
            "uploaded_by": user.get("email", ""),
        }
        await db.epm_trial_balances.update_one(
            {"id": tb_id, "tenant_id": tid}, {"$set": header}, upsert=True)
        # Replace lines
        await db.epm_trial_balance_lines.delete_many({"tb_id": tb_id, "tenant_id": tid})
        if lines:
            await db.epm_trial_balance_lines.insert_many([{
                "id": new_id(), "tenant_id": tid, "tb_id": tb_id,
                "company":     l.get("company", ""),
                "cost_center": l.get("cost_center", ""),
                "intercompany": l.get("intercompany", ""),
                "account":     l.get("account", ""),
                "sub_account": l.get("sub_account", ""),
                "description": l.get("description", ""),
                "debit":  float(l.get("debit", 0) or 0),
                "credit": float(l.get("credit", 0) or 0),
            } for l in lines])
        return header

    @api.get("/epm/trial-balances/{tb_id}/lines")
    async def tb_lines(tb_id: str, user: dict = Depends(get_current_user)):
        return await db.epm_trial_balance_lines.find(
            {"tb_id": tb_id, "tenant_id": _tid(user)}, {"_id": 0}).to_list(50000)

    @api.delete("/epm/trial-balances/{tb_id}")
    async def delete_tb(tb_id: str, user: dict = Depends(get_current_user)):
        tid = _tid(user)
        await db.epm_trial_balances.delete_one({"id": tb_id, "tenant_id": tid})
        await db.epm_trial_balance_lines.delete_many({"tb_id": tb_id, "tenant_id": tid})
        return {"ok": True}

    # ===== Oracle Fusion live connector =======================================
    @api.get("/epm/oracle/bip-reports")
    async def list_bip_reports(
        q: str = "",
        root: str = "/Custom",
        depth: int = 3,
        user: dict = Depends(get_current_user),
    ):
        """Browse the operator's BI Publisher catalog and return reports whose
        name looks like a Trial Balance. The frontend uses this to populate
        the report-URL dropdown — so the operator picks instead of pasting.

        Query:
          q     — extra keyword filter applied after the default TB keywords.
          root  — catalog root to start from (default ``/Custom``).
          depth — max sub-folder depth (default 3).

        Returns ``{reports: [{name, absolute_path, run_url, last_modified, owner}]}``.
        On a fully fresh Fusion sandbox this typically returns 0–5 hits and
        completes in a few seconds. On a populated production catalog with
        hundreds of folders the walk is bounded at 200 folders.
        """
        base, u, p = await resolve_oracle_auth(
            db, user, jwt_secret=jwt_secret,
            env_base=oracle_base, env_user=oracle_user, env_pass=oracle_pass)
        kws = None
        if q.strip():
            # Lowercase, pad with spaces for the same word-boundary matching
            # the helper applies internally.
            extra = tuple(k.strip().lower() for k in q.split(",") if k.strip())
            from oracle_bip_catalog import DEFAULT_TB_KEYWORDS
            kws = DEFAULT_TB_KEYWORDS + extra
        try:
            import time
            start = time.monotonic()
            reports = await list_tb_reports(
                base, u, p, root_folder=root, max_depth=max(1, min(depth, 6)),
                keywords=kws, verify_ssl=_VERIFY_ORACLE_SSL)
            elapsed = round(time.monotonic() - start, 2)
        except HTTPException:
            raise
        return {"root": root, "depth": depth, "count": len(reports),
                "reports": reports, "elapsed_s": elapsed,
                "hint": ("Tip: if the dropdown is empty, drill in by setting "
                         "`root` to the folder where your TB report lives, "
                         "e.g. /Custom/Finance/Reports.")}

    @api.post("/epm/coa/pull-oracle")
    async def pull_coa_from_oracle(body: dict = Body(default={}),
                                    user: dict = Depends(get_current_user)):
        """Pull Chart of Accounts + Ledgers from Oracle Fusion (live).

        Calls two Fusion REST endpoints and joins them:
          GET ``/fscmRestApi/resources/11.13.18.05/chartOfAccountsLOV``
          GET ``/fscmRestApi/resources/11.13.18.05/ledgersLOV``

        For every Fusion chart of accounts we upsert an `epm_coa_structures`
        row, and for every Fusion ledger we upsert an `epm_ledgers` row linked
        to the matching COA. Records imported in a previous run are matched by
        their Oracle ``StructureInstanceId`` / ``LedgerId`` and updated in
        place — running this endpoint repeatedly is safe and idempotent.
        """
        tid = _tid(user)
        base, u, p = await resolve_oracle_auth(
            db, user, jwt_secret=jwt_secret,
            env_base=oracle_base, env_user=oracle_user, env_pass=oracle_pass)

        coa_path = (body or {}).get("coa_path") or "/fscmRestApi/resources/11.13.18.05/chartOfAccountsLOV"
        ledger_path = (body or {}).get("ledger_path") or "/fscmRestApi/resources/11.13.18.05/ledgersLOV"

        coas = await fusion_get_all(base, coa_path, auth=(u, p))
        ledgers = await fusion_get_all(base, ledger_path, auth=(u, p))

        default_segments = [
            {"key": "company",      "label": "Company",         "qualifier": "BS", "order": 1},
            {"key": "cost_center",  "label": "Cost Center",     "qualifier": "BS", "order": 2},
            {"key": "account",      "label": "Natural Account", "qualifier": "NA", "order": 3},
            {"key": "intercompany", "label": "Intercompany",    "qualifier": "IC", "order": 4},
            {"key": "sub_account",  "label": "Sub Account",     "qualifier": "BS", "order": 5},
        ]

        coa_by_external: dict[str, dict] = {}
        for it in coas:
            ext = str(it.get("StructureInstanceId") or it.get("StructureInstanceNumber") or "")
            name = (it.get("Name") or it.get("Description") or "").strip()
            if not ext or not name:
                continue
            existing = await db.epm_coa_structures.find_one(
                {"tenant_id": tid, "external_id": ext}, {"_id": 0})
            doc = {
                "id":           (existing or {}).get("id") or new_id(),
                "tenant_id":    tid,
                "name":         name,
                "external_id":  ext,
                "source":       "oracle",
                "segments":     (existing or {}).get("segments") or default_segments,
                "structure_code": it.get("StructureInstanceCode", ""),
                "updated_at":   _iso_now(),
                "updated_by":   user.get("email", ""),
            }
            await db.epm_coa_structures.update_one(
                {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
            coa_by_external[ext] = doc

        ledgers_imported: list[dict] = []
        for it in ledgers:
            ext_ledger = str(it.get("LedgerId") or "")
            name = (it.get("Name") or "").strip()
            if not ext_ledger or not name:
                continue
            coa_ext = str(it.get("ChartOfAccountsId") or "")
            coa_doc = coa_by_external.get(coa_ext)
            if not coa_doc:
                # Ledger references a COA we didn't get from chartOfAccountsLOV
                # (e.g. permissions filter) — fabricate a stub COA so the ledger
                # is still usable in EPM.
                stub = {
                    "id":          new_id(),
                    "tenant_id":   tid,
                    "name":        f"COA-{coa_ext}" if coa_ext else "COA (Oracle)",
                    "external_id": coa_ext,
                    "source":      "oracle",
                    "segments":    default_segments,
                    "updated_at":  _iso_now(),
                }
                await db.epm_coa_structures.update_one(
                    {"id": stub["id"], "tenant_id": tid}, {"$set": stub}, upsert=True)
                coa_by_external[coa_ext or stub["id"]] = stub
                coa_doc = stub

            existing_l = await db.epm_ledgers.find_one(
                {"tenant_id": tid, "external_id": ext_ledger})
            ledger_doc = {
                "id":           (existing_l or {}).get("id") or new_id(),
                "tenant_id":    tid,
                "name":         name,
                "coa_id":       coa_doc["id"],
                "currency":     (it.get("CurrencyCode") or "USD").strip() or "USD",
                "company_code": "",
                "source":       "oracle",
                "external_id":  ext_ledger,
                "category":     it.get("LedgerCategoryCode", ""),
                "ledger_type":  it.get("LedgerTypeCode", ""),
                "period_set":   it.get("PeriodSetName", ""),
                "updated_at":   _iso_now(),
            }
            await db.epm_ledgers.update_one(
                {"id": ledger_doc["id"], "tenant_id": tid}, {"$set": ledger_doc}, upsert=True)
            ledgers_imported.append({
                "id": ledger_doc["id"], "name": name,
                "currency": ledger_doc["currency"], "coa_name": coa_doc["name"],
            })

        return {
            "ok": True,
            "source": "oracle",
            "coa_path": coa_path,
            "ledger_path": ledger_path,
            "coa_count": len(coa_by_external),
            "ledger_count": len(ledgers_imported),
            "ledgers": ledgers_imported,
        }

    @api.post("/epm/trial-balances/pull-oracle")
    async def pull_tb_from_oracle(body: dict = Body(...),
                                   user: dict = Depends(get_current_user)):
        """Pull a Trial Balance from Oracle Fusion for one ledger + period.

        Thin wrapper over ``_pull_tb_oracle_core`` so the monitor scheduler
        and the HTTP route share one implementation. See the helper docstring
        for the full body schema."""
        return await _pull_tb_oracle_core(user, body)

    async def _pull_tb_oracle_core(user: dict, body: dict) -> dict:
        """Body schema:

        Two modes — pick **one** based on what your Fusion shop already has:

        **A. OTBI / BIP report URL** *(recommended for production)*

          Body:
            ledger_id  (required)
            period     (required, ``YYYY-MM``)
            report_url (required): full URL of an OTBI or BI Publisher report
                                   that returns a flat trial balance (CSV,
                                   JSON or BIP-XML). We GET it with the same
                                   Basic auth the rest of the connector uses
                                   and parse the response into TB lines.

        **B. Per-account iteration**

          Body:
            ledger_id, period (as above)
            accounts (required, non-empty list of Fusion account combinations)
            amount_type (default ``PTD``), currency_type (default ``Total``),
            mode (default ``Detail``), path (default
            ``/fscmRestApi/resources/11.13.18.05/ledgerBalances``)
            period_name (optional, default derived ``Apr-26`` from ``2026-04``)
            force_refresh (optional, default ``false``): when omitted or
              false, accounts whose previous pull is younger than 60 minutes
              are reused from cache (no Fusion call). Pass ``true`` to bypass
              the cache and re-fetch every account.

        Both modes return diff stats in ``diff`` (``new`` / ``changed`` /
        ``unchanged`` / ``removed``) so the UI can show what moved between
        the previous pull and this one.
        """
        tid = _tid(user)
        ledger_id = body.get("ledger_id")
        period = body.get("period")
        accounts = body.get("accounts") or []
        report_url = (body.get("report_url") or "").strip()
        if not (ledger_id and period):
            raise HTTPException(400, "ledger_id and period are required")
        if not report_url and (not isinstance(accounts, list) or not accounts):
            raise HTTPException(400, "Provide either `report_url` (OTBI/BIP) "
                                     "or a non-empty `accounts` list.")
        ledger = await db.epm_ledgers.find_one({"id": ledger_id, "tenant_id": tid})
        if not ledger:
            raise HTTPException(404, "Ledger not found in this tenant")

        base, u, p = await resolve_oracle_auth(
            db, user, jwt_secret=jwt_secret,
            env_base=oracle_base, env_user=oracle_user, env_pass=oracle_pass)
        path = body.get("path") or "/fscmRestApi/resources/11.13.18.05/ledgerBalances"

        # Derive Fusion period label like "Apr-26" from "2026-04" unless given.
        period_name = body.get("period_name")
        if not period_name:
            try:
                yr, mo = period.split("-")
                period_name = (
                    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug",
                     "Sep", "Oct", "Nov", "Dec"][int(mo) - 1]
                    + "-" + yr[-2:]
                )
            except (ValueError, IndexError):
                period_name = period

        ledger_name = body.get("ledger_name") or ledger.get("name") or ""
        currency = body.get("currency") or ledger.get("currency") or "USD"
        currency_type = body.get("currency_type", "Total")
        amount_type = body.get("amount_type", "PTD")
        mode = body.get("mode", "Detail")  # Fusion accepts "Detail" / "Summary"

        lines: list[dict] = []
        errors: list[dict] = []
        fetch_mode = "report" if report_url else "per_account"
        force_refresh = bool(body.get("force_refresh"))
        # Pull previous lines (for diff + per-account cache reuse).
        prev_header = await db.epm_trial_balances.find_one(
            {"tenant_id": tid, "ledger_id": ledger_id,
             "period": period, "source": "oracle"})
        prev_lines: list[dict] = []
        prev_line_index: dict[str, dict] = {}
        if prev_header:
            prev_lines = await db.epm_trial_balance_lines.find(
                {"tb_id": prev_header["id"], "tenant_id": tid},
                {"_id": 0}).to_list(50000)
            # For per-account caching we key by the requested combo, which the
            # original pull stored in the ``account`` field.
            prev_line_index = {l["account"]: l for l in prev_lines}
        cached_at = (prev_header or {}).get("uploaded_at", "")
        cache_fresh = False
        if cached_at and not force_refresh:
            try:
                ts = datetime.fromisoformat(cached_at)
                age = (datetime.now(timezone.utc) - ts).total_seconds()
                cache_fresh = age < _TB_CACHE_TTL_SECONDS
            except ValueError:
                cache_fresh = False
        cache_reused: list[str] = []

        if report_url:
            # OTBI / BIP report path: one authenticated GET, then parse.
            try:
                async with httpx.AsyncClient(timeout=120,
                                              verify=_VERIFY_ORACLE_SSL) as cx:
                    r = await cx.get(report_url, auth=(u, p),
                                      headers={"Accept": "application/json, "
                                                          "text/csv, "
                                                          "application/xml"})
                if r.status_code >= 400:
                    raise HTTPException(502,
                        f"Report URL returned {r.status_code}: {(r.text or '')[:300]}")
                lines = parse_report(r.text, r.headers.get("Content-Type", ""))
                if not lines:
                    errors.append({"combo": "(report)",
                                    "error": "Report responded but no recognisable "
                                             "TB rows were parsed. Check column "
                                             "headers (need account + debit/credit)."})
            except httpx.TimeoutException as e:
                raise HTTPException(504, f"OTBI/BIP report timed out: {e}") from e
            except httpx.ConnectError as e:
                raise HTTPException(502, f"Cannot reach OTBI/BIP report URL: {e}") from e
        else:
            # Per-account-combination path. With incremental refresh enabled
            # (the default), accounts whose cached line is younger than
            # _TB_CACHE_TTL_SECONDS are reused — Fusion isn't hit again. Send
            # ``force_refresh: true`` to bypass the cache entirely.
            url = base.rstrip("/") + path
            for combo in accounts:
                if cache_fresh and combo in prev_line_index:
                    lines.append({k: v for k, v in prev_line_index[combo].items()
                                   if k not in ("id", "tb_id", "tenant_id")})
                    cache_reused.append(combo)
                    continue
                finder = (f"AccountBalanceFinder;"
                          f"accountCombination={combo},"
                          f"accountingPeriod={period_name},"
                          f"amountType={amount_type},"
                          f"currency={currency},"
                          f"currencyType={currency_type},"
                          f"ledgerName={ledger_name},"
                          f"mode={mode}")
                try:
                    data = await fusion_get(url, auth=(u, p),
                                             params={"finder": finder,
                                                      "onlyData": "true",
                                                      "limit": 200})
                except HTTPException as e:
                    errors.append({"combo": combo, "error": str(e.detail)[:200]})
                    continue
                for row in data.get("items") or []:
                    debit = float(row.get("BeginningBalanceDr")
                                  or row.get("PeriodActivityDr")
                                  or row.get("DebitAmount") or 0)
                    credit = float(row.get("BeginningBalanceCr")
                                   or row.get("PeriodActivityCr")
                                   or row.get("CreditAmount") or 0)
                    if debit == 0 and credit == 0:
                        net = float(row.get("CurrentPeriodBalance")
                                    or row.get("PeriodNet") or 0)
                        if net >= 0:
                            debit = net
                        else:
                            credit = -net
                    lines.append({
                        "company":      "",
                        "cost_center":  "",
                        "intercompany": "",
                        "account":      combo,
                        "sub_account":  "",
                        "description":  str(row.get("AccountName") or ""),
                        "debit":  debit,
                        "credit": credit,
                    })

        # Compute the incremental-refresh diff vs the previous pull.
        diff = _diff_lines(prev_lines, lines)

        # Upsert TB header (one per ledger+period+source=oracle)
        total_dr = sum(l["debit"] for l in lines)
        total_cr = sum(l["credit"] for l in lines)
        tb_id = (prev_header or {}).get("id") or new_id()
        header = {
            "id":          tb_id,
            "tenant_id":   tid,
            "ledger_id":   ledger_id,
            "ledger_name": ledger["name"],
            "period":      period,
            "currency":    currency,
            "source":      "oracle",
            "line_count":  len(lines),
            "total_debit":  total_dr,
            "total_credit": total_cr,
            "balanced":    abs(total_dr - total_cr) < 0.01,
            "uploaded_at": _iso_now(),
            "uploaded_by": user.get("email", ""),
            "oracle_path": path,
            "oracle_period_name": period_name,
            "oracle_account_count": len(accounts),
            "fetch_mode": fetch_mode,
            "report_url": report_url if report_url else "",
            "fetch_errors": errors,
            # Incremental-refresh telemetry — the UI surfaces these so the
            # operator can see what changed since the previous pull.
            "diff":             diff,
            "cache_reused":     len(cache_reused),
            "force_refresh":    force_refresh,
            "previous_pull_at": (prev_header or {}).get("uploaded_at", ""),
        }
        await db.epm_trial_balances.update_one(
            {"id": tb_id, "tenant_id": tid}, {"$set": header}, upsert=True)
        await db.epm_trial_balance_lines.delete_many({"tb_id": tb_id, "tenant_id": tid})
        if lines:
            await db.epm_trial_balance_lines.insert_many([{
                "id": new_id(), "tenant_id": tid, "tb_id": tb_id, **l,
            } for l in lines])
        return header

    # ===== TB change-monitors ================================================
    # Operators save a "monitor" (ledger + period + report URL or account list
    # + thresholds + Slack/Teams webhook). The scheduler tick re-runs each due
    # monitor with ``force_refresh=true`` and posts to the webhook only when a
    # threshold is crossed.

    @api.get("/epm/tb-monitors")
    async def list_tb_monitors(user: dict = Depends(get_current_user)):
        return await db.epm_tb_monitors.find(
            {"tenant_id": _tid(user)}, {"_id": 0}).sort("name", 1).to_list(200)

    @api.post("/epm/tb-monitors")
    async def upsert_tb_monitor(body: dict = Body(...),
                                 user: dict = Depends(get_current_user)):
        """body: {id?, name, ledger_id, period, report_url? or accounts[],
                  amount_type?, currency?, period_name?,
                  webhook_url, webhook_kind ('slack'|'teams'),
                  alert_on_new, alert_on_changed, alert_on_removed,
                  frequency_minutes (>=15), enabled}"""
        tid = _tid(user)
        ledger = await db.epm_ledgers.find_one({"id": body.get("ledger_id"),
                                                  "tenant_id": tid})
        if not ledger:
            raise HTTPException(400, "Unknown ledger_id for this tenant")
        if not body.get("name"):
            raise HTTPException(400, "name required")
        freq = max(15, int(body.get("frequency_minutes") or 60))
        kind = (body.get("webhook_kind") or "slack").lower()
        if kind not in ("slack", "teams"):
            raise HTTPException(400, "webhook_kind must be 'slack' or 'teams'")
        doc = {
            "id":          body.get("id") or new_id(),
            "tenant_id":   tid,
            "name":        body["name"].strip(),
            "ledger_id":   body["ledger_id"],
            "ledger_name": ledger["name"],
            "period":      body["period"],
            "report_url":  (body.get("report_url") or "").strip(),
            "accounts":    body.get("accounts") or [],
            "amount_type": body.get("amount_type", "PTD"),
            "currency":    body.get("currency", ""),
            "period_name": body.get("period_name", ""),
            "webhook_url":     (body.get("webhook_url") or "").strip(),
            "webhook_kind":    kind,
            "alert_on_new":     int(body.get("alert_on_new", 0) or 0),
            "alert_on_changed": int(body.get("alert_on_changed", 5) or 0),
            "alert_on_removed": int(body.get("alert_on_removed", 1) or 0),
            "frequency_minutes": freq,
            "enabled":         bool(body.get("enabled", True)),
            "owner_user_id":   user["id"],
            "owner_email":     user.get("email", ""),
            "updated_at":      _iso_now(),
            # Reset run schedule + status whenever the config changes.
            "next_run_at":     _iso_now(),
            "last_run_at":     "",
            "last_diff":       {},
            "last_alert_at":   "",
            "last_alert_detail": "",
        }
        await db.epm_tb_monitors.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/tb-monitors/{mid}")
    async def delete_tb_monitor(mid: str, user: dict = Depends(get_current_user)):
        await db.epm_tb_monitors.delete_one({"id": mid, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.post("/epm/tb-monitors/{mid}/run")
    async def run_tb_monitor(mid: str, user: dict = Depends(get_current_user)):
        """Manual trigger — pulls the TB and posts a webhook if any threshold
        is breached. Operators use this to test the wiring on demand."""
        monitor = await db.epm_tb_monitors.find_one(
            {"id": mid, "tenant_id": _tid(user)}, {"_id": 0})
        if not monitor:
            raise HTTPException(404, "Monitor not found")
        return await _run_monitor(monitor, user)

    async def _run_monitor(monitor: dict, owner_user: dict) -> dict:
        """Execute one monitor: re-pull the TB then maybe alert. Returns a
        dict that's used both for the manual-run HTTP response and for the
        scheduler's audit log."""
        from tb_monitor import maybe_alert
        body = {
            "ledger_id":   monitor["ledger_id"],
            "period":      monitor["period"],
            "force_refresh": True,
            "amount_type": monitor.get("amount_type", "PTD"),
        }
        if monitor.get("report_url"):
            body["report_url"] = monitor["report_url"]
        else:
            body["accounts"] = monitor.get("accounts", [])
        if monitor.get("currency"):    body["currency"] = monitor["currency"]
        if monitor.get("period_name"): body["period_name"] = monitor["period_name"]
        try:
            header = await _pull_tb_oracle_core(owner_user, body)
        except HTTPException as e:
            await db.epm_tb_monitors.update_one(
                {"id": monitor["id"], "tenant_id": monitor["tenant_id"]},
                {"$set": {"last_run_at": _iso_now(),
                           "last_alert_at": "",
                           "last_alert_detail": f"pull failed: {e.detail}",
                           "next_run_at": _iso_now()}})
            return {"ok": False, "error": str(e.detail)}
        diff = header.get("diff") or {}
        alert_result = await maybe_alert(monitor, header, diff)
        # Persist run telemetry and reschedule next run.
        import datetime as _dt
        now = datetime.now(timezone.utc)
        next_at = (now + _dt.timedelta(minutes=int(monitor.get("frequency_minutes") or 60))).isoformat()
        await db.epm_tb_monitors.update_one(
            {"id": monitor["id"], "tenant_id": monitor["tenant_id"]},
            {"$set": {"last_run_at": _iso_now(),
                       "next_run_at": next_at,
                       "last_diff": diff,
                       "last_alert_at": _iso_now() if alert_result and alert_result.get("alerted") else "",
                       "last_alert_detail": (alert_result or {}).get("detail", "") if alert_result
                                            else "below thresholds"}})
        return {"ok": True, "diff": diff, "alert": alert_result,
                 "tb_id": header.get("id"), "ledger_name": header.get("ledger_name"),
                 "period": header.get("period")}

    # ===== Consolidation Setup ===============================================
    @api.get("/epm/consolidation")
    async def list_consolidations(user: dict = Depends(get_current_user)):
        return await db.epm_consolidation_setup.find({"tenant_id": _tid(user)}, {"_id": 0}).to_list(200)

    @api.post("/epm/consolidation")
    async def upsert_consolidation(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """body: {id?, name, target_currency, fx_source, child_ledger_ids:[...], coa_id (target)}"""
        doc = {
            "id":               body.get("id") or new_id(),
            "tenant_id":        _tid(user),
            "name":             body["name"].strip(),
            "target_currency":  body.get("target_currency", "USD"),
            "fx_source":        body.get("fx_source", "manual"),  # 'manual'|'oracle'|'api'
            "child_ledger_ids": body.get("child_ledger_ids", []),
            "coa_id":           body.get("coa_id"),
            "updated_at":       _iso_now(),
        }
        await db.epm_consolidation_setup.update_one(
            {"id": doc["id"], "tenant_id": doc["tenant_id"]}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/consolidation/{cons_id}")
    async def delete_consolidation(cons_id: str, user: dict = Depends(get_current_user)):
        await db.epm_consolidation_setup.delete_one({"id": cons_id, "tenant_id": _tid(user)})
        return {"ok": True}

    # ===== Elimination Rules =================================================
    @api.get("/epm/eliminations")
    async def list_elims(user: dict = Depends(get_current_user)):
        return await db.epm_elimination_rules.find({"tenant_id": _tid(user)}, {"_id": 0}).to_list(500)

    @api.post("/epm/eliminations")
    async def upsert_elim(body: dict = Body(...), user: dict = Depends(get_current_user)):
        """body: {id?, name, company_a, account_a, company_b, account_b, description}"""
        doc = {
            "id":          body.get("id") or new_id(),
            "tenant_id":   _tid(user),
            "name":        body["name"].strip(),
            "company_a":   body.get("company_a", ""),
            "account_a":   body.get("account_a", ""),
            "company_b":   body.get("company_b", ""),
            "account_b":   body.get("account_b", ""),
            "description": body.get("description", ""),
            "active":      body.get("active", True),
            "updated_at":  _iso_now(),
        }
        await db.epm_elimination_rules.update_one(
            {"id": doc["id"], "tenant_id": doc["tenant_id"]}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/eliminations/{rule_id}")
    async def delete_elim(rule_id: str, user: dict = Depends(get_current_user)):
        await db.epm_elimination_rules.delete_one({"id": rule_id, "tenant_id": _tid(user)})
        return {"ok": True}

    # ===== Run Consolidation =================================================
    @api.post("/epm/consolidation/{cons_id}/run")
    async def run_consolidation(cons_id: str, body: dict = Body(...),
                                 user: dict = Depends(get_current_user)):
        """Roll up child ledger TBs into one consolidated set.

        body: {period (YYYY-MM), fx_rates: {LEDGER_CURRENCY: rate_to_target, ...}}
        Returns aggregated lines + elimination journal.
        """
        tid = _tid(user)
        setup = await db.epm_consolidation_setup.find_one({"id": cons_id, "tenant_id": tid}) or {}
        if not setup:
            raise HTTPException(404, "Consolidation setup not found")
        period = body.get("period")
        fx_rates = body.get("fx_rates", {})
        target_ccy = setup["target_currency"]

        # Aggregate every child ledger's TB lines for the period
        agg: dict[tuple, dict] = {}
        for lid in setup.get("child_ledger_ids", []):
            ledger = await db.epm_ledgers.find_one({"id": lid, "tenant_id": tid})
            if not ledger:
                continue
            tb = await db.epm_trial_balances.find_one(
                {"tenant_id": tid, "ledger_id": lid, "period": period})
            if not tb:
                continue
            rate = (1.0 if ledger["currency"] == target_ccy
                    else float(fx_rates.get(ledger["currency"], 0) or 0))
            if rate <= 0:
                raise HTTPException(400, f"Missing FX rate for {ledger['currency']} → {target_ccy}")
            async for line in db.epm_trial_balance_lines.find({"tb_id": tb["id"], "tenant_id": tid}):
                key = (line.get("company", ""), line.get("account", ""),
                       line.get("cost_center", ""), line.get("intercompany", ""))
                slot = agg.setdefault(key, {
                    "company": key[0], "account": key[1],
                    "cost_center": key[2], "intercompany": key[3],
                    "debit": 0.0, "credit": 0.0,
                })
                slot["debit"] += line["debit"] * rate
                slot["credit"] += line["credit"] * rate

        # Apply elimination rules
        elim_journal = []
        for rule in await db.epm_elimination_rules.find(
                {"tenant_id": tid, "active": True}).to_list(500):
            a_key = next((k for k in agg if k[0] == rule["company_a"] and k[1] == rule["account_a"]), None)
            b_key = next((k for k in agg if k[0] == rule["company_b"] and k[1] == rule["account_b"]), None)
            if a_key and b_key:
                a, b = agg[a_key], agg[b_key]
                amt = min(abs(a["debit"] - a["credit"]), abs(b["debit"] - b["credit"]))
                # Zero them out (simple model — production would post reversing entries)
                a["debit"] -= amt; a["credit"] -= amt
                b["debit"] -= amt; b["credit"] -= amt
                elim_journal.append({"rule": rule["name"], "amount": amt})

        lines = list(agg.values())
        total_dr = sum(l["debit"] for l in lines)
        total_cr = sum(l["credit"] for l in lines)
        run = {
            "id": new_id(), "tenant_id": tid,
            "consolidation_id": cons_id,
            "period": period,
            "target_currency": target_ccy,
            "lines": lines,
            "elimination_journal": elim_journal,
            "total_debit": total_dr,
            "total_credit": total_cr,
            "balanced": abs(total_dr - total_cr) < 0.01,
            "ran_at": _iso_now(),
            "ran_by": user.get("email", ""),
        }
        await db.epm_consolidation_runs.insert_one(run)
        run.pop("_id", None)
        return run

    @api.get("/epm/consolidation/{cons_id}/runs")
    async def list_runs(cons_id: str, user: dict = Depends(get_current_user)):
        return await db.epm_consolidation_runs.find(
            {"tenant_id": _tid(user), "consolidation_id": cons_id}, {"_id": 0}
        ).sort("ran_at", -1).to_list(50)

    # ===== Planning & Budgeting =============================================
    # Versioned plan scenarios with driver tables + driver-based line formulas.
    # Formula language is documented in ``epm_planning.evaluate`` — supports
    # @driver references, #account refs, arithmetic, and built-ins
    # (min/max/abs/round). Each scenario carries its own drivers + lines and
    # can be cloned to create a "FY26 Best Case" / "FY26 Worst Case" branch.

    @api.get("/epm/plans")
    async def list_plans(user: dict = Depends(get_current_user)):
        return await db.epm_plan_scenarios.find(
            {"tenant_id": _tid(user)}, {"_id": 0}
        ).sort([("fiscal_year", -1), ("created_at", -1)]).to_list(200)

    @api.post("/epm/plans")
    async def create_plan(body: dict = Body(...),
                           user: dict = Depends(get_current_user)):
        """Body: ``{name, fiscal_year, currency?, periods?[]}``.

        ``periods`` defaults to the 12 months of ``fiscal_year`` if omitted —
        operators rarely want a non-monthly cadence and we don't need to
        force them through that decision."""
        tid = _tid(user)
        name = (body.get("name") or "").strip()
        fy = body.get("fiscal_year")
        if not name or not fy:
            raise HTTPException(400, "name and fiscal_year are required")
        periods = body.get("periods") or [
            f"{int(fy)}-{m:02d}" for m in range(1, 13)]
        doc = {
            "id":          new_id(),
            "tenant_id":   tid,
            "name":        name,
            "fiscal_year": int(fy),
            "currency":    (body.get("currency") or "USD").upper(),
            "periods":     periods,
            "status":      body.get("status", "draft"),  # draft|published|archived
            "locked":      False,
            "version":     1,
            "parent_id":   None,
            "created_by":  user.get("email", ""),
            "created_at":  _iso_now(),
            "updated_at":  _iso_now(),
        }
        await db.epm_plan_scenarios.insert_one(dict(doc))
        return doc

    @api.get("/epm/plans/{plan_id}")
    async def get_plan(plan_id: str, user: dict = Depends(get_current_user)):
        tid = _tid(user)
        plan = await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid}, {"_id": 0})
        if not plan:
            raise HTTPException(404, "Plan not found")
        drivers = await db.epm_plan_drivers.find(
            {"plan_id": plan_id, "tenant_id": tid}, {"_id": 0}
        ).sort("key", 1).to_list(500)
        lines = await db.epm_plan_lines.find(
            {"plan_id": plan_id, "tenant_id": tid}, {"_id": 0}
        ).sort("sort_order", 1).to_list(1000)
        return {"plan": plan, "drivers": drivers, "lines": lines}

    @api.put("/epm/plans/{plan_id}")
    async def update_plan(plan_id: str, body: dict = Body(...),
                           user: dict = Depends(get_current_user)):
        tid = _tid(user)
        plan = await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid})
        if not plan:
            raise HTTPException(404, "Plan not found")
        if plan.get("locked") and not body.get("locked") in (False, None):
            # The only field a locked plan can mutate is "unlock".
            allowed = {"locked"}
            if not set(body.keys()) <= allowed:
                raise HTTPException(409, "Plan is locked; unlock it first")
        updates = {k: v for k, v in body.items()
                    if k in ("name", "status", "periods", "currency", "locked")}
        updates["updated_at"] = _iso_now()
        await db.epm_plan_scenarios.update_one(
            {"id": plan_id, "tenant_id": tid}, {"$set": updates})
        return await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid}, {"_id": 0})

    @api.delete("/epm/plans/{plan_id}")
    async def delete_plan(plan_id: str, user: dict = Depends(get_current_user)):
        tid = _tid(user)
        await db.epm_plan_scenarios.delete_one({"id": plan_id, "tenant_id": tid})
        await db.epm_plan_drivers.delete_many({"plan_id": plan_id, "tenant_id": tid})
        await db.epm_plan_lines.delete_many({"plan_id": plan_id, "tenant_id": tid})
        return {"ok": True}

    @api.post("/epm/plans/{plan_id}/clone")
    async def clone_plan(plan_id: str, body: dict = Body(default={}),
                          user: dict = Depends(get_current_user)):
        """Create a new scenario branched from ``plan_id``. All drivers and
        lines are copied; the new scenario starts as ``draft`` and points back
        at the source via ``parent_id`` so the version chain is queryable.
        """
        tid = _tid(user)
        src = await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid}, {"_id": 0})
        if not src:
            raise HTTPException(404, "Source plan not found")
        new_pid = new_id()
        clone_name = (body or {}).get("name") or f"{src['name']} (copy)"
        clone = {**src,
                  "id":         new_pid,
                  "name":       clone_name,
                  "status":     "draft",
                  "locked":     False,
                  "version":    int(src.get("version", 1)) + 1,
                  "parent_id":  src["id"],
                  "created_by": user.get("email", ""),
                  "created_at": _iso_now(),
                  "updated_at": _iso_now()}
        await db.epm_plan_scenarios.insert_one(dict(clone))
        # Copy drivers
        src_drivers = await db.epm_plan_drivers.find(
            {"plan_id": plan_id, "tenant_id": tid}, {"_id": 0}).to_list(500)
        for d in src_drivers:
            await db.epm_plan_drivers.insert_one(
                {**d, "id": new_id(), "plan_id": new_pid})
        # Copy lines
        src_lines = await db.epm_plan_lines.find(
            {"plan_id": plan_id, "tenant_id": tid}, {"_id": 0}).to_list(1000)
        for line in src_lines:
            await db.epm_plan_lines.insert_one(
                {**line, "id": new_id(), "plan_id": new_pid})
        return clone

    @api.post("/epm/plans/{plan_id}/drivers")
    async def upsert_plan_driver(plan_id: str, body: dict = Body(...),
                                   user: dict = Depends(get_current_user)):
        """Body: ``{id?, key, label, unit?, values_by_period: {period: float}}``."""
        tid = _tid(user)
        plan = await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid})
        if not plan:
            raise HTTPException(404, "Plan not found")
        if plan.get("locked"):
            raise HTTPException(409, "Plan is locked")
        key = (body.get("key") or "").strip()
        if not key:
            raise HTTPException(400, "key required")
        doc = {
            "id":               body.get("id") or new_id(),
            "tenant_id":        tid,
            "plan_id":          plan_id,
            "key":              key,
            "label":            (body.get("label") or key).strip(),
            "unit":             (body.get("unit") or "").strip(),
            "values_by_period": {k: float(v) for k, v in (body.get("values_by_period") or {}).items()},
            "updated_at":       _iso_now(),
        }
        await db.epm_plan_drivers.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/plans/{plan_id}/drivers/{driver_id}")
    async def delete_plan_driver(plan_id: str, driver_id: str,
                                   user: dict = Depends(get_current_user)):
        await db.epm_plan_drivers.delete_one(
            {"id": driver_id, "plan_id": plan_id, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.post("/epm/plans/{plan_id}/lines")
    async def upsert_plan_line(plan_id: str, body: dict = Body(...),
                                user: dict = Depends(get_current_user)):
        """Body: ``{id?, account, label, type ('income'|'expense'|'memo'),
                    formula, sort_order?}``."""
        tid = _tid(user)
        plan = await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid})
        if not plan:
            raise HTTPException(404, "Plan not found")
        if plan.get("locked"):
            raise HTTPException(409, "Plan is locked")
        ltype = (body.get("type") or "memo").lower()
        if ltype not in ("income", "expense", "memo"):
            raise HTTPException(400, "type must be income/expense/memo")
        doc = {
            "id":         body.get("id") or new_id(),
            "tenant_id":  tid,
            "plan_id":    plan_id,
            "account":    (body.get("account") or "").strip(),
            "label":      (body.get("label") or "").strip(),
            "type":       ltype,
            "formula":    body.get("formula") or "",
            "sort_order": int(body.get("sort_order", 0)),
            "updated_at": _iso_now(),
        }
        await db.epm_plan_lines.update_one(
            {"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/epm/plans/{plan_id}/lines/{line_id}")
    async def delete_plan_line(plan_id: str, line_id: str,
                                user: dict = Depends(get_current_user)):
        await db.epm_plan_lines.delete_one(
            {"id": line_id, "plan_id": plan_id, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.post("/epm/plans/{plan_id}/compute")
    async def compute_plan_endpoint(plan_id: str,
                                      user: dict = Depends(get_current_user)):
        """Evaluate every line across every period and persist
        ``values_by_period`` on each line. Returns the computed values + totals
        + per-line errors (formulas with bad refs are recorded but do not stop
        the rest of the compute)."""
        tid = _tid(user)
        plan = await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid}, {"_id": 0})
        if not plan:
            raise HTTPException(404, "Plan not found")
        drivers = await db.epm_plan_drivers.find(
            {"plan_id": plan_id, "tenant_id": tid}, {"_id": 0}).to_list(500)
        lines = await db.epm_plan_lines.find(
            {"plan_id": plan_id, "tenant_id": tid}, {"_id": 0}).to_list(1000)
        try:
            out = compute_plan(periods=plan["periods"],
                                drivers=drivers, lines=lines)
        except FormulaError as e:
            raise HTTPException(400, f"Cannot compute plan: {e}") from e
        # Persist computed values back onto each line so a subsequent GET
        # shows the latest snapshot without re-running.
        for lid, vals in out["values"].items():
            await db.epm_plan_lines.update_one(
                {"id": lid, "tenant_id": tid},
                {"$set": {"values_by_period": vals, "computed_at": _iso_now()}})
        await db.epm_plan_scenarios.update_one(
            {"id": plan_id, "tenant_id": tid},
            {"$set": {"last_computed_at": _iso_now(),
                       "last_totals": out["totals"]}})
        return {"plan_id": plan_id, "periods": plan["periods"], **out}

    @api.get("/epm/plans/{plan_id}/variance")
    async def plan_variance(plan_id: str, ledger_id: str = "",
                              source: str = "oracle",
                              user: dict = Depends(get_current_user)):
        """Plan vs Actual variance for one ledger across the plan's periods.

        For each plan line that has a non-empty ``account``, we look up the
        matching Trial Balance line in the most recent TB header keyed by
        (tenant, ledger, period, source) and compute:

          actual    = sum(debit) − sum(credit)  for that account in that period
          variance  = actual − plan
          variance_pct = variance / |plan| × 100  (None when plan is 0)

        Memo lines are included since CFOs typically want to see Gross Margin
        side-by-side too; only lines with no ``account`` are skipped.
        """
        tid = _tid(user)
        plan = await db.epm_plan_scenarios.find_one(
            {"id": plan_id, "tenant_id": tid}, {"_id": 0})
        if not plan:
            raise HTTPException(404, "Plan not found")
        if not ledger_id:
            raise HTTPException(400, "ledger_id is required")
        plan_lines = await db.epm_plan_lines.find(
            {"plan_id": plan_id, "tenant_id": tid}, {"_id": 0}
        ).sort("sort_order", 1).to_list(1000)
        periods = plan["periods"]

        # Pull all matching TB headers (one per period if available).
        tb_headers = await db.epm_trial_balances.find(
            {"tenant_id": tid, "ledger_id": ledger_id,
             "period": {"$in": periods}, "source": source},
            {"_id": 0}).to_list(len(periods))
        tb_by_period = {h["period"]: h for h in tb_headers}

        # Aggregate TB lines by (period, account) → net.
        actual_by_period_account: dict[str, dict[str, float]] = {}
        if tb_headers:
            tb_lines = await db.epm_trial_balance_lines.find(
                {"tenant_id": tid,
                  "tb_id": {"$in": [h["id"] for h in tb_headers]}},
                {"_id": 0}).to_list(50000)
            tb_id_to_period = {h["id"]: h["period"] for h in tb_headers}
            for ln in tb_lines:
                period = tb_id_to_period.get(ln["tb_id"])
                if not period:
                    continue
                acct = ln.get("account") or ""
                bucket = actual_by_period_account.setdefault(period, {})
                bucket[acct] = bucket.get(acct, 0.0) + (
                    float(ln.get("debit", 0)) - float(ln.get("credit", 0)))

        # Build per-line response rows.
        out_lines: list[dict] = []
        for ln in plan_lines:
            account = (ln.get("account") or "").strip()
            if not account:
                continue
            plan_by_p = ln.get("values_by_period", {}) or {}
            actual_by_p: dict[str, float] = {}
            var_by_p: dict[str, float] = {}
            var_pct_by_p: dict[str, Optional[float]] = {}
            for p in periods:
                plan_v = float(plan_by_p.get(p, 0))
                actual_v = float(actual_by_period_account.get(p, {}).get(account, 0))
                var_v = actual_v - plan_v
                actual_by_p[p] = round(actual_v, 2)
                var_by_p[p] = round(var_v, 2)
                # Variance percentage — None when the plan baseline is 0 so
                # the UI can show "—" instead of an infinite/undefined %.
                var_pct_by_p[p] = (round(var_v / abs(plan_v) * 100.0, 2)
                                    if plan_v != 0 else None)
            out_lines.append({
                "line_id":              ln["id"],
                "account":              account,
                "label":                ln.get("label", ""),
                "type":                 ln.get("type", "memo"),
                "plan_by_period":       {p: round(float(plan_by_p.get(p, 0)), 2)
                                          for p in periods},
                "actual_by_period":     actual_by_p,
                "variance_by_period":   var_by_p,
                "variance_pct_by_period": var_pct_by_p,
            })

        # Period coverage: which periods actually had a TB to compare against.
        return {
            "plan_id": plan_id,
            "ledger_id": ledger_id,
            "source": source,
            "periods": periods,
            "periods_with_actuals": sorted(tb_by_period.keys()),
            "lines": out_lines,
        }

    # ===== Scheduler tick (called every 60s by server.py) ====================
    async def tb_monitor_tick() -> None:
        """Run every enabled monitor whose ``next_run_at`` is in the past.

        We resolve the owner user (so the Oracle profile + credentials line
        up) and call ``_run_monitor``. Failures are swallowed per-monitor —
        one bad config must not stop the others.
        """
        now_iso = _iso_now()
        due = await db.epm_tb_monitors.find(
            {"enabled": True, "next_run_at": {"$lte": now_iso}},
            {"_id": 0}).to_list(50)
        for monitor in due:
            owner = await db.users.find_one(
                {"id": monitor.get("owner_user_id")},
                {"_id": 0, "password_hash": 0}) or {}
            if not owner:
                # Owner deleted — push next_run_at forward so we don't loop.
                import datetime as _dt
                bump = (datetime.now(timezone.utc) + _dt.timedelta(hours=1)).isoformat()
                await db.epm_tb_monitors.update_one(
                    {"id": monitor["id"], "tenant_id": monitor["tenant_id"]},
                    {"$set": {"next_run_at": bump,
                               "last_alert_detail": "owner user no longer exists"}})
                continue
            try:
                await _run_monitor(monitor, owner)
            except Exception as e:  # noqa: BLE001
                import datetime as _dt
                bump = (datetime.now(timezone.utc) + _dt.timedelta(hours=1)).isoformat()
                await db.epm_tb_monitors.update_one(
                    {"id": monitor["id"], "tenant_id": monitor["tenant_id"]},
                    {"$set": {"next_run_at": bump,
                               "last_alert_detail": f"tick error: {e}"[:200]}})

    # Expose the tick so server.py can call it from the 60-second scheduler.
    register.tb_monitor_tick = tb_monitor_tick  # type: ignore[attr-defined]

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

from fastapi import APIRouter, Body, Depends, HTTPException


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def register(api: APIRouter, db, get_current_user, *, new_id) -> None:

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
        doc = {
            "id":           body.get("id") or new_id(),
            "tenant_id":    _tid(user),
            "name":         body["name"].strip(),
            "coa_id":       body["coa_id"],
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

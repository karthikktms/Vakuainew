"""Consolidation module — Financial Consolidation Application.

Collections (all tenant-tagged, prefix ``cons_``):
  cons_config, cons_dimensions, cons_ownership, cons_journals,
  cons_workflow_assignments, cons_sla_settings, cons_approvals,
  cons_exchange_rates, cons_account_mapping, cons_gl_balances,
  cons_dataform_facts, cons_runs, cons_ic_reconciliation, cons_adjustments
"""
from datetime import datetime, timezone, date, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException

from consolidation_catalog import (
    STANDARD_SCENARIOS, STANDARD_VERSIONS, STANDARD_DATA_SOURCES, STANDARD_MOVEMENTS,
    ACCOUNT_TYPES, PERIODS_12, PERIODS_13, MONTH_PERIODS, JV_ACTIONS_BY_STATUS,
    CONS_SLA_STATUSES, CONS_WORKFLOW_ACTIONS_BY_STATUS, FS_LINE_ITEMS, FS_LINE_ITEM_LABELS,
    BS_STRUCTURE, IS_STRUCTURE, NOTE_TEMPLATES,
)

DIM_TYPES = ["entity", "account", "scenario", "version", "currency", "data_source", "movement", "intercompany"]


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pov_key(entity, scenario, year, period) -> str:
    return f"{entity}|{scenario}|{year}|{period}"


def _prior_period(year: str, period: str):
    """Previous period within the same year, or the last period of the prior year."""
    if period in MONTH_PERIODS:
        idx = MONTH_PERIODS.index(period)
        if idx == 0:
            return _prior_fiscal_year(year), "Dec"
        return year, MONTH_PERIODS[idx - 1]
    return None, None


def _prior_fiscal_year(year: str) -> str:
    import re
    m = re.search(r"(\d+)", year)
    if not m:
        return year
    num = int(m.group(1)) - 1
    return year.replace(m.group(1), str(num).zfill(len(m.group(1))))


def register(api: APIRouter, db, get_current_user, *, new_id) -> None:

    async def _seed_standard_dims(tid: str) -> None:
        existing = await db.cons_dimensions.count_documents({"tenant_id": tid, "dim_type": "scenario"})
        if existing:
            return
        docs = []
        for code, name in STANDARD_SCENARIOS:
            docs.append({"id": new_id(), "tenant_id": tid, "dim_type": "scenario", "code": code, "name": name,
                         "standard": True, "updated_at": _iso_now()})
        for code, name in STANDARD_VERSIONS:
            docs.append({"id": new_id(), "tenant_id": tid, "dim_type": "version", "code": code, "name": name,
                         "standard": True, "updated_at": _iso_now()})
        p_code, p_name = STANDARD_DATA_SOURCES["parent"]
        docs.append({"id": new_id(), "tenant_id": tid, "dim_type": "data_source", "code": p_code, "name": p_name,
                     "parent": "", "standard": True, "updated_at": _iso_now()})
        for code, name in STANDARD_DATA_SOURCES["children"]:
            docs.append({"id": new_id(), "tenant_id": tid, "dim_type": "data_source", "code": code, "name": name,
                         "parent": p_code, "standard": True, "updated_at": _iso_now()})
        mp_code, mp_name = STANDARD_MOVEMENTS["parent"]
        docs.append({"id": new_id(), "tenant_id": tid, "dim_type": "movement", "code": mp_code, "name": mp_name,
                     "parent": "", "standard": True, "updated_at": _iso_now()})
        for code, name in STANDARD_MOVEMENTS["children"]:
            docs.append({"id": new_id(), "tenant_id": tid, "dim_type": "movement", "code": code, "name": name,
                         "parent": mp_code, "standard": True, "updated_at": _iso_now()})
        if docs:
            await db.cons_dimensions.insert_many(docs)

    # ===== 1. CONFIGURATION ===================================================
    @api.get("/consolidation/config")
    async def get_config(user: dict = Depends(get_current_user)):
        tid = _tid(user)
        await _seed_standard_dims(tid)
        doc = await db.cons_config.find_one({"tenant_id": tid}, {"_id": 0})
        return doc or {"tenant_id": tid, "fiscal_year_start": "January", "number_of_periods": 12}

    @api.post("/consolidation/config")
    async def save_config(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        n_periods = int(body.get("number_of_periods") or 12)
        if n_periods not in (12, 13):
            raise HTTPException(400, "number_of_periods must be 12 or 13")
        doc = {"tenant_id": tid, "fiscal_year_start": (body.get("fiscal_year_start") or "January").strip(),
               "number_of_periods": n_periods, "updated_at": _iso_now()}
        await db.cons_config.update_one({"tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.get("/consolidation/period-structure")
    async def period_structure(user: dict = Depends(get_current_user)):
        cfg = await get_config(user)
        return {"periods": PERIODS_13 if cfg["number_of_periods"] == 13 else PERIODS_12,
                "months": MONTH_PERIODS}

    # ===== 2. DIMENSION MASTERS ================================================
    @api.get("/consolidation/dimensions/{dim_type}")
    async def list_dimensions(dim_type: str, user: dict = Depends(get_current_user)):
        if dim_type not in DIM_TYPES:
            raise HTTPException(400, f"dim_type must be one of {DIM_TYPES}")
        tid = _tid(user)
        await _seed_standard_dims(tid)
        return await db.cons_dimensions.find({"tenant_id": tid, "dim_type": dim_type}, {"_id": 0}).sort("code", 1).to_list(2000)

    @api.post("/consolidation/dimensions/{dim_type}")
    async def upsert_dimension(dim_type: str, body: dict = Body(...), user: dict = Depends(get_current_user)):
        if dim_type not in DIM_TYPES:
            raise HTTPException(400, f"dim_type must be one of {DIM_TYPES}")
        tid = _tid(user)
        code = (body.get("code") or "").strip()
        name = (body.get("name") or "").strip()
        if not code or not name:
            raise HTTPException(400, "code and name are required")
        if dim_type == "account" and body.get("type") not in ACCOUNT_TYPES:
            raise HTTPException(400, f"Account type must be one of {ACCOUNT_TYPES}")
        if dim_type == "entity" and not (body.get("currency") or "").strip():
            raise HTTPException(400, "currency is required for an Entity")
        doc = {"id": body.get("id") or new_id(), "tenant_id": tid, "dim_type": dim_type,
               "code": code, "name": name, "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        if dim_type == "entity":
            doc["currency"] = body.get("currency", "").strip()
        if dim_type == "account":
            doc["type"] = body.get("type")
        if dim_type in ("data_source", "movement"):
            doc["parent"] = body.get("parent", "")
        existing = await db.cons_dimensions.find_one({"tenant_id": tid, "dim_type": dim_type, "code": code})
        if existing and existing["id"] != doc["id"]:
            raise HTTPException(400, f"Code '{code}' already exists for {dim_type}")
        await db.cons_dimensions.update_one({"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        # Auto-create the matching Intercompany member for every new Entity.
        if dim_type == "entity" and not existing:
            ic_code = f"IC_{code}"
            await db.cons_dimensions.update_one(
                {"tenant_id": tid, "dim_type": "intercompany", "code": ic_code},
                {"$set": {"id": new_id(), "tenant_id": tid, "dim_type": "intercompany", "code": ic_code,
                          "name": f"Intercompany — {name}", "entity_code": code, "updated_at": _iso_now()}},
                upsert=True)
        return doc

    @api.delete("/consolidation/dimensions/{dim_type}/{dim_id}")
    async def delete_dimension(dim_type: str, dim_id: str, user: dict = Depends(get_current_user)):
        tid = _tid(user)
        doc = await db.cons_dimensions.find_one({"id": dim_id, "tenant_id": tid})
        if doc and doc.get("standard"):
            raise HTTPException(400, "Standard dimension members cannot be deleted")
        await db.cons_dimensions.delete_one({"id": dim_id, "tenant_id": tid})
        return {"ok": True}

    # ===== 3. OWNERSHIP & MINORITY INTEREST ====================================
    @api.get("/consolidation/ownership")
    async def list_ownership(user: dict = Depends(get_current_user)):
        return await db.cons_ownership.find({"tenant_id": _tid(user)}, {"_id": 0}).sort("entity", 1).to_list(2000)

    @api.post("/consolidation/ownership")
    async def upsert_ownership(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity = (body.get("entity") or "").strip()
        parent_entity = (body.get("parent_entity") or "").strip()
        try:
            pct = float(body.get("direct_ownership_pct"))
        except (TypeError, ValueError):
            raise HTTPException(400, "direct_ownership_pct must be a number")
        if not entity or not parent_entity:
            raise HTTPException(400, "entity and parent_entity are required")
        if not (0 <= pct <= 100):
            raise HTTPException(400, "direct_ownership_pct must be between 0 and 100")
        doc = {
            "id": body.get("id") or new_id(), "tenant_id": tid,
            "entity": entity, "parent_entity": parent_entity,
            "direct_ownership_pct": pct,
            "consolidation_pct": 100.0 if pct >= 51 else pct,
            "nci_pct": round(100.0 - pct, 4),
            "effective_from": body.get("effective_from", ""),
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.cons_ownership.update_one({"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/consolidation/ownership/{oid}")
    async def delete_ownership(oid: str, user: dict = Depends(get_current_user)):
        await db.cons_ownership.delete_one({"id": oid, "tenant_id": _tid(user)})
        return {"ok": True}

    async def _children(tid: str, parent_entity: str) -> list:
        return await db.cons_ownership.find({"tenant_id": tid, "parent_entity": parent_entity}, {"_id": 0}).to_list(500)

    # ===== 4. JOURNAL MANAGEMENT ================================================
    def _jv_balanced(lines: list) -> tuple[bool, dict]:
        by_entity: dict = {}
        for ln in lines:
            e = ln.get("entity", "")
            d = by_entity.setdefault(e, {"debit": 0.0, "credit": 0.0})
            d["debit"] += float(ln.get("debit_amount") or 0)
            d["credit"] += float(ln.get("credit_amount") or 0)
        ok = all(abs(v["debit"] - v["credit"]) < 0.01 for v in by_entity.values())
        return ok, by_entity

    @api.get("/consolidation/journals")
    async def list_journals(scenario: str = "", year: str = "", period: str = "",
                             user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if scenario: q["scenario"] = scenario
        if year: q["year"] = year
        if period: q["period"] = period
        return await db.cons_journals.find(q, {"_id": 0}).sort("updated_at", -1).to_list(2000)

    @api.get("/consolidation/journals/{jid}")
    async def get_journal(jid: str, user: dict = Depends(get_current_user)):
        doc = await db.cons_journals.find_one({"id": jid, "tenant_id": _tid(user)}, {"_id": 0})
        if not doc:
            raise HTTPException(404, "Journal not found")
        return doc

    @api.post("/consolidation/journals")
    async def upsert_journal(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        name = (body.get("journal_name") or "").strip()
        if not name:
            raise HTTPException(400, "Journal Name is required")
        jtype = body.get("journal_type", "Regular")
        if jtype == "Auto Reversing" and not body.get("reversal_period"):
            raise HTTPException(400, "Reversal Period is required for an Auto Reversing journal")
        lines = body.get("lines") or []
        for ln in lines:
            d, c = float(ln.get("debit_amount") or 0), float(ln.get("credit_amount") or 0)
            if (d > 0) == (c > 0):
                raise HTTPException(400, "Each journal line needs either a Debit or a Credit amount, not both")
        jid = body.get("id") or new_id()
        existing = await db.cons_journals.find_one({"id": jid, "tenant_id": tid})
        if existing and existing.get("status") in ("submitted", "approved", "posted"):
            raise HTTPException(409, f"Journal is {existing['status']} and cannot be edited")
        doc = {
            "id": jid, "tenant_id": tid,
            "journal_name": name, "journal_type": jtype,
            "reversal_period": body.get("reversal_period", ""),
            "description": body.get("description", ""),
            "supporting_document": body.get("supporting_document", ""),
            "scenario": body.get("scenario", ""), "year": body.get("year", ""), "period": body.get("period", ""),
            "lines": lines,
            "status": (existing or {}).get("status", "saved"),
            "history": (existing or {}).get("history", []),
            "created_by": (existing or {}).get("created_by") or user.get("email", ""),
            "created_at": (existing or {}).get("created_at") or _iso_now(),
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        if not existing:
            doc["history"] = [{"action": "create", "user": user.get("email", ""), "at": _iso_now(), "comment": ""}]
        await db.cons_journals.update_one({"id": jid, "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.post("/consolidation/journals/{jid}/action")
    async def journal_action(jid: str, body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        jv = await db.cons_journals.find_one({"id": jid, "tenant_id": tid})
        if not jv:
            raise HTTPException(404, "Journal not found")
        action = body.get("action")
        status = jv.get("status", "saved")
        allowed = JV_ACTIONS_BY_STATUS.get(status, [])
        if action not in allowed:
            raise HTTPException(400, f"Action '{action}' is not allowed from status '{status}'. Allowed: {allowed}")
        comment = body.get("comment", "")
        history_entry = {"action": action, "user": user.get("email", ""), "at": _iso_now(), "comment": comment}
        updates = {"updated_at": _iso_now(), "updated_by": user.get("email", "")}

        if action == "delete":
            await db.cons_journals.delete_one({"id": jid, "tenant_id": tid})
            return {"ok": True, "deleted": True}
        if action == "submit":
            ok, by_entity = _jv_balanced(jv.get("lines", []))
            if not ok:
                raise HTTPException(400, f"Journal is not balanced entity-wise: {by_entity}")
            if not jv.get("lines"):
                raise HTTPException(400, "Add at least one journal line before submitting")
            updates["status"] = "submitted"
        elif action == "approve":
            updates["status"] = "approved"
        elif action == "reject":
            updates["status"] = "rejected"
        elif action == "post":
            updates["status"] = "posted"
            updates["posted_at"] = _iso_now()
        elif action == "unpost":
            updates["status"] = "unposted"
        elif action == "edit":
            updates["status"] = "saved"
        elif action in ("history", "print"):
            pass

        new_history = jv.get("history", []) + [history_entry]
        updates["history"] = new_history
        await db.cons_journals.update_one({"id": jid, "tenant_id": tid}, {"$set": updates})

        # Auto Reversing: generate the mirrored reversal journal once posted.
        if action == "post" and jv.get("journal_type") == "Auto Reversing" and jv.get("reversal_period"):
            rev_lines = [{**ln, "debit_amount": ln.get("credit_amount", 0), "credit_amount": ln.get("debit_amount", 0)}
                         for ln in jv.get("lines", [])]
            rev_doc = {
                "id": new_id(), "tenant_id": tid,
                "journal_name": f"{jv['journal_name']} (Reversal)", "journal_type": "Regular",
                "reversal_period": "", "description": f"Auto-reversal of {jv['journal_name']}",
                "supporting_document": "", "scenario": jv.get("scenario", ""), "year": jv.get("year", ""),
                "period": jv["reversal_period"], "lines": rev_lines, "status": "posted",
                "history": [{"action": "auto_reverse", "user": "system", "at": _iso_now(),
                             "comment": f"Auto-generated reversal of journal {jid}"}],
                "created_by": "system", "created_at": _iso_now(), "updated_at": _iso_now(), "updated_by": "system",
                "reversal_of": jid,
            }
            await db.cons_journals.insert_one(dict(rev_doc))

        return await db.cons_journals.find_one({"id": jid, "tenant_id": tid}, {"_id": 0})

    # ===== 5. APPROVAL WORKFLOW MANAGEMENT ======================================
    @api.get("/consolidation/workflow-assignments")
    async def list_workflow_assignments(user: dict = Depends(get_current_user)):
        return await db.cons_workflow_assignments.find({"tenant_id": _tid(user)}, {"_id": 0}).to_list(1000)

    @api.post("/consolidation/workflow-assignments")
    async def upsert_workflow_assignment(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        preparer = (body.get("preparer") or "").strip().lower()
        if not preparer:
            raise HTTPException(400, "Preparer is mandatory")
        reviewers = [r.strip().lower() for r in (body.get("reviewers") or []) if r.strip()]
        if not reviewers:
            raise HTTPException(400, "At least one Reviewer is mandatory")
        doc = {
            "id": body.get("id") or new_id(), "tenant_id": tid,
            "entity": body.get("entity", ""), "scenario": body.get("scenario", ""),
            "year": body.get("year", ""), "period": body.get("period", ""),
            "preparer": preparer, "alt_preparer": (body.get("alt_preparer") or "").strip().lower(),
            "reviewers": reviewers,
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.cons_workflow_assignments.update_one({"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.delete("/consolidation/workflow-assignments/{aid}")
    async def delete_workflow_assignment(aid: str, user: dict = Depends(get_current_user)):
        await db.cons_workflow_assignments.delete_one({"id": aid, "tenant_id": _tid(user)})
        return {"ok": True}

    async def _assignment(tid: str, pov: dict):
        best, best_score = None, -1
        async for d in db.cons_workflow_assignments.find({"tenant_id": tid}, {"_id": 0}):
            score, ok = 0, True
            for k in ("entity", "scenario", "year", "period"):
                v = (d.get(k) or "").strip()
                if v:
                    if v == pov.get(k):
                        score += 1
                    else:
                        ok = False
                        break
            if ok and score > best_score:
                best, best_score = d, score
        return best

    @api.get("/consolidation/sla-settings")
    async def get_sla_settings(user: dict = Depends(get_current_user)):
        doc = await db.cons_sla_settings.find_one({"tenant_id": _tid(user)}, {"_id": 0})
        return doc or {"weekdays_only": True,
                       "rules": {s: {"sla_days": 3, "remind_before_days": 1, "escalation_to": ""} for s in CONS_SLA_STATUSES}}

    @api.post("/consolidation/sla-settings")
    async def save_sla_settings(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        rules_in = body.get("rules") or {}
        clean = {}
        for s in CONS_SLA_STATUSES:
            r = rules_in.get(s) or {}
            sla_days = r.get("sla_days")
            remind_days = r.get("remind_before_days")
            clean[s] = {"sla_days": max(1, int(sla_days) if sla_days not in (None, "") else 3),
                        "remind_before_days": max(0, int(remind_days) if remind_days not in (None, "") else 1),
                        "escalation_to": (r.get("escalation_to") or "").strip()}
        doc = {"tenant_id": tid, "weekdays_only": bool(body.get("weekdays_only", True)), "rules": clean,
               "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        await db.cons_sla_settings.update_one({"tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    def _due_date(sla: dict, status: str) -> str:
        rule = (sla.get("rules") or {}).get(status) or {"sla_days": 3}
        days = int(rule.get("sla_days", 3))
        d = date.today()
        if not sla.get("weekdays_only", True):
            return (d + timedelta(days=days)).isoformat()
        added = 0
        while added < days:
            d += timedelta(days=1)
            if d.weekday() < 5:
                added += 1
        return d.isoformat()

    @api.post("/consolidation/approvals/list")
    async def list_approvals(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        pov = body.get("pov") or {}
        pk = _pov_key(pov.get("entity", ""), pov.get("scenario", ""), pov.get("year", ""), pov.get("period", ""))
        doc = await db.cons_approvals.find_one({"tenant_id": tid, "pov_key": pk}, {"_id": 0})
        assign = await _assignment(tid, pov)
        if not doc:
            doc = {"pov_key": pk, "status": "not_started", "preparer": "", "reviewer_index": 0,
                   "clarification_assignee": "", "history": [], "due_date": None}
        doc["assignment"] = assign
        today = date.today().isoformat()
        doc["overdue"] = bool(doc.get("due_date")) and doc["due_date"] < today and doc["status"] in (
            "submitted", "under_review")
        return doc

    @api.post("/consolidation/approvals/action")
    async def approvals_action(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        pov = body.get("pov") or {}
        pk = _pov_key(pov.get("entity", ""), pov.get("scenario", ""), pov.get("year", ""), pov.get("period", ""))
        action = body.get("action")
        doc = await db.cons_approvals.find_one({"tenant_id": tid, "pov_key": pk}) or {
            "tenant_id": tid, "pov_key": pk, "status": "not_started", "preparer": "", "reviewer_index": 0,
            "clarification_assignee": "", "history": [], "due_date": None, **pov,
        }
        status = doc.get("status", "not_started")
        allowed = CONS_WORKFLOW_ACTIONS_BY_STATUS.get(status, [])
        if action not in allowed:
            raise HTTPException(400, f"Action '{action}' is not allowed from status '{status}'. Allowed: {allowed}")
        sla = await get_sla_settings(user)
        email = user.get("email", "")
        comment = body.get("comment", "")
        notified = []

        if action == "take_ownership":
            doc["preparer"] = email
            if status == "not_started":
                doc["status"] = "working"
        elif action == "submit":
            doc["status"] = "submitted"
            doc["reviewer_index"] = 0
            doc["due_date"] = _due_date(sla, "submitted")
            assign = await _assignment(tid, pov)
            if assign and assign.get("reviewers"):
                notified = [assign["reviewers"][0]]
        elif action == "approve":
            assign = await _assignment(tid, pov)
            reviewers = (assign or {}).get("reviewers", [])
            idx = doc.get("reviewer_index", 0)
            if idx + 1 < len(reviewers):
                doc["reviewer_index"] = idx + 1
                doc["status"] = "under_review"
                notified = [reviewers[idx + 1]]
            else:
                doc["status"] = "approved"
                doc["due_date"] = None
        elif action == "reject":
            doc["status"] = "rejected"
        elif action == "request_clarification":
            doc["status"] = "request_clarification"
            doc["clarification_assignee"] = body.get("assignee") or doc.get("preparer", "")
            notified = [doc["clarification_assignee"]] if doc["clarification_assignee"] else []
        elif action == "reassign":
            assignee = (body.get("assignee") or "").strip().lower()
            if not assignee:
                raise HTTPException(400, "assignee is required to reassign")
            doc["preparer"] = assignee
            notified = [assignee]
        elif action == "promote":
            if status == "request_clarification":
                doc["status"] = "submitted"
            elif status == "approved":
                doc["status"] = "approved"

        doc["history"] = doc.get("history", []) + [{"action": action, "user": email, "at": _iso_now(), "comment": comment}]
        doc.pop("_id", None)
        await db.cons_approvals.update_one({"tenant_id": tid, "pov_key": pk}, {"$set": doc}, upsert=True)
        return {"ok": True, "approval": doc, "notified": notified}

    # ===== 6. CURRENCY TRANSLATION ==============================================
    @api.get("/consolidation/exchange-rates")
    async def list_exchange_rates(entity: str = "", year: str = "", scenario: str = "",
                                   user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if entity: q["entity"] = entity
        if year: q["year"] = year
        if scenario: q["scenario"] = scenario
        return await db.cons_exchange_rates.find(q, {"_id": 0}).to_list(2000)

    @api.post("/consolidation/exchange-rates")
    async def upsert_exchange_rate(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity, year, scenario = body.get("entity", ""), body.get("year", ""), body.get("scenario", "")
        from_currency = (body.get("from_currency") or "").strip()
        rate_type = body.get("rate_type")
        if rate_type not in ("Average Rate", "Ending Rate"):
            raise HTTPException(400, "rate_type must be 'Average Rate' or 'Ending Rate'")
        if not (entity and year and scenario and from_currency):
            raise HTTPException(400, "entity, year, scenario and from_currency are required")
        key = {"tenant_id": tid, "entity": entity, "year": year, "scenario": scenario,
               "from_currency": from_currency, "rate_type": rate_type}
        rates = {}
        for m, v in (body.get("rates") or {}).items():
            if v in (None, ""):
                continue
            try:
                rates[m] = float(v)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Exchange rate for {m} must be a number")
        doc = {**key, "id": body.get("id") or new_id(), "rates": rates,
               "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        await db.cons_exchange_rates.update_one(key, {"$set": doc}, upsert=True)
        return doc

    async def _rate_for(tid: str, entity: str, year: str, scenario: str, currency: str, month: str, kind: str) -> float:
        doc = await db.cons_exchange_rates.find_one(
            {"tenant_id": tid, "entity": entity, "year": year, "scenario": scenario,
             "from_currency": currency, "rate_type": kind})
        if not doc:
            return 1.0
        return float((doc.get("rates") or {}).get(month, 1.0) or 1.0)

    # ===== 7. ACCOUNT MAPPING / GL BALANCES / FINANCIAL STATEMENTS =============
    @api.get("/consolidation/fs-line-items")
    async def fs_line_items(user: dict = Depends(get_current_user)):
        return [{"code": n, "label": lbl} for n, lbl in FS_LINE_ITEMS]

    @api.get("/consolidation/account-mapping")
    async def list_account_mapping(entity: str = "", year: str = "", period: str = "",
                                     user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if entity: q["entity"] = entity
        if year: q["year"] = year
        if period: q["period"] = period
        return await db.cons_account_mapping.find(q, {"_id": 0}).sort("account_code", 1).to_list(5000)

    @api.post("/consolidation/account-mapping")
    async def upsert_account_mapping(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity, year, period = body.get("entity", ""), body.get("year", ""), body.get("period", "")
        account_code = (body.get("account_code") or "").strip()
        if not (entity and year and period and account_code):
            raise HTTPException(400, "entity, year, period and account_code are required")
        fs_line_item = body.get("fs_line_item")
        if fs_line_item not in FS_LINE_ITEM_LABELS:
            raise HTTPException(400, "fs_line_item must be a valid Financial Statement Line Item code")
        doc = {
            "id": body.get("id") or new_id(), "tenant_id": tid, "entity": entity, "year": year, "period": period,
            "account_code": account_code, "account_name": body.get("account_name", ""),
            "fs_line_item": fs_line_item, "fs_line_item_label": FS_LINE_ITEM_LABELS[fs_line_item],
            "sub_category": body.get("sub_category", ""),
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.cons_account_mapping.update_one(
            {"tenant_id": tid, "entity": entity, "year": year, "period": period, "account_code": account_code},
            {"$set": doc}, upsert=True)
        return doc

    @api.delete("/consolidation/account-mapping/{mid}")
    async def delete_account_mapping(mid: str, user: dict = Depends(get_current_user)):
        await db.cons_account_mapping.delete_one({"id": mid, "tenant_id": _tid(user)})
        return {"ok": True}

    @api.get("/consolidation/gl-balances")
    async def list_gl_balances(entity: str = "", year: str = "", period: str = "",
                                user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if entity: q["entity"] = entity
        if year: q["year"] = year
        if period: q["period"] = period
        return await db.cons_gl_balances.find(q, {"_id": 0}).to_list(5000)

    @api.post("/consolidation/gl-balances")
    async def upsert_gl_balance(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity, year, period = body.get("entity", ""), body.get("year", ""), body.get("period", "")
        account_code = (body.get("account_code") or "").strip()
        if not (entity and year and period and account_code):
            raise HTTPException(400, "entity, year, period and account_code are required")
        doc = {
            "tenant_id": tid, "entity": entity, "year": year, "period": period, "account_code": account_code,
            "balance": float(body.get("balance") or 0), "intercompany": body.get("intercompany", ""),
            "source": "manual", "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.cons_gl_balances.update_one(
            {"tenant_id": tid, "entity": entity, "year": year, "period": period, "account_code": account_code},
            {"$set": doc}, upsert=True)
        return doc

    async def _balances_by_line_item(tid: str, entity: str, year: str, period: str) -> dict:
        mapping = await db.cons_account_mapping.find(
            {"tenant_id": tid, "entity": entity, "year": year, "period": period}, {"_id": 0}).to_list(5000)
        balances = await db.cons_gl_balances.find(
            {"tenant_id": tid, "entity": entity, "year": year, "period": period}, {"_id": 0}).to_list(5000)
        bal_by_account = {b["account_code"]: b["balance"] for b in balances}
        out: dict = {}
        for m in mapping:
            out[m["fs_line_item"]] = out.get(m["fs_line_item"], 0.0) + bal_by_account.get(m["account_code"], 0.0)
        return out

    async def _build_statement(tid: str, structure: list, entity: str, year: str, period: str,
                                comparative_year: str = "") -> dict:
        current = await _balances_by_line_item(tid, entity, year, period)
        comparative = await _balances_by_line_item(tid, entity, comparative_year, period) if comparative_year else {}
        sections = []
        grand_total = 0.0
        for sec in structure:
            rows = []
            sec_total = 0.0
            for code in sec["items"]:
                amt = round(current.get(code, 0.0), 2)
                comp = round(comparative.get(code, 0.0), 2) if comparative_year else None
                rows.append({"code": code, "label": FS_LINE_ITEM_LABELS[code], "amount": amt, "comparative": comp})
                sec_total += amt
            sections.append({"key": sec["key"], "label": sec["label"], "rows": rows, "total": round(sec_total, 2)})
            grand_total += sec_total
        return {"entity": entity, "year": year, "period": period, "sections": sections,
                "grand_total": round(grand_total, 2)}

    @api.post("/consolidation/balance-sheet")
    async def balance_sheet(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        bs = await _build_statement(tid, BS_STRUCTURE, body.get("entity", ""), body.get("year", ""),
                                     body.get("period", ""), body.get("comparative_year", ""))
        by_key = {s["key"]: s for s in bs["sections"]}
        total_assets = (by_key.get("noncurrent_assets", {}).get("total", 0) + by_key.get("current_assets", {}).get("total", 0))
        total_equity = by_key.get("capital_reserves", {}).get("total", 0)
        total_liabilities = (by_key.get("noncurrent_liabilities", {}).get("total", 0)
                              + by_key.get("current_liabilities", {}).get("total", 0))
        bs["total_assets"] = round(total_assets, 2)
        bs["total_equity"] = round(total_equity, 2)
        bs["total_liabilities"] = round(total_liabilities, 2)
        bs["total_equity_and_liabilities"] = round(total_equity + total_liabilities, 2)
        bs["difference"] = round(total_assets - (total_equity + total_liabilities), 2)
        return bs

    @api.post("/consolidation/income-statement")
    async def income_statement(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        is_ = await _build_statement(tid, IS_STRUCTURE, body.get("entity", ""), body.get("year", ""),
                                      body.get("period", ""), body.get("comparative_year", ""))
        by_key = {s["key"]: s for s in is_["sections"]}
        revenue = next((r["amount"] for r in by_key.get("profit_or_loss", {}).get("rows", []) if r["code"] == 45), 0)
        direct_costs = next((r["amount"] for r in by_key.get("profit_or_loss", {}).get("rows", []) if r["code"] == 46), 0)
        is_["gross_profit"] = round(revenue - direct_costs, 2)
        is_["profit_before_tax"] = round(is_["gross_profit"] + by_key.get("other_income_expense", {}).get("total", 0), 2)
        return is_

    # ===== 7b. NOTES / DATAFORM ENGINE ==========================================
    @api.get("/consolidation/dataform-templates")
    async def dataform_templates(user: dict = Depends(get_current_user)):
        return [{"code": code, "title": t["title"], "note_no": t["note_no"], "columns": t["columns"],
                 "add_total": t.get("add_total", False)} for code, t in NOTE_TEMPLATES.items()]

    def _row_signed(row: dict, raw: float) -> float:
        d = row.get("direction")
        if d == "decrease":
            return -raw
        return raw

    async def _compute_dataform(tid: str, code: str, entity: str, scenario: str, year: str, period: str,
                                 column_key: str, memo: dict, depth: int = 0) -> dict:
        cache_key = (year, period, column_key)
        if cache_key in memo:
            return memo[cache_key]
        if depth > 50:
            return {}
        template = NOTE_TEMPLATES[code]
        facts_doc = await db.cons_dataform_facts.find_one(
            {"tenant_id": tid, "code": code, "entity": entity, "scenario": scenario, "year": year, "period": period},
            {"_id": 0})
        facts = (facts_doc or {}).get("values", {}).get(column_key, {})
        opening_val = {}
        results: dict = {}
        for row in template["rows"]:
            k, rtype, formula, block = row["key"], row["type"], row.get("formula"), row.get("block", "main")
            if rtype == "HEADING":
                continue
            if formula == "OPENING":
                py, pp = _prior_period(year, period)
                if pp is None:
                    results[k] = 0.0
                else:
                    prev = await _compute_dataform(tid, code, entity, scenario, py, pp, column_key, memo, depth + 1)
                    closing_key = next((r["key"] for r in template["rows"]
                                         if r.get("block") == block and r.get("formula") == "CLOSING"), None)
                    results[k] = prev.get(closing_key, 0.0) if closing_key else 0.0
                opening_val[block] = results[k]
            elif formula == "CLOSING":
                running = opening_val.get(block, 0.0)
                for r2 in template["rows"]:
                    if r2.get("block") != block or r2["key"] == k:
                        continue
                    if r2["type"] in ("MI", "FU", "JN") and r2.get("formula") is None:
                        running += _row_signed(r2, float(facts.get(r2["key"], 0.0)))
                    if r2["key"] == k:
                        break
                results[k] = running
            elif isinstance(formula, tuple) and formula[0] == "SUM":
                total = 0.0
                for ref in formula[1]:
                    neg = ref.startswith("-")
                    rk = ref[1:] if neg else ref
                    v = results.get(rk, float(facts.get(rk, 0.0)))
                    total += (-v if neg else v)
                results[k] = total
            else:
                results[k] = float(facts.get(k, 0.0)) if rtype in ("MI", "FU", "JN", "SC") else facts.get(k, "")
        memo[cache_key] = results
        return results

    @api.get("/consolidation/dataforms/{code}")
    async def get_dataform(code: str, entity: str, scenario: str, year: str, period: str,
                            user: dict = Depends(get_current_user)):
        if code not in NOTE_TEMPLATES:
            raise HTTPException(404, "Unknown dataform code")
        tid = _tid(user)
        template = NOTE_TEMPLATES[code]
        facts_doc = await db.cons_dataform_facts.find_one(
            {"tenant_id": tid, "code": code, "entity": entity, "scenario": scenario, "year": year, "period": period},
            {"_id": 0})
        cols_by_key = {c["key"]: c for c in template["columns"]}
        computed: dict = {}
        for col in template["columns"]:
            ck = col["key"]
            if col.get("readonly"):
                py = _prior_fiscal_year(year)
                comp_facts = await db.cons_dataform_facts.find_one(
                    {"tenant_id": tid, "code": code, "entity": entity, "scenario": scenario, "year": py, "period": period},
                    {"_id": 0})
                comp_values = (comp_facts or {}).get("computed", {}).get("current", {})
                computed[ck] = comp_values
            else:
                memo: dict = {}
                computed[ck] = await _compute_dataform(tid, code, entity, scenario, year, period, ck, memo)
        # Derived "Total" column (sum across declared columns, excluding readonly comparative).
        total_col = {}
        if template.get("add_total"):
            data_cols = [c["key"] for c in template["columns"] if not c.get("readonly")]
            for row in template["rows"]:
                if row["type"] not in ("MI", "FU", "JN", "SC"):
                    continue
                total_col[row["key"]] = sum(computed.get(ck, {}).get(row["key"], 0.0) for ck in data_cols)
        # Persist the computed "current" snapshot so next year's comparative lookup works.
        if (facts_doc or {}).get("values"):
            await db.cons_dataform_facts.update_one(
                {"tenant_id": tid, "code": code, "entity": entity, "scenario": scenario, "year": year, "period": period},
                {"$set": {"computed": computed}})
        return {
            "code": code, "title": template["title"], "note_no": template["note_no"],
            "columns": template["columns"], "add_total": template.get("add_total", False),
            "rows": [{"key": r["key"], "label": r["label"], "type": r["type"], "direction": r.get("direction"),
                      "editable": r.get("formula") is None and r["type"] != "HEADING"} for r in template["rows"]],
            "values": {ck: computed.get(ck, {}) for ck in cols_by_key},
            "total_column": total_col,
            "status": (facts_doc or {}).get("status", "Draft"),
        }

    @api.post("/consolidation/dataforms/{code}")
    async def save_dataform(code: str, body: dict = Body(...), user: dict = Depends(get_current_user)):
        if code not in NOTE_TEMPLATES:
            raise HTTPException(404, "Unknown dataform code")
        tid = _tid(user)
        entity, scenario, year, period = body.get("entity", ""), body.get("scenario", ""), body.get("year", ""), body.get("period", "")
        if not (entity and scenario and year and period):
            raise HTTPException(400, "entity, scenario, year and period are required")
        existing = await db.cons_dataform_facts.find_one(
            {"tenant_id": tid, "code": code, "entity": entity, "scenario": scenario, "year": year, "period": period})
        if existing and existing.get("status") in ("Approved", "Locked"):
            raise HTTPException(409, f"This dataform is {existing['status']} and cannot be edited")
        values = body.get("values") or {}
        status = "Submitted" if body.get("submit") else "Draft"
        doc = {
            "tenant_id": tid, "code": code, "entity": entity, "scenario": scenario, "year": year, "period": period,
            "currency": body.get("currency", ""), "values": values, "status": status,
            "updated_at": _iso_now(), "updated_by": user.get("email", ""),
        }
        await db.cons_dataform_facts.update_one(
            {"tenant_id": tid, "code": code, "entity": entity, "scenario": scenario, "year": year, "period": period},
            {"$set": doc}, upsert=True)
        return doc

    # ===== 7c. Download complete financial statements ===========================
    @api.post("/consolidation/download")
    async def download_statements(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity, year, period = body.get("entity", ""), body.get("year", ""), body.get("period", "")
        bs = await balance_sheet({"entity": entity, "year": year, "period": period,
                                   "comparative_year": body.get("comparative_year", "")}, user)
        is_ = await income_statement({"entity": entity, "year": year, "period": period,
                                      "comparative_year": body.get("comparative_year", "")}, user)
        notes = []
        for code in NOTE_TEMPLATES:
            try:
                notes.append(await get_dataform(code, entity, body.get("scenario", ""), year, period, user))
            except HTTPException:
                continue
        try:
            from io import BytesIO
            import openpyxl
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Balance Sheet"
            ws.append(["Section", "Line Item", "Amount", "Comparative"])
            for sec in bs["sections"]:
                for r in sec["rows"]:
                    ws.append([sec["label"], r["label"], r["amount"], r["comparative"]])
            ws2 = wb.create_sheet("Income Statement")
            ws2.append(["Section", "Line Item", "Amount", "Comparative"])
            for sec in is_["sections"]:
                for r in sec["rows"]:
                    ws2.append([sec["label"], r["label"], r["amount"], r["comparative"]])
            buf = BytesIO()
            wb.save(buf)
            buf.seek(0)
            import base64
            return {"entity": entity, "year": year, "period": period,
                    "excel_base64": base64.b64encode(buf.read()).decode(),
                    "balance_sheet": bs, "income_statement": is_, "notes_count": len(notes)}
        except Exception:
            return {"entity": entity, "year": year, "period": period,
                    "balance_sheet": bs, "income_statement": is_, "notes": notes}

    # ===== 8. CONSOLIDATION PROCESSING & INTERCOMPANY HANDLING ==================
    async def _entity_tree(tid: str, root: str) -> list:
        """All descendant entity codes under ``root`` (root included)."""
        all_codes = [root]
        frontier = [root]
        seen = {root}
        while frontier:
            nxt = []
            for parent in frontier:
                for child in await _children(tid, parent):
                    if child["entity"] not in seen:
                        seen.add(child["entity"])
                        nxt.append(child["entity"])
                        all_codes.append(child["entity"])
            frontier = nxt
        return all_codes

    @api.post("/consolidation/runs/validate")
    async def validate_run(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity, year, period = body.get("entity", ""), body.get("year", ""), body.get("period", "")
        tree = await _entity_tree(tid, entity)
        issues = []
        for e in tree:
            mapping_count = await db.cons_account_mapping.count_documents(
                {"tenant_id": tid, "entity": e, "year": year, "period": period})
            if mapping_count == 0:
                issues.append(f"No Account Mapping found for entity '{e}' in {year}/{period}")
        return {"entity": entity, "tree": tree, "ready": len(issues) == 0, "issues": issues}

    @api.post("/consolidation/runs")
    async def run_consolidation(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity, year, period = body.get("entity", ""), body.get("year", ""), body.get("period", "")
        if not (entity and year and period):
            raise HTTPException(400, "entity, year and period are required")
        tree = await _entity_tree(tid, entity)
        ownership_by_entity = {o["entity"]: o for o in await db.cons_ownership.find({"tenant_id": tid}, {"_id": 0}).to_list(2000)}

        own_balances = await _balances_by_line_item(tid, entity, year, period)
        consolidated = dict(own_balances)
        nci_total = 0.0
        for child in tree:
            if child == entity:
                continue
            own = ownership_by_entity.get(child)
            cons_pct = (own.get("consolidation_pct", 0.0) if own else 0.0) / 100.0
            nci_pct = (own.get("nci_pct", 0.0) if own else 0.0) / 100.0
            child_bal = await _balances_by_line_item(tid, child, year, period)
            for code, amt in child_bal.items():
                consolidated[code] = consolidated.get(code, 0.0) + amt * cons_pct
            equity_total = sum(amt for code, amt in child_bal.items() if 21 <= code <= 32)
            nci_total += equity_total * nci_pct

        # Approved consolidation-level adjustments.
        adjustments = await db.cons_adjustments.find(
            {"tenant_id": tid, "entity": entity, "year": year, "period": period, "status": "Approved"},
            {"_id": 0}).to_list(500)
        for adj in adjustments:
            mapping = await db.cons_account_mapping.find_one(
                {"tenant_id": tid, "entity": entity, "year": year, "period": period, "account_code": adj["account"]})
            code = mapping["fs_line_item"] if mapping else None
            if code:
                consolidated[code] = consolidated.get(code, 0.0) + float(adj.get("debit", 0)) - float(adj.get("credit", 0))

        # Intercompany matching across the entity tree's tagged GL balances.
        ic_rows = []
        balances = await db.cons_gl_balances.find(
            {"tenant_id": tid, "entity": {"$in": tree}, "year": year, "period": period,
             "intercompany": {"$nin": ["", None]}}, {"_id": 0}).to_list(5000)
        seen_pairs = set()
        for b in balances:
            counterparty = (b.get("intercompany") or "").replace("IC_", "")
            pair_key = tuple(sorted([b["entity"], counterparty])) + (b["account_code"],)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            counter_bal = next((x for x in balances if x["entity"] == counterparty
                                 and x.get("intercompany", "").replace("IC_", "") == b["entity"]), None)
            reporting_amt = b["balance"]
            counter_amt = counter_bal["balance"] if counter_bal else None
            if counter_amt is None:
                status_m = "Unmatched"
            elif abs(reporting_amt - counter_amt) < 0.01:
                status_m = "Matched"
            else:
                status_m = "Mismatched"
            ic_rows.append({
                "id": new_id(), "tenant_id": tid, "run_entity": entity, "year": year, "period": period,
                "reporting_entity": b["entity"], "counterparty_entity": counterparty, "account": b["account_code"],
                "reporting_balance": reporting_amt, "counterparty_balance": counter_amt,
                "difference": round(reporting_amt - (counter_amt or 0), 2), "matching_status": status_m,
                "resolution_status": "Pending" if status_m != "Matched" else "Resolved", "comments": "",
            })

        run = {
            "id": new_id(), "tenant_id": tid, "entity": entity, "year": year, "period": period,
            "tree": tree, "results": {FS_LINE_ITEM_LABELS.get(int(k), k): round(v, 2) for k, v in consolidated.items()},
            "nci_total": round(nci_total, 2), "exceptions": [r for r in ic_rows if r["matching_status"] != "Matched"],
            "execution_status": "Completed", "executed_at": _iso_now(), "executed_by": user.get("email", ""),
        }
        await db.cons_runs.insert_one(dict(run))
        if ic_rows:
            await db.cons_ic_reconciliation.delete_many({"tenant_id": tid, "run_entity": entity, "year": year, "period": period})
            await db.cons_ic_reconciliation.insert_many([dict(r) for r in ic_rows])
        run.pop("_id", None)
        return run

    @api.get("/consolidation/runs")
    async def list_runs(entity: str = "", year: str = "", period: str = "", user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if entity: q["entity"] = entity
        if year: q["year"] = year
        if period: q["period"] = period
        return await db.cons_runs.find(q, {"_id": 0}).sort("executed_at", -1).to_list(200)

    @api.get("/consolidation/runs/{rid}")
    async def get_run(rid: str, user: dict = Depends(get_current_user)):
        doc = await db.cons_runs.find_one({"id": rid, "tenant_id": _tid(user)}, {"_id": 0})
        if not doc:
            raise HTTPException(404, "Run not found")
        return doc

    # ===== 8b. IC Reconciliation screen ==========================================
    @api.get("/consolidation/ic-reconciliation")
    async def list_ic_reconciliation(run_entity: str = "", year: str = "", period: str = "", status: str = "",
                                      user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if run_entity: q["run_entity"] = run_entity
        if year: q["year"] = year
        if period: q["period"] = period
        if status: q["matching_status"] = status
        return await db.cons_ic_reconciliation.find(q, {"_id": 0}).to_list(5000)

    @api.post("/consolidation/ic-reconciliation/{rid}")
    async def update_ic_reconciliation(rid: str, body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        updates = {"comments": body.get("comments", ""), "updated_at": _iso_now()}
        if body.get("resolution_status") in ("Pending", "Under Review", "Resolved", "Approved"):
            updates["resolution_status"] = body["resolution_status"]
        await db.cons_ic_reconciliation.update_one({"id": rid, "tenant_id": tid}, {"$set": updates})
        return await db.cons_ic_reconciliation.find_one({"id": rid, "tenant_id": tid}, {"_id": 0})

    # ===== 8c. Consolidation-Level Adjustments ===================================
    @api.get("/consolidation/adjustments")
    async def list_adjustments(entity: str = "", year: str = "", period: str = "",
                                user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if entity: q["entity"] = entity
        if year: q["year"] = year
        if period: q["period"] = period
        return await db.cons_adjustments.find(q, {"_id": 0}).sort("created_at", -1).to_list(2000)

    @api.post("/consolidation/adjustments")
    async def upsert_adjustment(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        entity, year, period = body.get("entity", ""), body.get("year", ""), body.get("period", "")
        account = (body.get("account") or "").strip()
        description = (body.get("description") or "").strip()
        if not (entity and year and period and account and description):
            raise HTTPException(400, "entity, year, period, account and description are required")
        debit, credit = float(body.get("debit") or 0), float(body.get("credit") or 0)
        if (debit > 0) == (credit > 0):
            raise HTTPException(400, "Each adjustment line needs either a Debit or a Credit amount, not both")
        doc = {
            "id": body.get("id") or new_id(), "tenant_id": tid, "entity": entity, "year": year, "period": period,
            "account": account, "intercompany_entity": body.get("intercompany_entity", ""),
            "debit": debit, "credit": credit, "description": description,
            "supporting_document": body.get("supporting_document", ""),
            "status": "Draft", "created_by": user.get("email", ""), "created_at": _iso_now(),
            "history": [{"action": "create", "user": user.get("email", ""), "at": _iso_now()}],
        }
        await db.cons_adjustments.update_one({"id": doc["id"], "tenant_id": tid}, {"$set": doc}, upsert=True)
        return doc

    @api.post("/consolidation/adjustments/{aid}/action")
    async def adjustment_action(aid: str, body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        adj = await db.cons_adjustments.find_one({"id": aid, "tenant_id": tid})
        if not adj:
            raise HTTPException(404, "Adjustment not found")
        action = body.get("action")
        if action == "submit" and adj["status"] == "Draft":
            status = "Submitted"
        elif action == "approve" and adj["status"] == "Submitted":
            status = "Approved"
        elif action == "reject" and adj["status"] in ("Submitted", "Draft"):
            status = "Rejected"
        else:
            raise HTTPException(400, f"Action '{action}' is not allowed from status '{adj['status']}'")
        history = adj.get("history", []) + [{"action": action, "user": user.get("email", ""), "at": _iso_now(),
                                              "comment": body.get("comment", "")}]
        await db.cons_adjustments.update_one({"id": aid, "tenant_id": tid}, {"$set": {"status": status, "history": history}})
        return await db.cons_adjustments.find_one({"id": aid, "tenant_id": tid}, {"_id": 0})

    @api.delete("/consolidation/adjustments/{aid}")
    async def delete_adjustment(aid: str, user: dict = Depends(get_current_user)):
        await db.cons_adjustments.delete_one({"id": aid, "tenant_id": _tid(user)})
        return {"ok": True}

"""My Tasks — unified workflow inbox aggregating pending actions across modules:
treasury maker/checker approvals, EPBCS budget approval workflow, pending AI proposals."""
from fastapi import APIRouter, Depends

SECTION_LABELS = {"revenue": "Revenue Budget", "opex": "OpEx Budget", "capex": "CapEx Budget",
                  "workforce": "Workforce Budget", "financials": "Financial Statements"}
POV_KEYS = ("entity", "division", "scenario", "version")


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def register(api: APIRouter, db, get_current_user) -> None:

    async def _assignment(tid: str, section: str, pov: dict):
        best, best_score = None, -1
        async for d in db.epbcs_workflow_assignments.find({"tenant_id": tid, "section": section}):
            score, ok = 0, True
            for k in POV_KEYS:
                v = (d.get(k) or "").strip()
                if v:
                    if v == (pov.get(k) or ""):
                        score += 1
                    else:
                        ok = False
                        break
            if ok and score > best_score:
                best, best_score = d, score
        return best

    @api.get("/my-tasks")
    async def my_tasks(user: dict = Depends(get_current_user)):
        tid = _tid(user)
        email = (user.get("email") or "").lower()
        is_admin = user.get("role") in ("admin", "product_admin")
        tasks = []

        # 1) Treasury maker/checker approvals — actionable by checker/admin
        if user.get("role") in ("admin", "checker", "product_admin"):
            txns = await db.transactions.find(
                {"status": "pending"}, {"_id": 0}).sort("created_at", -1).to_list(50)
            for t in txns:
                amt = t.get("amount")
                amount = (f"{amt:,.2f} {t.get('currency', '')}".strip()
                          if isinstance(amt, (int, float)) else "")
                tasks.append({
                    "source": "treasury", "source_label": "Treasury Approvals",
                    "title": f"Approve {str(t.get('txn_type', 'transaction')).replace('_', ' ')} — {amount}",
                    "detail": f"{t.get('reference', '')} · {t.get('description', '')} · by {t.get('created_by', '')}",
                    "action_label": "Review", "link": "/approvals",
                    "at": t.get("created_at", ""), "kind": "approval"})

        # 2) EPBCS budget approval workflow
        async for a in db.epbcs_approvals.find(
                {"tenant_id": tid, "status": {"$nin": ["approved"]}}, {"_id": 0, "history": 0}):
            status = a.get("status", "draft")
            if status == "rejected":
                status = "first_pass"
            section = a.get("section", "")
            pov = a.get("pov") or {}
            label = SECTION_LABELS.get(section, section)
            pov_str = " · ".join(v for v in (pov.get(k) for k in POV_KEYS) if v)
            base = {"source": "epbcs", "source_label": "Planning & Budgeting Workflow",
                    "action_label": "Open Workflow", "link": "/planning/financials/approvals",
                    "at": a.get("updated_at", ""), "kind": "workflow"}
            if status == "under_review":
                assign = await _assignment(tid, section, pov)
                reviewer = ((assign or {}).get("reviewer") or "").lower()
                if email == reviewer or is_admin:
                    tasks.append({**base, "title": f"Review & approve {label}",
                                  "detail": f"Under review · {pov_str}"})
            elif status == "awaiting_clarification" \
                    and (a.get("clarification_assignee") or "").lower() == email:
                tasks.append({**base, "title": f"Provide clarification on {label}",
                              "detail": f"Assigned to you · {pov_str}"})
            elif status in ("draft", "first_pass") \
                    and (a.get("owner") or "").lower() == email:
                tasks.append({**base, "title": f"Submit {label} for review",
                              "detail": f"{'First pass' if status == 'first_pass' else 'Draft'} · owned by you · {pov_str}"})

        # 3) Pending AI proposals raised by this user
        for coll, src_label, link in (
                (db.epbcs_ai_proposals, "Planning AI Proposals", "/planning"),
                (db.cam_ai_proposals, "Commodity AI Proposals", "/commodity/dashboard")):
            rows = await coll.find(
                {"tenant_id": tid, "status": "pending", "user_email": email},
                {"_id": 0}).sort("created_at", -1).to_list(25)
            for p in rows:
                tasks.append({
                    "source": "ai", "source_label": src_label,
                    "title": "Confirm or dismiss AI proposal",
                    "detail": p.get("summary", ""),
                    "action_label": "Open Assistant", "link": link,
                    "at": p.get("created_at", ""), "kind": "proposal"})

        tasks.sort(key=lambda t: t.get("at", ""), reverse=True)
        return {"tasks": tasks, "count": len(tasks)}

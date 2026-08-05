"""CAM AI assistant — read tools + confirm-to-apply write proposals."""
from fastapi import APIRouter, Body, Depends, HTTPException

from epbcs_ai import run_agent

from . import helpers as h

CAM_PROMPT = """You are the Vaku Commodity AI Assistant inside a Commodity Asset Management \
(CTRM) module modelled on RightAngle — crude oil, refined products and biofuels: trade capture, \
scheduling & logistics, inventory and back-office reconciliation.

TOOLS (one per turn):
READ:
- get_cam_context {} -> all masters (commodities with group/uom/market price, locations, \
counterparties, transport modes) and record counts.
- list_deals {"status"?, "commodity"?} -> trade deals (deal_no, side, volume, price, delivery \
window, status: open|scheduled|completed|cancelled).
- list_movements {"status"?, "deal_no"?} -> logistics movements (nominated vs actual volume, \
mode, from/to, status: nominated|in_transit|delivered|reconciled).
- get_inventory {} -> stock per location & commodity: opening, receipts, deliveries, closing, \
valuation at market price.
- get_reconciliation {} -> ticket matching per delivered movement: ticketed vs actual volume, \
variance, matched | exception | missing_ticket, plus orphan tickets.
- get_cam_dashboard {} -> net positions per commodity, inventory value, deal counts, recon stats.
WRITE (creates a proposal card the user must confirm):
- propose_deal_create {"side", "commodity", "counterparty", "volume", "price", "price_type"?, \
"price_formula"?, "currency"?, "location", "delivery_start" (YYYY-MM-DD), "delivery_end", \
"transport_mode", "reason"} -> new trade deal (deal number auto-generated).
- propose_deal_update {"deal_no", "changes": {"status"?, "price"?, "volume"?}, "reason"}
- propose_movement_update {"movement_no", "changes": {"status"?, "actual_volume"?, \
"actual_date"?}, "reason"}

RESPONSE FORMAT — reply with ONLY one JSON object, no prose, no code fences:
{"action": "tool", "tool": "<name>", "args": {...}} or {"action": "final", "reply": "<text>"}

RULES:
1. Start with get_cam_context to learn valid codes — never guess.
2. For creation, gather mandatory fields step by step (one short question per turn) in the same \
order as the deal form, showing valid options. Validate volumes/prices positive, dates in order.
3. After a propose_* call, tell the user a proposal card awaits their confirmation.
4. Use thousands separators; **bold** and "-" bullets allowed, never markdown tables.
5. Only discuss this commodity management module and its data."""


def register(api: APIRouter, db, get_current_user, new_id, emergent_key: str) -> None:

    async def _validate_deal_create(tid: str, args: dict):
        clean = await h.validate_deal(db, tid, {**args, "status": "open"})
        clean["reason"] = str(args.get("reason") or "")
        summary = (f"Create {clean['side'].upper()} deal: {clean['volume']:,.0f} {clean['uom']} "
                   f"{clean['commodity']} with {clean['counterparty']} @ "
                   f"{clean['price']:,.2f} {clean['currency']} at {clean['location']}, "
                   f"{clean['delivery_start']} → {clean['delivery_end']} via {clean['transport_mode']}")
        return clean, summary

    async def _validate_deal_update(tid: str, args: dict):
        deal = await db.cam_deals.find_one({"tenant_id": tid, "deal_no": args.get("deal_no", "")})
        if not deal:
            raise HTTPException(400, f"Unknown deal '{args.get('deal_no')}'")
        changes = {}
        c = args.get("changes") or {}
        if "status" in c:
            if c["status"] not in h.DEAL_STATUSES:
                raise HTTPException(400, f"status must be one of {h.DEAL_STATUSES}")
            changes["status"] = c["status"]
        for k in ("price", "volume"):
            if k in c:
                v = float(c[k] or 0)
                if v <= 0:
                    raise HTTPException(400, f"{k} must be a positive number")
                changes[k] = v
        if not changes:
            raise HTTPException(400, "changes must include status, price or volume")
        clean = {"deal_no": deal["deal_no"], "changes": changes,
                 "reason": str(args.get("reason") or "")}
        parts = "; ".join(f"{k}: {deal.get(k)} → {v}" for k, v in changes.items())
        return clean, f"Update deal {deal['deal_no']} ({deal['commodity']}): {parts}"

    async def _validate_move_update(tid: str, args: dict):
        move = await db.cam_movements.find_one(
            {"tenant_id": tid, "movement_no": args.get("movement_no", "")})
        if not move:
            raise HTTPException(400, f"Unknown movement '{args.get('movement_no')}'")
        changes = {}
        c = args.get("changes") or {}
        if "status" in c:
            if c["status"] not in h.MOVE_STATUSES:
                raise HTTPException(400, f"status must be one of {h.MOVE_STATUSES}")
            changes["status"] = c["status"]
        if "actual_volume" in c:
            v = float(c["actual_volume"] or 0)
            if v < 0:
                raise HTTPException(400, "actual_volume must be a positive number")
            changes["actual_volume"] = v
        if "actual_date" in c:
            changes["actual_date"] = str(c["actual_date"])
        if not changes:
            raise HTTPException(400, "changes must include status, actual_volume or actual_date")
        clean = {"movement_no": move["movement_no"], "changes": changes,
                 "reason": str(args.get("reason") or "")}
        parts = "; ".join(f"{k}: {move.get(k)} → {v}" for k, v in changes.items())
        return clean, f"Update movement {move['movement_no']} ({move['commodity']}): {parts}"

    async def _tool(tid: str, user: dict, name: str, args: dict, proposals: list) -> dict:
        if name == "get_cam_context":
            masters = {}
            async for m in db.cam_masters.find({"tenant_id": tid}, {"_id": 0}):
                masters.setdefault(m["kind"], []).append(
                    {"code": m["code"], "name": m["name"], **({"attrs": m["attrs"]} if m.get("attrs") else {})})
            return {"masters": masters,
                    "counts": {"deals": await db.cam_deals.count_documents({"tenant_id": tid}),
                               "movements": await db.cam_movements.count_documents({"tenant_id": tid}),
                               "tickets": await db.cam_tickets.count_documents({"tenant_id": tid})}}
        if name == "list_deals":
            q = {"tenant_id": tid}
            if args.get("status"):
                q["status"] = args["status"]
            if args.get("commodity"):
                q["commodity"] = args["commodity"]
            return {"deals": await db.cam_deals.find(q, {"_id": 0, "tenant_id": 0}).to_list(200)}
        if name == "list_movements":
            q = {"tenant_id": tid}
            if args.get("status"):
                q["status"] = args["status"]
            if args.get("deal_no"):
                q["deal_no"] = args["deal_no"]
            return {"movements": await db.cam_movements.find(q, {"_id": 0, "tenant_id": 0}).to_list(200)}
        if name == "get_inventory":
            return {"rows": await h.inventory(db, tid)}
        if name == "get_reconciliation":
            return await h.reconciliation(db, tid)
        if name == "get_cam_dashboard":
            return await h.dashboard(db, tid)
        if name in ("propose_deal_create", "propose_deal_update", "propose_movement_update"):
            kind = name.replace("propose_", "")
            validate = {"deal_create": _validate_deal_create,
                        "deal_update": _validate_deal_update,
                        "movement_update": _validate_move_update}[kind]
            clean, summary = await validate(tid, args)
            doc = {"id": new_id(), "tenant_id": tid, "user_email": user.get("email", ""),
                   "kind": kind, "args": clean, "summary": summary,
                   "reason": clean.get("reason", ""), "status": "pending", "created_at": h.now_iso()}
            await db.cam_ai_proposals.insert_one(dict(doc))
            doc.pop("_id", None)
            proposals.append(doc)
            return {"proposal_id": doc["id"], "status": "pending", "summary": summary,
                    "note": "Proposal card shown to the user — awaiting confirmation."}
        return {"error": f"Unknown tool '{name}'"}

    @api.post("/cam/ai/chat")
    async def cam_ai_chat(body: dict = Body(...), user: dict = Depends(get_current_user)):
        if not emergent_key:
            raise HTTPException(500, "AI assistant is not configured (missing LLM key)")
        message = (body.get("message") or "").strip()
        if not message:
            raise HTTPException(400, "message required")
        sid = (body.get("session_id") or "").strip() or new_id()
        lang = (body.get("lang") or "en").strip().lower()
        tid = h.tid_of(user)
        history = await db.cam_ai_messages.find(
            {"tenant_id": tid, "session_id": sid}, {"_id": 0}).sort("at", 1).to_list(50)
        proposals: list = []

        async def _exec(name, targs):
            return await _tool(tid, user, name, targs, proposals)

        out = await run_agent(emergent_key, history, message, _exec, system_prompt=CAM_PROMPT, lang=lang)
        engine = ""
        if lang == "ar" and out.get("reply"):
            from watsonx_llm import allam_arabic_polish
            ar = await allam_arabic_polish(db, message, out["reply"])
            if ar:
                out["reply"], engine = ar, "allam"
        await db.cam_ai_messages.insert_many([
            {"tenant_id": tid, "session_id": sid, "role": "user", "text": message,
             "by": user.get("email", ""), "at": h.now_iso()},
            {"tenant_id": tid, "session_id": sid, "role": "assistant", "text": out["reply"],
             "engine": engine,
             "proposal_ids": [p["id"] for p in proposals], "at": h.now_iso()}])
        return {"session_id": sid, "reply": out["reply"], "engine": engine,
                "proposals": [{k: p[k] for k in ("id", "kind", "summary", "reason", "status")}
                              for p in proposals]}

    @api.get("/cam/ai/history")
    async def cam_ai_history(session_id: str = "", user: dict = Depends(get_current_user)):
        tid = h.tid_of(user)
        msgs = await db.cam_ai_messages.find(
            {"tenant_id": tid, "session_id": session_id}, {"_id": 0}).sort("at", 1).to_list(200)
        pids = [pid for m in msgs for pid in m.get("proposal_ids", [])]
        pmap = {}
        if pids:
            async for p in db.cam_ai_proposals.find({"tenant_id": tid, "id": {"$in": pids}}, {"_id": 0}):
                pmap[p["id"]] = {k: p[k] for k in ("id", "kind", "summary", "reason", "status")}
        for m in msgs:
            m["proposals"] = [pmap[pid] for pid in m.pop("proposal_ids", []) if pid in pmap]
        return {"messages": msgs}

    @api.post("/cam/ai/confirm")
    async def cam_ai_confirm(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = h.tid_of(user)
        p = await db.cam_ai_proposals.find_one({"tenant_id": tid, "id": body.get("proposal_id", "")})
        if not p:
            raise HTTPException(404, "Proposal not found")
        if p["status"] != "pending":
            raise HTTPException(400, f"Proposal is already {p['status']}")
        a = p["args"]
        if p["kind"] == "deal_create":
            await h.upsert_deal(db, new_id, tid, user,
                                {k: v for k, v in a.items() if k != "reason"})
        elif p["kind"] == "deal_update":
            deal = await db.cam_deals.find_one({"tenant_id": tid, "deal_no": a["deal_no"]}, {"_id": 0})
            if not deal:
                raise HTTPException(400, f"Deal {a['deal_no']} no longer exists")
            await h.upsert_deal(db, new_id, tid, user, {**deal, **a["changes"]})
        elif p["kind"] == "movement_update":
            move = await db.cam_movements.find_one(
                {"tenant_id": tid, "movement_no": a["movement_no"]}, {"_id": 0})
            if not move:
                raise HTTPException(400, f"Movement {a['movement_no']} no longer exists")
            await h.upsert_movement(db, new_id, tid, user, {**move, **a["changes"]})
        else:
            raise HTTPException(400, "Unknown proposal kind")
        await db.cam_ai_proposals.update_one(
            {"id": p["id"]}, {"$set": {"status": "applied", "applied_at": h.now_iso(),
                                       "applied_by": user.get("email", "")}})
        return {"ok": True, "status": "applied"}

    @api.post("/cam/ai/dismiss")
    async def cam_ai_dismiss(body: dict = Body(...), user: dict = Depends(get_current_user)):
        r = await db.cam_ai_proposals.update_one(
            {"tenant_id": h.tid_of(user), "id": body.get("proposal_id", ""), "status": "pending"},
            {"$set": {"status": "dismissed", "dismissed_at": h.now_iso()}})
        if not r.matched_count:
            raise HTTPException(404, "Pending proposal not found")
        return {"ok": True, "status": "dismissed"}

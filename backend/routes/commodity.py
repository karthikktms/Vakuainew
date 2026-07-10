"""Commodity Asset Management (CAM) — RightAngle-style CTRM for crude, refined products & biofuels.
Trade capture, scheduling & logistics, inventory, back-office reconciliation, dashboard + AI agent.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


MASTER_KINDS = ["commodity", "location", "counterparty", "transport_mode"]
DEAL_STATUSES = ["open", "scheduled", "completed", "cancelled"]
MOVE_STATUSES = ["nominated", "in_transit", "delivered", "reconciled"]
MODES = ["pipeline", "vessel", "rail", "truck"]

DEMO_MASTERS = [
    ("commodity", "WTI", "WTI Crude Oil", {"group": "Crude", "uom": "bbl", "market_price": 78.40}),
    ("commodity", "WCS", "Western Canadian Select", {"group": "Crude", "uom": "bbl", "market_price": 62.10}),
    ("commodity", "RBOB", "RBOB Gasoline", {"group": "Refined", "uom": "bbl", "market_price": 98.30}),
    ("commodity", "ULSD", "Ultra-Low Sulfur Diesel", {"group": "Refined", "uom": "bbl", "market_price": 104.70}),
    ("commodity", "JETA", "Jet A-1", {"group": "Refined", "uom": "bbl", "market_price": 109.20}),
    ("commodity", "B100", "B100 Biodiesel", {"group": "Biofuel", "uom": "gal", "market_price": 4.35}),
    ("commodity", "ETH", "Fuel Ethanol", {"group": "Biofuel", "uom": "gal", "market_price": 2.21}),
    ("location", "HOU-T1", "Houston Terminal 1", {"type": "terminal", "region": "US Gulf Coast", "capacity": 500000}),
    ("location", "CUSH", "Cushing Hub", {"type": "tank_farm", "region": "US Midcon", "capacity": 1200000}),
    ("location", "NOLA", "New Orleans Terminal", {"type": "terminal", "region": "US Gulf Coast", "capacity": 350000}),
    ("location", "CHI-R", "Chicago Rack", {"type": "rack", "region": "US Midwest", "capacity": 150000}),
    ("counterparty", "VITOL", "Vitol Inc.", {"type": "trader", "credit_limit": 25000000}),
    ("counterparty", "PSX", "Phillips 66", {"type": "refiner", "credit_limit": 40000000}),
    ("counterparty", "ADM", "Archer Daniels Midland", {"type": "producer", "credit_limit": 15000000}),
    ("counterparty", "MAGE", "Magellan Midstream", {"type": "carrier", "credit_limit": 10000000}),
    ("transport_mode", "PIPE", "Pipeline", {}),
    ("transport_mode", "VES", "Vessel", {}),
    ("transport_mode", "RAIL", "Rail", {}),
    ("transport_mode", "TRK", "Truck", {}),
]

DEMO_STOCKS = [
    ("HOU-T1", "WTI", 120000), ("HOU-T1", "RBOB", 45000), ("HOU-T1", "ULSD", 60000),
    ("CUSH", "WTI", 480000), ("CUSH", "WCS", 150000),
    ("NOLA", "B100", 90000), ("NOLA", "ETH", 140000), ("CHI-R", "ULSD", 25000),
]

DEMO_DEALS = [
    dict(side="buy", commodity="WTI", counterparty="VITOL", volume=50000, price=77.85,
         price_type="fixed", currency="USD", location="CUSH", delivery_start="2026-07-01",
         delivery_end="2026-07-31", transport_mode="PIPE", status="scheduled"),
    dict(side="sell", commodity="WTI", counterparty="PSX", volume=30000, price=79.10,
         price_type="fixed", currency="USD", location="HOU-T1", delivery_start="2026-07-10",
         delivery_end="2026-07-25", transport_mode="PIPE", status="scheduled"),
    dict(side="buy", commodity="RBOB", counterparty="PSX", volume=25000, price=97.60,
         price_type="formula", price_formula="NYMEX RBOB avg + 0.45", currency="USD",
         location="HOU-T1", delivery_start="2026-08-01", delivery_end="2026-08-31",
         transport_mode="VES", status="open"),
    dict(side="sell", commodity="ULSD", counterparty="VITOL", volume=20000, price=105.25,
         price_type="fixed", currency="USD", location="CHI-R", delivery_start="2026-07-05",
         delivery_end="2026-07-20", transport_mode="RAIL", status="completed"),
    dict(side="buy", commodity="B100", counterparty="ADM", volume=60000, price=4.28,
         price_type="fixed", currency="USD", location="NOLA", delivery_start="2026-07-01",
         delivery_end="2026-07-31", transport_mode="TRK", status="scheduled"),
    dict(side="sell", commodity="ETH", counterparty="ADM", volume=45000, price=2.26,
         price_type="formula", price_formula="CBOT ETH + 0.05", currency="USD",
         location="NOLA", delivery_start="2026-08-01", delivery_end="2026-08-15",
         transport_mode="RAIL", status="open"),
    dict(side="buy", commodity="WCS", counterparty="VITOL", volume=40000, price=61.75,
         price_type="fixed", currency="USD", location="CUSH", delivery_start="2026-06-01",
         delivery_end="2026-06-30", transport_mode="PIPE", status="completed"),
    dict(side="sell", commodity="JETA", counterparty="PSX", volume=15000, price=110.00,
         price_type="fixed", currency="USD", location="HOU-T1", delivery_start="2026-09-01",
         delivery_end="2026-09-30", transport_mode="PIPE", status="open"),
]

# (deal_idx, mode, from, to, nominated, actual, sched, actual_date, status)
DEMO_MOVES = [
    (0, "PIPE", "HOU-T1", "CUSH", 25000, 24950, "2026-07-08", "2026-07-09", "delivered"),
    (0, "PIPE", "HOU-T1", "CUSH", 25000, 0, "2026-07-22", "", "nominated"),
    (1, "PIPE", "CUSH", "HOU-T1", 30000, 29980, "2026-07-15", "2026-07-16", "delivered"),
    (3, "RAIL", "HOU-T1", "CHI-R", 20000, 19875, "2026-07-12", "2026-07-14", "reconciled"),
    (4, "TRK", "NOLA", "NOLA", 30000, 30110, "2026-07-10", "2026-07-11", "delivered"),
    (4, "TRK", "NOLA", "NOLA", 30000, 0, "2026-07-28", "", "in_transit"),
    (6, "PIPE", "CUSH", "CUSH", 40000, 40000, "2026-06-20", "2026-06-21", "reconciled"),
]

# (move_idx, volume, date, source)
DEMO_TICKETS = [
    (0, 24950, "2026-07-09", "terminal"), (2, 29980, "2026-07-16", "terminal"),
    (3, 19875, "2026-07-14", "carrier"), (4, 29650, "2026-07-11", "carrier"),
    (6, 40000, "2026-06-21", "terminal"),
]


def register(api: APIRouter, db, get_current_user, *, new_id, emergent_key: str = "") -> None:

    # ===== Masters ==========================================================
    @api.get("/cam/masters")
    async def list_masters(kind: str = "", user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if kind:
            q["kind"] = kind
        return await db.cam_masters.find(q, {"_id": 0}).sort("code", 1).to_list(1000)

    @api.post("/cam/masters")
    async def upsert_master(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        kind = body.get("kind", "")
        if kind not in MASTER_KINDS:
            raise HTTPException(400, f"kind must be one of {MASTER_KINDS}")
        code = (body.get("code") or "").strip().upper()
        name = (body.get("name") or "").strip()
        if not code:
            raise HTTPException(400, "Code is mandatory")
        if not name:
            raise HTTPException(400, "Name is mandatory")
        existing = await db.cam_masters.find_one({"tenant_id": tid, "kind": kind, "code": code})
        if existing and existing.get("id") != body.get("id"):
            raise HTTPException(400, f"A {kind} with code '{code}' already exists")
        doc = {"id": body.get("id") or new_id(), "tenant_id": tid, "kind": kind,
               "code": code, "name": name, "attrs": body.get("attrs") or {},
               "updated_at": _now(), "updated_by": user.get("email", "")}
        await db.cam_masters.update_one({"tenant_id": tid, "id": doc["id"]},
                                        {"$set": doc}, upsert=True)
        return {k: v for k, v in doc.items() if k != "_id"}

    @api.delete("/cam/masters/{mid}")
    async def delete_master(mid: str, user: dict = Depends(get_current_user)):
        await db.cam_masters.delete_one({"tenant_id": _tid(user), "id": mid})
        return {"ok": True}

    async def _codes(tid: str, kind: str) -> dict:
        out = {}
        async for m in db.cam_masters.find({"tenant_id": tid, "kind": kind}):
            out[m["code"]] = m
        return out

    # ===== Deals ============================================================
    async def _validate_deal(tid: str, body: dict) -> dict:
        for k, lbl in (("commodity", "Commodity"), ("counterparty", "Counterparty"),
                       ("location", "Location"), ("delivery_start", "Delivery Start"),
                       ("delivery_end", "Delivery End"), ("transport_mode", "Transport Mode")):
            if not str(body.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        if body.get("side") not in ("buy", "sell"):
            raise HTTPException(400, "side must be buy or sell")
        for kind, key in (("commodity", "commodity"), ("counterparty", "counterparty"),
                          ("location", "location"), ("transport_mode", "transport_mode")):
            if body[key] not in await _codes(tid, kind):
                raise HTTPException(400, f"Unknown {kind} '{body[key]}'")
        try:
            volume = float(body.get("volume", 0) or 0)
            price = float(body.get("price", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Volume and Price must be valid numbers")
        if volume <= 0:
            raise HTTPException(400, "Volume must be a positive number")
        if body.get("price_type", "fixed") == "fixed" and price <= 0:
            raise HTTPException(400, "Price must be a positive number for fixed-price deals")
        if body["delivery_end"] < body["delivery_start"]:
            raise HTTPException(400, "Delivery End must be on or after Delivery Start")
        status = body.get("status", "open")
        if status not in DEAL_STATUSES:
            raise HTTPException(400, f"status must be one of {DEAL_STATUSES}")
        return {"side": body["side"], "commodity": body["commodity"],
                "counterparty": body["counterparty"], "volume": volume,
                "uom": (await _codes(tid, "commodity"))[body["commodity"]]["attrs"].get("uom", "bbl"),
                "price": price, "price_type": body.get("price_type", "fixed"),
                "price_formula": body.get("price_formula", ""),
                "currency": body.get("currency", "USD"), "location": body["location"],
                "delivery_start": body["delivery_start"], "delivery_end": body["delivery_end"],
                "transport_mode": body["transport_mode"], "status": status}

    async def _next_no(tid: str, coll, prefix: str) -> str:
        n = await coll.count_documents({"tenant_id": tid}) + 1
        return f"{prefix}-{datetime.now(timezone.utc).year}-{n:04d}"

    @api.get("/cam/deals")
    async def list_deals(status: str = "", commodity: str = "",
                         user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if status:
            q["status"] = status
        if commodity:
            q["commodity"] = commodity
        return await db.cam_deals.find(q, {"_id": 0}).sort("deal_no", -1).to_list(500)

    @api.post("/cam/deals")
    async def upsert_deal(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        clean = await _validate_deal(tid, body)
        if body.get("id"):
            doc = await db.cam_deals.find_one({"tenant_id": tid, "id": body["id"]})
            if not doc:
                raise HTTPException(404, "Deal not found")
            deal_no, did = doc["deal_no"], doc["id"]
        else:
            deal_no, did = await _next_no(tid, db.cam_deals, "D"), new_id()
        doc = {"id": did, "tenant_id": tid, "deal_no": deal_no, **clean,
               "updated_at": _now(), "updated_by": user.get("email", "")}
        await db.cam_deals.update_one({"tenant_id": tid, "id": did}, {"$set": doc}, upsert=True)
        return {k: v for k, v in doc.items() if k != "_id"}

    @api.delete("/cam/deals/{did}")
    async def delete_deal(did: str, user: dict = Depends(get_current_user)):
        tid = _tid(user)
        deal = await db.cam_deals.find_one({"tenant_id": tid, "id": did})
        if deal and await db.cam_movements.count_documents(
                {"tenant_id": tid, "deal_no": deal["deal_no"]}):
            raise HTTPException(400, "Deal has movements — delete or reassign them first")
        await db.cam_deals.delete_one({"tenant_id": tid, "id": did})
        return {"ok": True}

    # ===== Movements ========================================================
    @api.get("/cam/movements")
    async def list_movements(status: str = "", deal_no: str = "",
                             user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tid(user)}
        if status:
            q["status"] = status
        if deal_no:
            q["deal_no"] = deal_no
        return await db.cam_movements.find(q, {"_id": 0}).sort("movement_no", -1).to_list(500)

    @api.post("/cam/movements")
    async def upsert_movement(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        deal = await db.cam_deals.find_one({"tenant_id": tid, "deal_no": body.get("deal_no", "")})
        if not deal:
            raise HTTPException(400, f"Unknown deal '{body.get('deal_no')}'")
        locs = await _codes(tid, "location")
        for k, lbl in (("mode", "Transport Mode"), ("from_location", "From Location"),
                       ("to_location", "To Location"), ("scheduled_date", "Scheduled Date")):
            if not str(body.get(k) or "").strip():
                raise HTTPException(400, f"{lbl} is mandatory")
        for k in ("from_location", "to_location"):
            if body[k] not in locs:
                raise HTTPException(400, f"Unknown location '{body[k]}'")
        try:
            nominated = float(body.get("nominated_volume", 0) or 0)
            actual = float(body.get("actual_volume", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Volumes must be valid numbers")
        if nominated <= 0:
            raise HTTPException(400, "Nominated volume must be a positive number")
        if actual < 0:
            raise HTTPException(400, "Actual volume must be a positive number")
        status = body.get("status", "nominated")
        if status not in MOVE_STATUSES:
            raise HTTPException(400, f"status must be one of {MOVE_STATUSES}")
        if body.get("id"):
            doc = await db.cam_movements.find_one({"tenant_id": tid, "id": body["id"]})
            if not doc:
                raise HTTPException(404, "Movement not found")
            move_no, mid = doc["movement_no"], doc["id"]
        else:
            move_no, mid = await _next_no(tid, db.cam_movements, "M"), new_id()
        doc = {"id": mid, "tenant_id": tid, "movement_no": move_no,
               "deal_no": deal["deal_no"], "commodity": deal["commodity"],
               "mode": body["mode"], "from_location": body["from_location"],
               "to_location": body["to_location"], "nominated_volume": nominated,
               "actual_volume": actual, "scheduled_date": body["scheduled_date"],
               "actual_date": body.get("actual_date", ""), "status": status,
               "updated_at": _now(), "updated_by": user.get("email", "")}
        await db.cam_movements.update_one({"tenant_id": tid, "id": mid}, {"$set": doc}, upsert=True)
        return {k: v for k, v in doc.items() if k != "_id"}

    @api.delete("/cam/movements/{mid}")
    async def delete_movement(mid: str, user: dict = Depends(get_current_user)):
        await db.cam_movements.delete_one({"tenant_id": _tid(user), "id": mid})
        return {"ok": True}

    # ===== Tickets & Reconciliation =========================================
    @api.get("/cam/tickets")
    async def list_tickets(user: dict = Depends(get_current_user)):
        return await db.cam_tickets.find({"tenant_id": _tid(user)}, {"_id": 0}) \
            .sort("ticket_no", -1).to_list(1000)

    @api.post("/cam/tickets")
    async def upsert_ticket(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        move = await db.cam_movements.find_one(
            {"tenant_id": tid, "movement_no": body.get("movement_no", "")})
        if not move:
            raise HTTPException(400, f"Unknown movement '{body.get('movement_no')}'")
        try:
            volume = float(body.get("volume", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Volume must be a valid number")
        if volume <= 0:
            raise HTTPException(400, "Volume must be a positive number")
        if not body.get("ticket_date"):
            raise HTTPException(400, "Ticket Date is mandatory")
        tno = body.get("ticket_no") or await _next_no(tid, db.cam_tickets, "T")
        doc = {"id": body.get("id") or new_id(), "tenant_id": tid, "ticket_no": tno,
               "movement_no": move["movement_no"], "volume": volume,
               "ticket_date": body["ticket_date"], "source": body.get("source", "terminal"),
               "updated_at": _now(), "updated_by": user.get("email", "")}
        await db.cam_tickets.update_one({"tenant_id": tid, "id": doc["id"]},
                                        {"$set": doc}, upsert=True)
        return {k: v for k, v in doc.items() if k != "_id"}

    @api.delete("/cam/tickets/{tid_}")
    async def delete_ticket(tid_: str, user: dict = Depends(get_current_user)):
        await db.cam_tickets.delete_one({"tenant_id": _tid(user), "id": tid_})
        return {"ok": True}

    async def _reconciliation(tid: str) -> dict:
        moves = await db.cam_movements.find(
            {"tenant_id": tid, "status": {"$in": ["delivered", "reconciled"]}},
            {"_id": 0}).to_list(500)
        tickets = await db.cam_tickets.find({"tenant_id": tid}, {"_id": 0}).to_list(2000)
        by_move = {}
        for t in tickets:
            by_move.setdefault(t["movement_no"], []).append(t)
        rows, matched, exceptions, missing = [], 0, 0, 0
        for m in moves:
            tks = by_move.get(m["movement_no"], [])
            ticketed = round(sum(t["volume"] for t in tks), 2)
            actual = m.get("actual_volume", 0)
            variance = round(ticketed - actual, 2)
            tol = abs(actual) * 0.005
            if not tks:
                status = "missing_ticket"
                missing += 1
            elif abs(variance) <= max(tol, 1):
                status = "matched"
                matched += 1
            else:
                status = "exception"
                exceptions += 1
            rows.append({"movement_no": m["movement_no"], "deal_no": m["deal_no"],
                         "commodity": m["commodity"], "mode": m["mode"],
                         "actual_volume": actual, "ticketed_volume": ticketed,
                         "variance": variance, "tickets": [t["ticket_no"] for t in tks],
                         "match_status": status})
        orphans = [t for t in tickets
                   if t["movement_no"] not in {m["movement_no"] for m in moves}]
        return {"rows": rows, "matched": matched, "exceptions": exceptions,
                "missing_tickets": missing,
                "orphan_tickets": [{k: t[k] for k in ("ticket_no", "movement_no", "volume")}
                                   for t in orphans]}

    @api.get("/cam/reconciliation")
    async def reconciliation(user: dict = Depends(get_current_user)):
        return await _reconciliation(_tid(user))

    # ===== Inventory ========================================================
    async def _inventory(tid: str) -> list:
        commodities = await _codes(tid, "commodity")
        stocks = await db.cam_stocks.find({"tenant_id": tid}, {"_id": 0}).to_list(500)
        moves = await db.cam_movements.find(
            {"tenant_id": tid, "status": {"$in": ["delivered", "reconciled"]}}).to_list(1000)
        keys = {(s["location"], s["commodity"]) for s in stocks}
        for m in moves:
            keys.add((m["to_location"], m["commodity"]))
            keys.add((m["from_location"], m["commodity"]))
        opening = {(s["location"], s["commodity"]): s.get("opening", 0) for s in stocks}
        rows = []
        for loc, com in sorted(keys):
            rec = sum(m.get("actual_volume", 0) for m in moves
                      if m["to_location"] == loc and m["commodity"] == com
                      and m["from_location"] != loc)
            iss = sum(m.get("actual_volume", 0) for m in moves
                      if m["from_location"] == loc and m["commodity"] == com
                      and m["to_location"] != loc)
            op = opening.get((loc, com), 0)
            closing = round(op + rec - iss, 2)
            price = float(commodities.get(com, {}).get("attrs", {}).get("market_price", 0) or 0)
            rows.append({"location": loc, "commodity": com,
                         "uom": commodities.get(com, {}).get("attrs", {}).get("uom", "bbl"),
                         "opening": op, "receipts": rec, "deliveries": iss,
                         "closing": closing, "market_price": price,
                         "valuation": round(closing * price, 2)})
        return rows

    @api.get("/cam/inventory")
    async def inventory(user: dict = Depends(get_current_user)):
        return {"rows": await _inventory(_tid(user))}

    @api.post("/cam/stocks")
    async def set_opening(body: dict = Body(...), user: dict = Depends(get_current_user)):
        tid = _tid(user)
        loc, com = body.get("location", ""), body.get("commodity", "")
        if loc not in await _codes(tid, "location") or com not in await _codes(tid, "commodity"):
            raise HTTPException(400, "Unknown location or commodity")
        try:
            opening = float(body.get("opening", 0) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Opening must be a valid number")
        if opening < 0:
            raise HTTPException(400, "Opening stock must be a positive number")
        await db.cam_stocks.update_one(
            {"tenant_id": tid, "location": loc, "commodity": com},
            {"$set": {"tenant_id": tid, "location": loc, "commodity": com,
                      "opening": opening, "updated_at": _now()}}, upsert=True)
        return {"ok": True}

    # ===== Dashboard ========================================================
    async def _dashboard(tid: str) -> dict:
        deals = await db.cam_deals.find(
            {"tenant_id": tid, "status": {"$ne": "cancelled"}}, {"_id": 0}).to_list(1000)
        pos = {}
        for d in deals:
            p = pos.setdefault(d["commodity"], {"buy": 0, "sell": 0, "uom": d.get("uom", "bbl")})
            p[d["side"]] += d["volume"]
        positions = [{"commodity": c, "buy": v["buy"], "sell": v["sell"],
                      "net": round(v["buy"] - v["sell"], 2), "uom": v["uom"]}
                     for c, v in sorted(pos.items())]
        inv = await _inventory(tid)
        recon = await _reconciliation(tid)
        moves = await db.cam_movements.find({"tenant_id": tid}, {"_id": 0}) \
            .sort("scheduled_date", -1).to_list(8)
        return {"positions": positions,
                "inventory_value": round(sum(r["valuation"] for r in inv), 2),
                "inventory_rows": len(inv),
                "open_deals": sum(1 for d in deals if d["status"] == "open"),
                "scheduled_deals": sum(1 for d in deals if d["status"] == "scheduled"),
                "recon": {"matched": recon["matched"], "exceptions": recon["exceptions"],
                          "missing_tickets": recon["missing_tickets"],
                          "orphan_tickets": len(recon["orphan_tickets"])},
                "recent_movements": moves}

    @api.get("/cam/dashboard")
    async def dashboard(user: dict = Depends(get_current_user)):
        return await _dashboard(_tid(user))

    # ===== Demo seed ========================================================
    @api.post("/cam/seed-demo")
    async def seed_demo(user: dict = Depends(get_current_user)):
        tid = _tid(user)
        if await db.cam_masters.count_documents({"tenant_id": tid}):
            return {"ok": True, "note": "already seeded"}
        for kind, code, name, attrs in DEMO_MASTERS:
            await db.cam_masters.insert_one(
                {"id": new_id(), "tenant_id": tid, "kind": kind, "code": code,
                 "name": name, "attrs": attrs, "updated_at": _now(), "updated_by": "seed"})
        for loc, com, op in DEMO_STOCKS:
            await db.cam_stocks.insert_one(
                {"tenant_id": tid, "location": loc, "commodity": com,
                 "opening": op, "updated_at": _now()})
        deal_nos = []
        for i, d in enumerate(DEMO_DEALS, 1):
            no = f"D-2026-{i:04d}"
            deal_nos.append(no)
            uom = next(a["uom"] for k, c, n, a in DEMO_MASTERS
                       if k == "commodity" and c == d["commodity"])
            await db.cam_deals.insert_one(
                {"id": new_id(), "tenant_id": tid, "deal_no": no, "uom": uom,
                 "price_formula": d.get("price_formula", ""), **d,
                 "updated_at": _now(), "updated_by": "seed"})
        move_nos = []
        for i, (di, mode, frm, to, nom, act, sched, adate, status) in enumerate(DEMO_MOVES, 1):
            no = f"M-2026-{i:04d}"
            move_nos.append(no)
            await db.cam_movements.insert_one(
                {"id": new_id(), "tenant_id": tid, "movement_no": no,
                 "deal_no": deal_nos[di], "commodity": DEMO_DEALS[di]["commodity"],
                 "mode": mode, "from_location": frm, "to_location": to,
                 "nominated_volume": nom, "actual_volume": act,
                 "scheduled_date": sched, "actual_date": adate, "status": status,
                 "updated_at": _now(), "updated_by": "seed"})
        for i, (mi, vol, date, source) in enumerate(DEMO_TICKETS, 1):
            await db.cam_tickets.insert_one(
                {"id": new_id(), "tenant_id": tid, "ticket_no": f"T-2026-{i:04d}",
                 "movement_no": move_nos[mi], "volume": vol, "ticket_date": date,
                 "source": source, "updated_at": _now(), "updated_by": "seed"})
        return {"ok": True, "masters": len(DEMO_MASTERS), "deals": len(DEMO_DEALS),
                "movements": len(DEMO_MOVES), "tickets": len(DEMO_TICKETS)}

    # ===== AI Agent =========================================================
    from epbcs_ai import run_agent as _ai_run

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

    async def _cam_validate_deal_create(tid: str, args: dict):
        clean = await _validate_deal(tid, {**args, "status": "open"})
        clean["reason"] = str(args.get("reason") or "")
        summary = (f"Create {clean['side'].upper()} deal: {clean['volume']:,.0f} {clean['uom']} "
                   f"{clean['commodity']} with {clean['counterparty']} @ "
                   f"{clean['price']:,.2f} {clean['currency']} at {clean['location']}, "
                   f"{clean['delivery_start']} → {clean['delivery_end']} via {clean['transport_mode']}")
        return clean, summary

    async def _cam_validate_deal_update(tid: str, args: dict):
        deal = await db.cam_deals.find_one({"tenant_id": tid, "deal_no": args.get("deal_no", "")})
        if not deal:
            raise HTTPException(400, f"Unknown deal '{args.get('deal_no')}'")
        changes = {}
        c = args.get("changes") or {}
        if "status" in c:
            if c["status"] not in DEAL_STATUSES:
                raise HTTPException(400, f"status must be one of {DEAL_STATUSES}")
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

    async def _cam_validate_move_update(tid: str, args: dict):
        move = await db.cam_movements.find_one(
            {"tenant_id": tid, "movement_no": args.get("movement_no", "")})
        if not move:
            raise HTTPException(400, f"Unknown movement '{args.get('movement_no')}'")
        changes = {}
        c = args.get("changes") or {}
        if "status" in c:
            if c["status"] not in MOVE_STATUSES:
                raise HTTPException(400, f"status must be one of {MOVE_STATUSES}")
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

    async def _cam_tool(tid: str, user: dict, name: str, args: dict, proposals: list) -> dict:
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
            return {"rows": await _inventory(tid)}
        if name == "get_reconciliation":
            return await _reconciliation(tid)
        if name == "get_cam_dashboard":
            return await _dashboard(tid)
        if name in ("propose_deal_create", "propose_deal_update", "propose_movement_update"):
            kind = name.replace("propose_", "")
            validate = {"deal_create": _cam_validate_deal_create,
                        "deal_update": _cam_validate_deal_update,
                        "movement_update": _cam_validate_move_update}[kind]
            clean, summary = await validate(tid, args)
            doc = {"id": new_id(), "tenant_id": tid, "user_email": user.get("email", ""),
                   "kind": kind, "args": clean, "summary": summary,
                   "reason": clean.get("reason", ""), "status": "pending", "created_at": _now()}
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
        tid = _tid(user)
        history = await db.cam_ai_messages.find(
            {"tenant_id": tid, "session_id": sid}, {"_id": 0}).sort("at", 1).to_list(50)
        proposals: list = []

        async def _exec(name, targs):
            return await _cam_tool(tid, user, name, targs, proposals)

        out = await _ai_run(emergent_key, history, message, _exec, system_prompt=CAM_PROMPT)
        await db.cam_ai_messages.insert_many([
            {"tenant_id": tid, "session_id": sid, "role": "user", "text": message,
             "by": user.get("email", ""), "at": _now()},
            {"tenant_id": tid, "session_id": sid, "role": "assistant", "text": out["reply"],
             "proposal_ids": [p["id"] for p in proposals], "at": _now()}])
        return {"session_id": sid, "reply": out["reply"],
                "proposals": [{k: p[k] for k in ("id", "kind", "summary", "reason", "status")}
                              for p in proposals]}

    @api.get("/cam/ai/history")
    async def cam_ai_history(session_id: str = "", user: dict = Depends(get_current_user)):
        tid = _tid(user)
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
        tid = _tid(user)
        p = await db.cam_ai_proposals.find_one({"tenant_id": tid, "id": body.get("proposal_id", "")})
        if not p:
            raise HTTPException(404, "Proposal not found")
        if p["status"] != "pending":
            raise HTTPException(400, f"Proposal is already {p['status']}")
        a = p["args"]
        if p["kind"] == "deal_create":
            await upsert_deal(body={k: v for k, v in a.items() if k != "reason"}, user=user)
        elif p["kind"] == "deal_update":
            deal = await db.cam_deals.find_one({"tenant_id": tid, "deal_no": a["deal_no"]}, {"_id": 0})
            if not deal:
                raise HTTPException(400, f"Deal {a['deal_no']} no longer exists")
            await upsert_deal(body={**deal, **a["changes"]}, user=user)
        elif p["kind"] == "movement_update":
            move = await db.cam_movements.find_one(
                {"tenant_id": tid, "movement_no": a["movement_no"]}, {"_id": 0})
            if not move:
                raise HTTPException(400, f"Movement {a['movement_no']} no longer exists")
            await upsert_movement(body={**move, **a["changes"]}, user=user)
        else:
            raise HTTPException(400, "Unknown proposal kind")
        await db.cam_ai_proposals.update_one(
            {"id": p["id"]}, {"$set": {"status": "applied", "applied_at": _now(),
                                       "applied_by": user.get("email", "")}})
        return {"ok": True, "status": "applied"}

    @api.post("/cam/ai/dismiss")
    async def cam_ai_dismiss(body: dict = Body(...), user: dict = Depends(get_current_user)):
        r = await db.cam_ai_proposals.update_one(
            {"tenant_id": _tid(user), "id": body.get("proposal_id", ""), "status": "pending"},
            {"$set": {"status": "dismissed", "dismissed_at": _now()}})
        if not r.matched_count:
            raise HTTPException(404, "Pending proposal not found")
        return {"ok": True, "status": "dismissed"}

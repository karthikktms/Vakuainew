"""Shared helpers & business logic for the Commodity Asset Management (CAM) module."""
from datetime import datetime, timezone

from fastapi import HTTPException

MASTER_KINDS = ["commodity", "location", "counterparty", "transport_mode"]
DEAL_STATUSES = ["open", "scheduled", "completed", "cancelled"]
MOVE_STATUSES = ["nominated", "in_transit", "delivered", "reconciled"]


def tid_of(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def codes(db, tid: str, kind: str) -> dict:
    out = {}
    async for m in db.cam_masters.find({"tenant_id": tid, "kind": kind}):
        out[m["code"]] = m
    return out


async def next_no(db, tid: str, coll, prefix: str) -> str:
    n = await coll.count_documents({"tenant_id": tid}) + 1
    return f"{prefix}-{datetime.now(timezone.utc).year}-{n:04d}"


async def validate_deal(db, tid: str, body: dict) -> dict:
    for k, lbl in (("commodity", "Commodity"), ("counterparty", "Counterparty"),
                   ("location", "Location"), ("delivery_start", "Delivery Start"),
                   ("delivery_end", "Delivery End"), ("transport_mode", "Transport Mode")):
        if not str(body.get(k) or "").strip():
            raise HTTPException(400, f"{lbl} is mandatory")
    if body.get("side") not in ("buy", "sell"):
        raise HTTPException(400, "side must be buy or sell")
    commodities = await codes(db, tid, "commodity")
    for kind, key, valid in (("commodity", "commodity", commodities),
                             ("counterparty", "counterparty", None),
                             ("location", "location", None),
                             ("transport_mode", "transport_mode", None)):
        pool = valid if valid is not None else await codes(db, tid, kind)
        if body[key] not in pool:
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
            "uom": commodities[body["commodity"]]["attrs"].get("uom", "bbl"),
            "price": price, "price_type": body.get("price_type", "fixed"),
            "price_formula": body.get("price_formula", ""),
            "currency": body.get("currency", "USD"), "location": body["location"],
            "delivery_start": body["delivery_start"], "delivery_end": body["delivery_end"],
            "transport_mode": body["transport_mode"], "status": status}


async def upsert_deal(db, new_id, tid: str, user: dict, body: dict) -> dict:
    clean = await validate_deal(db, tid, body)
    if body.get("id"):
        doc = await db.cam_deals.find_one({"tenant_id": tid, "id": body["id"]})
        if not doc:
            raise HTTPException(404, "Deal not found")
        deal_no, did = doc["deal_no"], doc["id"]
    else:
        deal_no, did = await next_no(db, tid, db.cam_deals, "D"), new_id()
    doc = {"id": did, "tenant_id": tid, "deal_no": deal_no, **clean,
           "updated_at": now_iso(), "updated_by": user.get("email", "")}
    await db.cam_deals.update_one({"tenant_id": tid, "id": did}, {"$set": doc}, upsert=True)
    return {k: v for k, v in doc.items() if k != "_id"}


async def upsert_movement(db, new_id, tid: str, user: dict, body: dict) -> dict:
    deal = await db.cam_deals.find_one({"tenant_id": tid, "deal_no": body.get("deal_no", "")})
    if not deal:
        raise HTTPException(400, f"Unknown deal '{body.get('deal_no')}'")
    locs = await codes(db, tid, "location")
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
        move_no, mid = await next_no(db, tid, db.cam_movements, "M"), new_id()
    doc = {"id": mid, "tenant_id": tid, "movement_no": move_no,
           "deal_no": deal["deal_no"], "commodity": deal["commodity"],
           "mode": body["mode"], "from_location": body["from_location"],
           "to_location": body["to_location"], "nominated_volume": nominated,
           "actual_volume": actual, "scheduled_date": body["scheduled_date"],
           "actual_date": body.get("actual_date", ""), "status": status,
           "updated_at": now_iso(), "updated_by": user.get("email", "")}
    await db.cam_movements.update_one({"tenant_id": tid, "id": mid}, {"$set": doc}, upsert=True)
    return {k: v for k, v in doc.items() if k != "_id"}


async def reconciliation(db, tid: str) -> dict:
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


async def inventory(db, tid: str) -> list:
    commodities = await codes(db, tid, "commodity")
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


async def dashboard(db, tid: str) -> dict:
    deals = await db.cam_deals.find(
        {"tenant_id": tid, "status": {"$ne": "cancelled"}}, {"_id": 0}).to_list(1000)
    pos = {}
    for d in deals:
        p = pos.setdefault(d["commodity"], {"buy": 0, "sell": 0, "uom": d.get("uom", "bbl")})
        p[d["side"]] += d["volume"]
    positions = [{"commodity": c, "buy": v["buy"], "sell": v["sell"],
                  "net": round(v["buy"] - v["sell"], 2), "uom": v["uom"]}
                 for c, v in sorted(pos.items())]
    inv = await inventory(db, tid)
    recon = await reconciliation(db, tid)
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

"""CAM demo seed — realistic crude/refined/biofuel sample data."""
from fastapi import APIRouter, Depends

from . import helpers as h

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


def register(api: APIRouter, db, get_current_user, new_id) -> None:

    @api.post("/cam/seed-demo")
    async def seed_demo(user: dict = Depends(get_current_user)):
        tid = h.tid_of(user)
        if await db.cam_masters.count_documents({"tenant_id": tid}):
            return {"ok": True, "note": "already seeded"}
        for kind, code, name, attrs in DEMO_MASTERS:
            await db.cam_masters.insert_one(
                {"id": new_id(), "tenant_id": tid, "kind": kind, "code": code,
                 "name": name, "attrs": attrs, "updated_at": h.now_iso(), "updated_by": "seed"})
        for loc, com, op in DEMO_STOCKS:
            await db.cam_stocks.insert_one(
                {"tenant_id": tid, "location": loc, "commodity": com,
                 "opening": op, "updated_at": h.now_iso()})
        deal_nos = []
        for i, d in enumerate(DEMO_DEALS, 1):
            no = f"D-2026-{i:04d}"
            deal_nos.append(no)
            uom = next(a["uom"] for k, c, n, a in DEMO_MASTERS
                       if k == "commodity" and c == d["commodity"])
            await db.cam_deals.insert_one(
                {"id": new_id(), "tenant_id": tid, "deal_no": no, "uom": uom,
                 "price_formula": d.get("price_formula", ""), **d,
                 "updated_at": h.now_iso(), "updated_by": "seed"})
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
                 "updated_at": h.now_iso(), "updated_by": "seed"})
        for i, (mi, vol, date, source) in enumerate(DEMO_TICKETS, 1):
            await db.cam_tickets.insert_one(
                {"id": new_id(), "tenant_id": tid, "ticket_no": f"T-2026-{i:04d}",
                 "movement_no": move_nos[mi], "volume": vol, "ticket_date": date,
                 "source": source, "updated_at": h.now_iso(), "updated_by": "seed"})
        return {"ok": True, "masters": len(DEMO_MASTERS), "deals": len(DEMO_DEALS),
                "movements": len(DEMO_MOVES), "tickets": len(DEMO_TICKETS)}

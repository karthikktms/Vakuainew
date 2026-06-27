"""PDF export for the ALM Asset Register.

Standalone module so the heavy `reportlab` imports + table-building logic
don't bloat ``routes/alm.py``. ``build_asset_register_pdf()`` is the only
public entry point — it loads the four collections it needs, builds a
landscape A4 PDF and returns the bytes buffer + filename.
"""
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from alm_helpers import _now_iso


async def build_asset_register_pdf(db, user: dict):
    """Return ``(BytesIO, filename)`` for the Asset Register report."""
    rows = await db.alm_assets.find({}, {"_id": 0}).sort("created_at", -1).to_list(5000)
    pids = list({r.get("product_id") for r in rows if r.get("product_id")})
    prods = {p["id"]: p for p in await db.alm_products.find({"id": {"$in": pids}}, {"_id": 0}).to_list(2000)} if pids else {}
    lids = list({r.get("current_location_id") for r in rows if r.get("current_location_id")})
    locs = {loc["id"]: loc for loc in await db.alm_locations.find({"id": {"$in": lids}}, {"_id": 0}).to_list(2000)} if lids else {}
    sids = list({r.get("site_id") for r in rows if r.get("site_id")})
    sites = {s["id"]: s for s in await db.alm_sites.find({"id": {"$in": sids}}, {"_id": 0}).to_list(2000)} if sids else {}

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                            leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm,
                            title="Asset Register")
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>Asset Register</b>", styles["Title"]),
        Paragraph(f"Generated {_now_iso()[:19].replace('T', ' ')} UTC · {len(rows)} assets · "
                  f"by {user.get('email', '')}", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]

    header = ["Asset Tag", "Serial", "Product", "Location", "Site", "Project",
              "Status", "Cost", "Acquired"]
    data = [header]
    total_cost = 0.0
    for r in rows:
        p = prods.get(r.get("product_id"), {})
        loc = locs.get(r.get("current_location_id"), {})
        s = sites.get(r.get("site_id"), {})
        cost = r.get("cost") or 0
        total_cost += cost
        data.append([
            r.get("asset_tag", ""),
            r.get("serial_number", "") or "—",
            f"{p.get('code', '')} — {p.get('name', '')}".strip(" —"),
            loc.get("name", "") or "—",
            s.get("site_number", "") or "—",
            r.get("project_code", "") or "—",
            (r.get("status") or "").replace("_", " "),
            f"{cost:,.2f}",
            r.get("acquired_date", "") or "—",
        ])
    data.append(["", "", "", "", "", "", "TOTAL", f"{total_cost:,.2f}", ""])

    table = Table(data, repeatRows=1,
                  colWidths=[28*mm, 30*mm, 55*mm, 35*mm, 22*mm, 22*mm, 28*mm, 25*mm, 22*mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0020C2")),
        ("TEXTCOLOR",  (0, 0), (-1, 0), colors.white),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, -1), 8),
        ("ALIGN",      (7, 1), (7, -1), "RIGHT"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F3F4F6")),
        ("FONTNAME",   (0, -1), (-1, -1), "Helvetica-Bold"),
        ("GRID",       (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F9FAFB")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(table)
    doc.build(story)
    buf.seek(0)
    return buf, f"asset-register-{_now_iso()[:10]}.pdf"

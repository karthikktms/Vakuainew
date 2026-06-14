"""Asset Lifecycle Management (ALM) routes.

10 sub-modules: Product Master, Site Master, Location Master, Plan to Procure,
Receiving Process, Asset Tracking, Movement of Items, Asset Capitalization,
Asset Maintenance, Asset Retirement, plus an ALM dashboard summary, CSV import
for masters, and a PDF export of the asset register.

Wired in via ``register(api_router, db, get_current_user)`` from ``server.py``
so we avoid circular imports while keeping a single Mongo client and auth dep.
"""
import csv
import io
from datetime import datetime, timezone
from typing import List, Literal, Optional
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


# ---------- Pydantic models ----------
class ALMProductIn(BaseModel):
    code: str
    name: str
    description: Optional[str] = ""
    classification: Optional[str] = ""
    category: Optional[str] = ""
    manufacturer: Optional[str] = ""
    mfg_part_number: Optional[str] = ""
    oss_mapping: Optional[str] = ""
    uom: Optional[str] = "EA"
    substitutes: Optional[List[str]] = []
    cross_refs: Optional[List[str]] = []
    attributes: Optional[dict] = {}
    active: Optional[bool] = True


class ALMSiteIn(BaseModel):
    site_number: str
    name: str
    network_attributes: Optional[dict] = {}
    property_location: Optional[str] = ""
    asset_register_location: Optional[str] = ""
    hr_location: Optional[str] = ""
    inventory_location: Optional[str] = ""
    address: Optional[str] = ""
    country: Optional[str] = ""


class ALMLocationIn(BaseModel):
    code: str
    name: str
    address: Optional[str] = ""
    hz_location: Optional[str] = ""
    location_type: Optional[Literal["warehouse", "project_site", "office", "fixed_asset", "other"]] = "other"
    mapped_site_id: Optional[str] = None


class ALMProcurementPlanIn(BaseModel):
    product_id: str
    qty: float
    project_code: Optional[str] = ""
    plan_date: str
    procurement_category: Optional[str] = ""
    notes: Optional[str] = ""


class ALMReceiptIn(BaseModel):
    po_number: str
    product_id: str
    qty_received: float
    serials: Optional[List[str]] = []
    substitute_product_id: Optional[str] = None
    receiving_location_id: Optional[str] = None
    received_date: str
    project_code: Optional[str] = ""
    notes: Optional[str] = ""


class GeoPoint(BaseModel):
    latitude: float
    longitude: float
    accuracy_m: Optional[float] = None    # GPS accuracy in metres
    captured_at: Optional[str] = ""        # ISO datetime — when this fix was taken
    source: Optional[Literal["manual", "device_gps", "import", "survey"]] = "manual"


class ALMAssetIn(BaseModel):
    asset_tag: str
    serial_number: Optional[str] = ""
    product_id: str
    current_location_id: Optional[str] = None
    site_id: Optional[str] = None
    project_code: Optional[str] = ""
    status: Optional[Literal["in_stock", "in_service", "in_transit", "under_maintenance", "retired"]] = "in_stock"
    acquired_date: Optional[str] = ""
    cost: Optional[float] = 0.0
    notes: Optional[str] = ""
    # ---- Geo / linear extensions (telecom + facilities) ----
    asset_form: Optional[Literal["point", "linear"]] = "point"
    coords: Optional[GeoPoint] = None              # for point assets (tower, cabinet, generator)
    start_coords: Optional[GeoPoint] = None        # for linear assets (fiber, pipeline, cable trench)
    end_coords: Optional[GeoPoint] = None
    route_coords: Optional[list[GeoPoint]] = None  # polyline waypoints — if omitted we'll draw start→end
    length_m: Optional[float] = None               # measured length in metres (linear only)
    span_label: Optional[str] = ""                  # e.g. "Burj Khalifa MDF → Etisalat Junction"


class ALMAssetGeoIn(BaseModel):
    """Lightweight body for the dedicated GPS update endpoint — used by mobile
    technicians who only need to push a fresh fix to an existing asset."""
    coords: Optional[GeoPoint] = None
    start_coords: Optional[GeoPoint] = None
    end_coords: Optional[GeoPoint] = None
    route_coords: Optional[list[GeoPoint]] = None
    length_m: Optional[float] = None


class ALMMovementIn(BaseModel):
    asset_id: str
    from_location_id: Optional[str] = None
    to_location_id: str
    movement_date: str
    reason: Optional[str] = ""
    performed_by: Optional[str] = ""


class ALMCapitalizationIn(BaseModel):
    asset_id: str
    cap_date: str
    cost: float
    depreciation_category: Optional[str] = ""
    useful_life_years: Optional[float] = 5
    cip_account: Optional[str] = ""
    notes: Optional[str] = ""


class ALMMaintenanceIn(BaseModel):
    asset_id: str
    work_order_no: str
    maintenance_type: Literal["preventive", "corrective"] = "preventive"
    description: Optional[str] = ""
    labor_cost: Optional[float] = 0.0
    material_cost: Optional[float] = 0.0
    service_provider: Optional[str] = ""
    scheduled_date: Optional[str] = ""
    completed_date: Optional[str] = ""
    status: Optional[Literal["open", "in_progress", "completed", "cancelled"]] = "open"
    notes: Optional[str] = ""


class ALMRetirementIn(BaseModel):
    asset_id: str
    retire_date: str
    reason: Optional[str] = ""
    salvage_value: Optional[float] = 0.0
    disposal_method: Optional[Literal["sold", "scrapped", "donated", "lost", "other"]] = "other"
    gain_loss: Optional[float] = 0.0
    notes: Optional[str] = ""


def register(api: APIRouter, db, get_current_user) -> None:
    """Attach ALM routes to ``api`` using the given Mongo ``db`` and auth dep."""

    def _doc(payload: dict, user: dict) -> dict:
        return {
            "id": _new_id(),
            **payload,
            "created_by": user["id"],
            "created_at": _now_iso(),
        }

    # ----- Product Master -----
    @api.get("/alm/products")
    async def alm_products_list(user: dict = Depends(get_current_user)):
        return await db.alm_products.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)

    @api.post("/alm/products")
    async def alm_products_create(body: ALMProductIn, user: dict = Depends(get_current_user)):
        if await db.alm_products.find_one({"code": body.code}):
            raise HTTPException(400, "Product code already exists")
        doc = _doc(body.model_dump(), user)
        await db.alm_products.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.delete("/alm/products/{pid}")
    async def alm_products_delete(pid: str, user: dict = Depends(get_current_user)):
        await db.alm_products.delete_one({"id": pid})
        return {"status": "deleted"}

    # ----- Site Master -----
    @api.get("/alm/sites")
    async def alm_sites_list(user: dict = Depends(get_current_user)):
        return await db.alm_sites.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)

    @api.post("/alm/sites")
    async def alm_sites_create(body: ALMSiteIn, user: dict = Depends(get_current_user)):
        if await db.alm_sites.find_one({"site_number": body.site_number}):
            raise HTTPException(400, "Site number already exists")
        doc = _doc(body.model_dump(), user)
        await db.alm_sites.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.delete("/alm/sites/{sid}")
    async def alm_sites_delete(sid: str, user: dict = Depends(get_current_user)):
        await db.alm_sites.delete_one({"id": sid})
        return {"status": "deleted"}

    # ----- Location Master -----
    @api.get("/alm/locations")
    async def alm_locations_list(user: dict = Depends(get_current_user)):
        return await db.alm_locations.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)

    @api.post("/alm/locations")
    async def alm_locations_create(body: ALMLocationIn, user: dict = Depends(get_current_user)):
        if await db.alm_locations.find_one({"code": body.code}):
            raise HTTPException(400, "Location code already exists")
        doc = _doc(body.model_dump(), user)
        await db.alm_locations.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.delete("/alm/locations/{lid}")
    async def alm_locations_delete(lid: str, user: dict = Depends(get_current_user)):
        await db.alm_locations.delete_one({"id": lid})
        return {"status": "deleted"}

    # ----- Plan to Procure -----
    @api.get("/alm/procurement-plans")
    async def alm_pp_list(user: dict = Depends(get_current_user)):
        rows = await db.alm_procurement_plans.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
        pids = list({r.get("product_id") for r in rows if r.get("product_id")})
        prods = {p["id"]: p for p in await db.alm_products.find({"id": {"$in": pids}}, {"_id": 0}).to_list(2000)} if pids else {}
        for r in rows:
            p = prods.get(r.get("product_id"))
            r["product_code"] = p["code"] if p else ""
            r["product_name"] = p["name"] if p else ""
        return rows

    @api.post("/alm/procurement-plans")
    async def alm_pp_create(body: ALMProcurementPlanIn, user: dict = Depends(get_current_user)):
        if not await db.alm_products.find_one({"id": body.product_id}):
            raise HTTPException(400, "Invalid product_id")
        doc = _doc({**body.model_dump(), "status": "planned"}, user)
        await db.alm_procurement_plans.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.post("/alm/procurement-plans/{pid}/generate-pr")
    async def alm_pp_generate_pr(pid: str, user: dict = Depends(get_current_user)):
        plan = await db.alm_procurement_plans.find_one({"id": pid})
        if not plan:
            raise HTTPException(404, "Plan not found")
        pr_no = f"PR-{plan['id'][:8].upper()}"
        await db.alm_procurement_plans.update_one(
            {"id": pid},
            {"$set": {"status": "pr_generated", "pr_number": pr_no, "pr_generated_at": _now_iso()}},
        )
        return {"status": "ok", "pr_number": pr_no}

    @api.delete("/alm/procurement-plans/{pid}")
    async def alm_pp_delete(pid: str, user: dict = Depends(get_current_user)):
        await db.alm_procurement_plans.delete_one({"id": pid})
        return {"status": "deleted"}

    # ----- Receiving -----
    @api.get("/alm/receipts")
    async def alm_receipts_list(user: dict = Depends(get_current_user)):
        rows = await db.alm_receipts.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
        pids = list({r.get("product_id") for r in rows if r.get("product_id")})
        prods = {p["id"]: p for p in await db.alm_products.find({"id": {"$in": pids}}, {"_id": 0}).to_list(2000)} if pids else {}
        lids = list({r.get("receiving_location_id") for r in rows if r.get("receiving_location_id")})
        locs = {loc["id"]: loc for loc in await db.alm_locations.find({"id": {"$in": lids}}, {"_id": 0}).to_list(2000)} if lids else {}
        for r in rows:
            p = prods.get(r.get("product_id"))
            loc = locs.get(r.get("receiving_location_id"))
            r["product_code"] = p["code"] if p else ""
            r["product_name"] = p["name"] if p else ""
            r["receiving_location_name"] = loc["name"] if loc else ""
        return rows

    @api.post("/alm/receipts")
    async def alm_receipts_create(body: ALMReceiptIn, user: dict = Depends(get_current_user)):
        product = await db.alm_products.find_one({"id": body.product_id})
        if not product:
            raise HTTPException(400, "Invalid product_id")
        doc = _doc(body.model_dump(), user)
        await db.alm_receipts.insert_one(doc)

        serials = body.serials or []
        n_assets = len(serials) if serials else int(body.qty_received)
        created = []
        for i in range(n_assets):
            sn = serials[i] if i < len(serials) else ""
            asset_tag = f"AST-{product['code']}-{(await db.alm_assets.count_documents({})) + 1:06d}"
            asset_doc = {
                "id": _new_id(),
                "asset_tag": asset_tag,
                "serial_number": sn,
                "product_id": body.product_id,
                "current_location_id": body.receiving_location_id,
                "site_id": None,
                "project_code": body.project_code or "",
                "status": "in_stock",
                "acquired_date": body.received_date,
                "cost": 0.0,
                "notes": f"Auto-created from receipt PO {body.po_number}",
                "created_by": user["id"],
                "created_at": _now_iso(),
                "receipt_id": doc["id"],
            }
            await db.alm_assets.insert_one(asset_doc)
            created.append(asset_tag)

        doc.pop("_id", None)
        return {**doc, "assets_created": created}

    @api.delete("/alm/receipts/{rid}")
    async def alm_receipts_delete(rid: str, user: dict = Depends(get_current_user)):
        await db.alm_receipts.delete_one({"id": rid})
        return {"status": "deleted"}

    # ----- Assets (Asset Tracking) -----
    @api.get("/alm/assets")
    async def alm_assets_list(user: dict = Depends(get_current_user)):
        rows = await db.alm_assets.find({}, {"_id": 0}).sort("created_at", -1).to_list(5000)
        pids = list({r.get("product_id") for r in rows if r.get("product_id")})
        prods = {p["id"]: p for p in await db.alm_products.find({"id": {"$in": pids}}, {"_id": 0}).to_list(2000)} if pids else {}
        lids = list({r.get("current_location_id") for r in rows if r.get("current_location_id")})
        locs = {loc["id"]: loc for loc in await db.alm_locations.find({"id": {"$in": lids}}, {"_id": 0}).to_list(2000)} if lids else {}
        sids = list({r.get("site_id") for r in rows if r.get("site_id")})
        sites = {s["id"]: s for s in await db.alm_sites.find({"id": {"$in": sids}}, {"_id": 0}).to_list(2000)} if sids else {}
        for r in rows:
            p = prods.get(r.get("product_id"))
            loc = locs.get(r.get("current_location_id"))
            s = sites.get(r.get("site_id"))
            r["product_code"] = p["code"] if p else ""
            r["product_name"] = p["name"] if p else ""
            r["current_location_name"] = loc["name"] if loc else ""
            r["site_number"] = s["site_number"] if s else ""
        return rows

    @api.post("/alm/assets")
    async def alm_assets_create(body: ALMAssetIn, user: dict = Depends(get_current_user)):
        if not await db.alm_products.find_one({"id": body.product_id}):
            raise HTTPException(400, "Invalid product_id")
        doc = _doc(body.model_dump(), user)
        await db.alm_assets.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.delete("/alm/assets/{aid}")
    async def alm_assets_delete(aid: str, user: dict = Depends(get_current_user)):
        await db.alm_assets.delete_one({"id": aid})
        return {"status": "deleted"}

    # ----- Asset geo (live GPS update + map list) -----
    @api.put("/alm/assets/{aid}/geo")
    async def alm_assets_set_geo(aid: str, body: ALMAssetGeoIn,
                                   user: dict = Depends(get_current_user)):
        """Push a fresh GPS fix to an existing asset. Used by mobile techs.

        - For ``asset_form='point'`` assets, only ``coords`` is needed
        - For ``asset_form='linear'`` assets, ``start_coords`` + ``end_coords``
          (and optionally a ``route_coords`` polyline) are needed
        Writes a row into ``alm_geo_history`` so we keep an audit trail of every
        fix (useful for telecom field-survey traceability).
        """
        existing = await db.alm_assets.find_one({"id": aid}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "Asset not found")
        update: dict = {}
        payload = body.model_dump(exclude_none=True)
        for k in ("coords", "start_coords", "end_coords", "route_coords", "length_m"):
            if k in payload:
                update[k] = payload[k]
        if not update:
            raise HTTPException(400, "No geo fields provided")
        update["geo_updated_at"] = datetime.now(timezone.utc).isoformat()
        update["geo_updated_by"] = user.get("email", "")
        await db.alm_assets.update_one({"id": aid}, {"$set": update})
        # Audit trail
        await db.alm_geo_history.insert_one({
            "id": _new_id(), "asset_id": aid, "snapshot": update,
            "captured_by": user.get("email", ""),
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"ok": True, "asset_id": aid, **update}

    @api.get("/alm/assets/{aid}/geo-history")
    async def alm_assets_geo_history(aid: str, user: dict = Depends(get_current_user)):
        rows = await db.alm_geo_history.find({"asset_id": aid}, {"_id": 0}).sort("created_at", -1).to_list(200)
        return rows

    @api.get("/alm/assets-map")
    async def alm_assets_map(user: dict = Depends(get_current_user)):
        """Return every asset that has geo data, in a shape ready for a map view.

        Filters out assets with no coords/start_coords so the front-end doesn't
        render pins at (0,0).
        """
        rows = await db.alm_assets.find({}, {"_id": 0}).to_list(5000)
        out = []
        for a in rows:
            form = a.get("asset_form") or "point"
            has_point  = form == "point" and isinstance(a.get("coords"), dict) and a["coords"].get("latitude") is not None
            has_linear = form == "linear" and isinstance(a.get("start_coords"), dict) and isinstance(a.get("end_coords"), dict)
            if not (has_point or has_linear):
                continue
            out.append({
                "id": a["id"], "asset_tag": a.get("asset_tag", ""),
                "status": a.get("status"),
                "asset_form": form, "span_label": a.get("span_label", ""),
                "coords": a.get("coords"),
                "start_coords": a.get("start_coords"),
                "end_coords": a.get("end_coords"),
                "route_coords": a.get("route_coords"),
                "length_m": a.get("length_m"),
                "site_id": a.get("site_id"),
                "geo_updated_at": a.get("geo_updated_at", ""),
            })
        return out

    # ----- Movement -----
    @api.get("/alm/movements")
    async def alm_movements_list(user: dict = Depends(get_current_user)):
        rows = await db.alm_movements.find({}, {"_id": 0}).sort("created_at", -1).to_list(5000)
        aids = list({r.get("asset_id") for r in rows if r.get("asset_id")})
        assets = {a["id"]: a for a in await db.alm_assets.find({"id": {"$in": aids}}, {"_id": 0}).to_list(5000)} if aids else {}
        lids = list({lid for r in rows for lid in (r.get("from_location_id"), r.get("to_location_id")) if lid})
        locs = {loc["id"]: loc for loc in await db.alm_locations.find({"id": {"$in": lids}}, {"_id": 0}).to_list(2000)} if lids else {}
        for r in rows:
            a = assets.get(r.get("asset_id"))
            r["asset_tag"] = a["asset_tag"] if a else ""
            r["from_location_name"] = locs.get(r.get("from_location_id"), {}).get("name", "")
            r["to_location_name"] = locs.get(r.get("to_location_id"), {}).get("name", "")
        return rows

    @api.post("/alm/movements")
    async def alm_movements_create(body: ALMMovementIn, user: dict = Depends(get_current_user)):
        asset = await db.alm_assets.find_one({"id": body.asset_id})
        if not asset:
            raise HTTPException(400, "Invalid asset_id")
        from_loc = asset.get("current_location_id")
        payload = body.model_dump()
        payload["from_location_id"] = from_loc
        doc = _doc(payload, user)
        await db.alm_movements.insert_one(doc)
        # Preserve in_service / under_maintenance / retired; only flip empty/in_transit to in_stock.
        update = {"current_location_id": body.to_location_id}
        if asset.get("status") in (None, "in_transit"):
            update["status"] = "in_stock"
        await db.alm_assets.update_one({"id": body.asset_id}, {"$set": update})
        doc.pop("_id", None)
        return doc

    @api.delete("/alm/movements/{mid}")
    async def alm_movements_delete(mid: str, user: dict = Depends(get_current_user)):
        await db.alm_movements.delete_one({"id": mid})
        return {"status": "deleted"}

    # ----- Capitalization -----
    @api.get("/alm/capitalizations")
    async def alm_cap_list(user: dict = Depends(get_current_user)):
        rows = await db.alm_capitalizations.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
        aids = list({r.get("asset_id") for r in rows if r.get("asset_id")})
        assets = {a["id"]: a for a in await db.alm_assets.find({"id": {"$in": aids}}, {"_id": 0}).to_list(5000)} if aids else {}
        for r in rows:
            a = assets.get(r.get("asset_id"))
            r["asset_tag"] = a["asset_tag"] if a else ""
            r["serial_number"] = a.get("serial_number", "") if a else ""
        return rows

    @api.post("/alm/capitalizations")
    async def alm_cap_create(body: ALMCapitalizationIn, user: dict = Depends(get_current_user)):
        if not await db.alm_assets.find_one({"id": body.asset_id}):
            raise HTTPException(400, "Invalid asset_id")
        doc = _doc(body.model_dump(), user)
        await db.alm_capitalizations.insert_one(doc)
        await db.alm_assets.update_one(
            {"id": body.asset_id},
            {"$set": {"status": "in_service", "cost": body.cost, "capitalized_at": body.cap_date}},
        )
        doc.pop("_id", None)
        return doc

    @api.delete("/alm/capitalizations/{cid}")
    async def alm_cap_delete(cid: str, user: dict = Depends(get_current_user)):
        await db.alm_capitalizations.delete_one({"id": cid})
        return {"status": "deleted"}

    # ----- Maintenance -----
    @api.get("/alm/maintenance")
    async def alm_maint_list(user: dict = Depends(get_current_user)):
        rows = await db.alm_maintenance.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
        aids = list({r.get("asset_id") for r in rows if r.get("asset_id")})
        assets = {a["id"]: a for a in await db.alm_assets.find({"id": {"$in": aids}}, {"_id": 0}).to_list(5000)} if aids else {}
        for r in rows:
            a = assets.get(r.get("asset_id"))
            r["asset_tag"] = a["asset_tag"] if a else ""
            r["total_cost"] = (r.get("labor_cost", 0) or 0) + (r.get("material_cost", 0) or 0)
        return rows

    @api.post("/alm/maintenance")
    async def alm_maint_create(body: ALMMaintenanceIn, user: dict = Depends(get_current_user)):
        if not await db.alm_assets.find_one({"id": body.asset_id}):
            raise HTTPException(400, "Invalid asset_id")
        doc = _doc(body.model_dump(), user)
        await db.alm_maintenance.insert_one(doc)
        if body.status in ("open", "in_progress"):
            await db.alm_assets.update_one({"id": body.asset_id}, {"$set": {"status": "under_maintenance"}})
        doc.pop("_id", None)
        return doc

    @api.post("/alm/maintenance/{mid}/complete")
    async def alm_maint_complete(mid: str, user: dict = Depends(get_current_user)):
        wo = await db.alm_maintenance.find_one({"id": mid})
        if not wo:
            raise HTTPException(404, "Work order not found")
        await db.alm_maintenance.update_one(
            {"id": mid},
            {"$set": {"status": "completed", "completed_date": _now_iso()}},
        )
        await db.alm_assets.update_one({"id": wo["asset_id"]}, {"$set": {"status": "in_service"}})
        return {"status": "ok"}

    @api.delete("/alm/maintenance/{mid}")
    async def alm_maint_delete(mid: str, user: dict = Depends(get_current_user)):
        await db.alm_maintenance.delete_one({"id": mid})
        return {"status": "deleted"}

    # ----- Retirement -----
    @api.get("/alm/retirements")
    async def alm_retire_list(user: dict = Depends(get_current_user)):
        rows = await db.alm_retirements.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
        aids = list({r.get("asset_id") for r in rows if r.get("asset_id")})
        assets = {a["id"]: a for a in await db.alm_assets.find({"id": {"$in": aids}}, {"_id": 0}).to_list(5000)} if aids else {}
        for r in rows:
            a = assets.get(r.get("asset_id"))
            r["asset_tag"] = a["asset_tag"] if a else ""
            r["asset_cost"] = a.get("cost", 0) if a else 0
            r["serial_number"] = a.get("serial_number", "") if a else ""
        return rows

    @api.post("/alm/retirements")
    async def alm_retire_create(body: ALMRetirementIn, user: dict = Depends(get_current_user)):
        asset = await db.alm_assets.find_one({"id": body.asset_id})
        if not asset:
            raise HTTPException(400, "Invalid asset_id")
        cost = asset.get("cost", 0) or 0
        gain_loss = (body.salvage_value or 0) - cost
        payload = body.model_dump()
        payload["gain_loss"] = gain_loss
        doc = _doc(payload, user)
        await db.alm_retirements.insert_one(doc)
        await db.alm_assets.update_one(
            {"id": body.asset_id},
            {"$set": {"status": "retired", "retired_at": body.retire_date}},
        )
        doc.pop("_id", None)
        return doc

    @api.delete("/alm/retirements/{rid}")
    async def alm_retire_delete(rid: str, user: dict = Depends(get_current_user)):
        await db.alm_retirements.delete_one({"id": rid})
        return {"status": "deleted"}

    # ----- Summary -----
    @api.get("/alm/summary")
    async def alm_summary(user: dict = Depends(get_current_user)):
        return {
            "products": await db.alm_products.count_documents({}),
            "sites": await db.alm_sites.count_documents({}),
            "locations": await db.alm_locations.count_documents({}),
            "procurement_plans": await db.alm_procurement_plans.count_documents({}),
            "receipts": await db.alm_receipts.count_documents({}),
            "assets_total": await db.alm_assets.count_documents({}),
            "assets_in_service": await db.alm_assets.count_documents({"status": "in_service"}),
            "assets_in_stock": await db.alm_assets.count_documents({"status": "in_stock"}),
            "assets_retired": await db.alm_assets.count_documents({"status": "retired"}),
            "open_work_orders": await db.alm_maintenance.count_documents({"status": {"$in": ["open", "in_progress"]}}),
        }

    # ----- CSV import for masters (products / sites / locations) -----
    async def _import_csv(coll, unique_field: str, allowed_fields: list, file: UploadFile, user: dict) -> dict:
        content = (await file.read()).decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(content))
        imported, skipped, errors = 0, 0, []
        for i, row in enumerate(reader, start=2):  # row 1 is header
            data = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            if not data.get(unique_field):
                errors.append(f"Row {i}: missing required '{unique_field}'")
                continue
            if await coll.find_one({unique_field: data[unique_field]}):
                skipped += 1
                continue
            payload = {k: v for k, v in data.items() if k in allowed_fields}
            doc = _doc(payload, user)
            await coll.insert_one(doc)
            imported += 1
        return {"imported": imported, "skipped": skipped, "errors": errors[:20]}

    @api.post("/alm/products/import-csv")
    async def alm_products_import(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        return await _import_csv(
            db.alm_products, "code",
            ["code", "name", "description", "classification", "category",
             "manufacturer", "mfg_part_number", "oss_mapping", "uom"],
            file, user,
        )

    @api.post("/alm/sites/import-csv")
    async def alm_sites_import(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        return await _import_csv(
            db.alm_sites, "site_number",
            ["site_number", "name", "address", "country",
             "property_location", "asset_register_location", "hr_location", "inventory_location"],
            file, user,
        )

    @api.post("/alm/locations/import-csv")
    async def alm_locations_import(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        return await _import_csv(
            db.alm_locations, "code",
            ["code", "name", "address", "hz_location", "location_type"],
            file, user,
        )

    # ----- PDF export: Asset Register -----
    @api.get("/alm/assets/export-pdf")
    async def alm_assets_export_pdf(user: dict = Depends(get_current_user)):
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                        Paragraph, Spacer)

        # Build enriched asset rows (mirror the /alm/assets enrichment).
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

        table = Table(data, repeatRows=1, colWidths=[28*mm, 30*mm, 55*mm, 35*mm, 22*mm, 22*mm, 28*mm, 25*mm, 22*mm])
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
        filename = f"asset-register-{_now_iso()[:10]}.pdf"
        return StreamingResponse(
            buf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


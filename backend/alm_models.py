"""Pydantic request models for Asset Lifecycle Management (ALM) routes."""
from typing import List, Literal, Optional

from pydantic import BaseModel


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

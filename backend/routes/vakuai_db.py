"""Vakuai Database Explorer — read-only browser over every Mongo collection
with tenant-scoped filtering. ``product_admin`` sees all tenants and can switch
between them; everyone else is locked to their own tenant.

Endpoints
---------
GET /api/vakuai-db/collections                       — list collections + row counts
GET /api/vakuai-db/collections/{name}/rows           — paginated rows (tenant-scoped)
GET /api/vakuai-db/collections/{name}/schema         — sampled top-level field list
GET /api/vakuai-db/tenants                           — distinct tenant_id values

Tenancy rule
------------
Every domain doc carries ``tenant_id = "co:<company>"`` (or ``user.id`` if no
company). For non-product_admin callers we *force* the filter to their own
tenant_id and ignore any client-supplied override. ``product_admin`` may pass
``?tenant_id=`` to switch tenants.
"""
from typing import Optional

from bson import ObjectId
from fastapi import Depends, HTTPException, Query


def _serialize(doc: dict) -> dict:
    """Make a Mongo doc JSON-safe (drop ObjectId/datetime byte issues)."""
    out = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, dict):
            out[k] = _serialize(v)
        elif isinstance(v, list):
            out[k] = [
                _serialize(x) if isinstance(x, dict)
                else (str(x) if isinstance(x, ObjectId) else x)
                for x in v
            ]
        elif isinstance(v, bytes):
            out[k] = f"<{len(v)} bytes>"
        else:
            out[k] = v
    return out


# Collections we hide from the explorer entirely (system / internal).
HIDDEN_COLLECTIONS = {
    "system.indexes",
    "lookup_cache",       # opaque cache
    "erp_attachments",    # raw bytes — surfaced via dedicated UI
}

# Friendly labels and grouping by main-menu domain so the UI can sort/group.
COLLECTION_META: dict[str, dict] = {
    # Identity / config
    "users":                    {"group": "Admin",           "label": "Users"},
    "user_oracle_profile":      {"group": "Admin",           "label": "Oracle Profiles"},
    "user_agent_overrides":     {"group": "Admin",           "label": "Per-User Agent Overrides"},
    "tenant_agent_config":      {"group": "Admin",           "label": "Tenant Agent Config"},
    "llm_settings":             {"group": "Admin",           "label": "LLM Settings"},
    "user_recent_values":       {"group": "Admin",           "label": "Recent Form Values"},

    # ERP AI Agents — execution log + scheduled queries
    "erp_records":              {"group": "ERP Agents",       "label": "Agent Execution Log"},
    "erp_saved_queries":        {"group": "ERP Agents",       "label": "Saved Queries"},
    "erp_schedules":            {"group": "ERP Agents",       "label": "Scheduled Runs"},

    # Telecom Solution — ALM
    "alm_assets":               {"group": "Telecom Solution", "label": "ALM Assets"},
    "alm_capitalizations":      {"group": "Telecom Solution", "label": "ALM Capitalizations"},
    "alm_geo_history":          {"group": "Telecom Solution", "label": "ALM GPS Trails"},
    "alm_locations":            {"group": "Telecom Solution", "label": "ALM Locations"},
    "alm_maintenance":          {"group": "Telecom Solution", "label": "ALM Maintenance"},
    "alm_movements":            {"group": "Telecom Solution", "label": "ALM Movements"},
    "alm_procurement_plans":    {"group": "Telecom Solution", "label": "ALM Procurement Plans"},
    "alm_products":             {"group": "Telecom Solution", "label": "ALM Products"},
    "alm_receipts":             {"group": "Telecom Solution", "label": "ALM Receipts"},
    "alm_retirements":          {"group": "Telecom Solution", "label": "ALM Retirements"},
    "alm_sites":                {"group": "Telecom Solution", "label": "ALM Sites"},

    # Treasury
    "bank_accounts":            {"group": "Treasury",         "label": "Bank Accounts"},
    "bank_lines":               {"group": "Treasury",         "label": "Bank Lines"},
    "currencies":               {"group": "Treasury",         "label": "Currencies"},
    "fixed_deposits":           {"group": "Treasury",         "label": "Fixed Deposits"},
    "fx_deals":                 {"group": "Treasury",         "label": "FX Deals"},
    "fx_rates":                 {"group": "Treasury",         "label": "FX Rates"},
    "loans":                    {"group": "Treasury",         "label": "Loans"},
    "revaluations":             {"group": "Treasury",         "label": "FX Revaluations"},
    "transactions":             {"group": "Treasury",         "label": "Transactions"},
    "leads":                    {"group": "Treasury",         "label": "Leads"},
}


def _augment_with_agent_metadata() -> dict:
    """Merge per-agent + telecom dashboard metadata into the static map so the
    explorer can label every dynamically-created collection. Lives in a function
    so the import is lazy (avoids circular import with routes.erp_agents)."""
    try:
        from seed_collections import agent_collection_metadata
        from routes.erp_agents import AGENT_MAP
        return agent_collection_metadata(AGENT_MAP)
    except Exception:
        return {}


def _resolve_tenant_id(user: dict) -> str:
    """Same convention as everywhere else: company-level tenant id."""
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def register_vakuai_db_routes(api, db, get_current_user):
    @api.get("/vakuai-db/collections")
    async def list_collections(tenant_id: Optional[str] = Query(None),
                                user: dict = Depends(get_current_user)):
        """Return every visible collection with total + tenant-scoped row counts.

        ``product_admin`` callers can pass ``?tenant_id=co:xxx`` to scope the
        tenant-specific count; everyone else is locked to their own tenant."""
        my_tid = _resolve_tenant_id(user)
        is_pa = user.get("role") == "product_admin"
        effective_tid = tenant_id if (is_pa and tenant_id) else my_tid

        names = sorted(n for n in await db.list_collection_names()
                       if n not in HIDDEN_COLLECTIONS and not n.startswith("system."))
        meta_map = {**COLLECTION_META, **_augment_with_agent_metadata()}
        out = []
        for n in names:
            coll = db[n]
            total = await coll.estimated_document_count()
            # tenant count via $count for accuracy on small collections
            try:
                tenant_count = await coll.count_documents({"tenant_id": effective_tid})
            except Exception:
                tenant_count = 0
            meta = meta_map.get(n, {"group": "Other", "label": n.replace("_", " ").title()})
            out.append({
                "name": n,
                "label": meta["label"],
                "group": meta["group"],
                "total_rows": total,
                "tenant_rows": tenant_count,
            })
        return {
            "tenant_id": effective_tid,
            "is_product_admin": is_pa,
            "collections": out,
        }

    @api.get("/vakuai-db/tenants")
    async def list_tenants(user: dict = Depends(get_current_user)):
        """Distinct tenant_id values across the system (product_admin only)."""
        if user.get("role") != "product_admin":
            raise HTTPException(403, "product_admin only")
        # Pull tenants from users (most reliable source) + a sampling collection
        tenants: set[str] = set()
        async for u in db.users.find({}, {"_id": 0, "company": 1, "id": 1}):
            comp = (u.get("company") or "").strip().lower()
            tenants.add("co:" + comp if comp else u["id"])
        # Also include any distinct tenant_ids actually stamped on data
        try:
            seen = await db.erp_records.distinct("tenant_id")
            tenants.update(t for t in seen if t)
        except Exception:
            pass
        return {"tenants": sorted(tenants)}

    @api.get("/vakuai-db/collections/{name}/schema")
    async def collection_schema(name: str, user: dict = Depends(get_current_user)):
        """Sample the most recent rows and report the top-level fields seen."""
        if name in HIDDEN_COLLECTIONS or name not in await db.list_collection_names():
            raise HTTPException(404, "Unknown collection")
        my_tid = _resolve_tenant_id(user)
        is_pa = user.get("role") == "product_admin"
        flt = {} if is_pa else {"tenant_id": my_tid}
        fields: dict[str, str] = {}
        async for doc in db[name].find(flt, {"_id": 0}).limit(20):
            for k, v in doc.items():
                fields.setdefault(k, type(v).__name__)
        return {"name": name, "fields": fields}

    @api.get("/vakuai-db/collections/{name}/rows")
    async def collection_rows(name: str,
                               tenant_id: Optional[str] = Query(None),
                               limit: int = Query(50, ge=1, le=500),
                               skip: int = Query(0, ge=0),
                               q: Optional[str] = Query(None, description="Case-insensitive substring match across string fields"),
                               user: dict = Depends(get_current_user)):
        """Return ``limit`` rows from ``name`` filtered to the caller's tenant.

        ``q`` is a cheap text filter that hits every string field via regex.
        """
        if name in HIDDEN_COLLECTIONS or name not in await db.list_collection_names():
            raise HTTPException(404, "Unknown collection")
        my_tid = _resolve_tenant_id(user)
        is_pa = user.get("role") == "product_admin"
        effective_tid = tenant_id if (is_pa and tenant_id) else my_tid

        # ``users`` / ``user_oracle_profile`` don't carry a tenant_id field;
        # for those, filter by company for non-product_admin callers, and let
        # product_admin see everything.
        no_tenant_field = name in ("users", "user_oracle_profile", "user_recent_values",
                                    "user_agent_overrides", "llm_settings", "currencies",
                                    "fx_rates", "lookup_cache")
        if no_tenant_field:
            flt: dict = {} if is_pa else (
                {"company": user.get("company", "")} if name == "users"
                else {"user_id": user["id"]}
            )
        else:
            flt = {"tenant_id": effective_tid}

        if q:
            # Regex search on common string fields — best-effort.
            import re
            rx = {"$regex": re.escape(q), "$options": "i"}
            or_clauses = []
            schema_sample = await db[name].find(flt, {"_id": 0}).limit(5).to_list(5)
            string_fields = set()
            for d in schema_sample:
                for k, v in d.items():
                    if isinstance(v, str):
                        string_fields.add(k)
            for f in sorted(string_fields):
                or_clauses.append({f: rx})
            if or_clauses:
                flt = {"$and": [flt, {"$or": or_clauses}]} if flt else {"$or": or_clauses}

        total = await db[name].count_documents(flt)
        cursor = db[name].find(flt).sort([("_id", -1)]).skip(skip).limit(limit)
        rows = [_serialize(d) for d in await cursor.to_list(limit)]
        return {
            "name": name,
            "tenant_id": effective_tid if not no_tenant_field else None,
            "filter": flt if not isinstance(flt.get("$or"), list) else {"$or": "<text search>"},
            "total": total,
            "skip": skip,
            "limit": limit,
            "rows": rows,
        }

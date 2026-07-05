"""Reporting Agent — standalone Oracle Fusion BI Publisher browser & runner.

Own connection config (separate from EPM), catalog browsing over SOAP,
full-catalog scans, report parameter discovery and execution with download.
"""
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, HTTPException, Response

from oracle_epm_client import _fernet, _dec
from oracle_bip_reporting import (
    soap_folder, classify_item, walk_catalog,
    get_report_parameters, run_report, download_object, extract_sql_queries,
)


def _tid(user: dict) -> str:
    comp = (user.get("company") or "").strip().lower()
    return "co:" + comp if comp else user["id"]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def register(api: APIRouter, db, get_current_user, *,
             jwt_secret: str = "",
             oracle_base: str = "",
             oracle_user: str = "",
             oracle_pass: str = "") -> None:

    async def _conn(user: dict) -> tuple[str, str, str]:
        doc = await db.reporting_connections.find_one({"tenant_id": _tid(user)}) or {}
        base = (doc.get("base_url") or oracle_base or "").rstrip("/")
        u = doc.get("username") or oracle_user
        p = _dec(doc.get("password_enc", ""), jwt_secret) or oracle_pass
        if not (base and u and p):
            raise HTTPException(
                400, "Fusion connection not configured. Save the Reporting Agent "
                     "connection (base URL, username, password) first.")
        return base, u, p

    # ===== Connection ========================================================
    @api.get("/reporting/connection")
    async def get_connection(user: dict = Depends(get_current_user)):
        doc = await db.reporting_connections.find_one(
            {"tenant_id": _tid(user)}, {"_id": 0, "password_enc": 0}) or {}
        return {
            "base_url": doc.get("base_url", ""),
            "username": doc.get("username", ""),
            "has_password": bool(doc),
            "updated_at": doc.get("updated_at", ""),
            "updated_by": doc.get("updated_by", ""),
            "env_fallback": bool(oracle_base and oracle_user and oracle_pass),
        }

    @api.post("/reporting/connection")
    async def save_connection(body: dict = Body(...), user: dict = Depends(get_current_user)):
        base = (body.get("base_url") or "").strip().rstrip("/")
        username = (body.get("username") or "").strip()
        password = body.get("password") or ""
        if not (base and username):
            raise HTTPException(400, "base_url and username are required")
        upd = {"tenant_id": _tid(user), "base_url": base, "username": username,
               "updated_at": _iso_now(), "updated_by": user.get("email", "")}
        if password:
            upd["password_enc"] = _fernet(jwt_secret).encrypt(password.encode()).decode()
        else:
            existing = await db.reporting_connections.find_one({"tenant_id": _tid(user)})
            if not (existing and existing.get("password_enc")):
                raise HTTPException(400, "password is required")
        await db.reporting_connections.update_one(
            {"tenant_id": _tid(user)}, {"$set": upd}, upsert=True)
        return {"ok": True}

    @api.post("/reporting/connection/test")
    async def test_connection(user: dict = Depends(get_current_user)):
        base, u, p = await _conn(user)
        items = await soap_folder(base, "/", u, p)
        rows = [classify_item(it) for it in items]
        return {"ok": True, "root_items": len(rows),
                "sample": [r["name"] for r in rows[:8]]}

    # ===== Catalog browse (lazy, one folder at a time) =======================
    @api.get("/reporting/catalog")
    async def browse_catalog(folder: str = "/", user: dict = Depends(get_current_user)):
        base, u, p = await _conn(user)
        items = [classify_item(it) for it in await soap_folder(base, folder or "/", u, p)]
        items.sort(key=lambda r: ({"folder": 0, "report": 1, "data_model": 2}.get(r["type"], 3),
                                  r["name"].lower()))
        return {"folder": folder or "/", "items": items}

    # ===== Full catalog scan ================================================
    @api.post("/reporting/scan")
    async def scan_catalog(body: dict = Body(default={}), user: dict = Depends(get_current_user)):
        base, u, p = await _conn(user)
        root = (body.get("root") or "/Custom").strip() or "/Custom"
        max_folders = min(int(body.get("max_folders") or 200), 400)
        result = await walk_catalog(base, u, p, root=root, max_folders=max_folders)
        doc = {"tenant_id": _tid(user), "root": root, "scanned_at": _iso_now(),
               "scanned_by": user.get("email", ""), **result}
        await db.reporting_scans.update_one(
            {"tenant_id": _tid(user)}, {"$set": doc}, upsert=True)
        return doc

    @api.get("/reporting/scan")
    async def last_scan(user: dict = Depends(get_current_user)):
        doc = await db.reporting_scans.find_one({"tenant_id": _tid(user)}, {"_id": 0})
        return doc or {"reports": [], "data_models": [], "folders_scanned": 0,
                       "scanned_at": "", "root": "/Custom"}

    # ===== Report parameters + run ==========================================
    @api.get("/reporting/report/parameters")
    async def report_parameters(path: str, user: dict = Depends(get_current_user)):
        base, u, p = await _conn(user)
        return {"path": path, "parameters": await get_report_parameters(base, path, u, p)}

    @api.post("/reporting/report/run")
    async def execute_report(body: dict = Body(...), user: dict = Depends(get_current_user)):
        path = (body.get("path") or "").strip()
        if not path:
            raise HTTPException(400, "path is required")
        base, u, p = await _conn(user)
        blob, ctype, ext = await run_report(
            base, path, u, p, fmt=body.get("format", "pdf"),
            parameters=body.get("parameters") or {})
        fname = path.rsplit("/", 1)[-1]
        if fname.lower().endswith(".xdo"):
            fname = fname[:-4]
        fname = f"{fname}.{ext}"
        return Response(content=blob, media_type=ctype, headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"})

    # ===== Data model SQL ====================================================
    @api.get("/reporting/datamodel/sql")
    async def datamodel_sql(path: str, user: dict = Depends(get_current_user)):
        base, u, p = await _conn(user)
        blob = await download_object(base, path, u, p)
        return {"path": path, "queries": extract_sql_queries(blob)}

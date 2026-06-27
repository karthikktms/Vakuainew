"""Thin Oracle Fusion HTTP client used by the EPM module.

Centralises the bits that would otherwise be copy-pasted between modules:

* effective auth resolution (per-user profile → env fallback),
* Fernet decryption of the stored password,
* paginated GET helper that walks Oracle's ``hasMore`` cursor.

The function `pull_oracle_json(...)` is intentionally narrow — it does **one**
authenticated GET and returns the parsed JSON, leaving response shape mapping
to the caller. Pagination is exposed via a separate helper for callers that
need it (Trial Balance pulls can return thousands of rows).
"""
from __future__ import annotations

import base64
import hashlib
import os
from typing import Optional

import httpx
from cryptography.fernet import Fernet
from fastapi import HTTPException


_VERIFY_ORACLE_SSL: bool = (
    os.environ.get("ORACLE_VERIFY_SSL", "false").lower() in ("1", "true", "yes")
)


def _fernet(jwt_secret: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(jwt_secret.encode()).digest()))


def _dec(token: str, jwt_secret: str) -> str:
    if not token:
        return ""
    try:
        return _fernet(jwt_secret).decrypt(token.encode()).decode()
    except Exception:
        return ""


async def resolve_oracle_auth(
    db,
    user: dict,
    *,
    jwt_secret: str,
    env_base: str,
    env_user: str,
    env_pass: str,
) -> tuple[str, str, str]:
    """Return ``(base_url, username, password)`` honouring the user profile
    overrides first and falling back to the env-level defaults. Raises 400 if
    we cannot assemble a full triple."""
    profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
    base = (profile.get("oracle_base_url") or env_base or "").rstrip("/")
    username = profile.get("oracle_username") or env_user
    password = _dec(profile.get("oracle_password", ""), jwt_secret) or env_pass
    if not (base and username and password):
        raise HTTPException(
            400,
            "Oracle Fusion credentials not configured. "
            "Set them in your Oracle profile or ORACLE_FUSION_* env vars.",
        )
    return base, username, password


async def fusion_get(
    url: str,
    *,
    auth: tuple[str, str],
    params: Optional[dict] = None,
    timeout: float = 30.0,
) -> dict:
    """One authenticated GET against Oracle Fusion. Raises 502 on transport
    errors, 4xx/5xx mapped to a 502 with the upstream body for visibility."""
    try:
        async with httpx.AsyncClient(timeout=timeout, verify=_VERIFY_ORACLE_SSL) as cx:
            r = await cx.get(url, auth=auth, params=params or {},
                              headers={"Accept": "application/json"})
    except httpx.TimeoutException as e:
        raise HTTPException(504, f"Oracle Fusion timed out: {e}") from e
    except httpx.ConnectError as e:
        raise HTTPException(502, f"Cannot reach Oracle Fusion: {e}") from e
    if r.status_code >= 400:
        # Surface a trimmed version of Oracle's own error body so the operator
        # can immediately see why the call failed (auth, missing module, etc.).
        body = (r.text or "")[:400]
        raise HTTPException(502, f"Oracle Fusion {r.status_code}: {body}")
    try:
        return r.json()
    except ValueError as e:
        raise HTTPException(502, f"Oracle Fusion returned non-JSON body: {e}") from e


async def fusion_get_all(
    base_url: str,
    path: str,
    *,
    auth: tuple[str, str],
    params: Optional[dict] = None,
    max_pages: int = 50,
    page_size: int = 500,
) -> list[dict]:
    """Walk Oracle Fusion's ``hasMore`` cursor across pages of an
    `/items` collection. Bounded by ``max_pages`` for safety."""
    items: list[dict] = []
    offset = 0
    base_params = dict(params or {})
    base_params.setdefault("onlyData", "true")
    for _ in range(max_pages):
        page_params = {**base_params, "limit": page_size, "offset": offset}
        data = await fusion_get(base_url.rstrip("/") + path, auth=auth, params=page_params)
        chunk = data.get("items") or []
        items.extend(chunk)
        if not data.get("hasMore"):
            break
        offset += len(chunk) or page_size
    return items

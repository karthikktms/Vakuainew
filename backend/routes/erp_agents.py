"""ERP AI Agents — natural-language → Oracle Fusion REST adapter.

Endpoints:
- GET/POST  /api/erp-agents/defaults       (tenant-wide Oracle defaults)
- GET/POST  /api/erp-agents/my-profile     (per-user Oracle profile + creds)
- POST      /api/erp-agents/{agent_key}/run

Wired in via ``register(api, db, get_current_user, *, jwt_secret, emergent_key,
oracle_base, oracle_user, oracle_pass, new_id, iso, now_utc)``.
"""
import base64
import hashlib
import json as _json
import re as _re
from datetime import datetime, timezone
from typing import Optional

import httpx
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form


# Static catalogs, models, and helpers live in sibling modules to keep this
# file focused on the register() function and its HTTP route logic.
from erp_agents_catalog import (  # noqa: F401  (re-exported for back-compat)
    AGENT_MAP, ATTACHMENT_SUPPORT, AGENT_FIELDS, INSIGHT_AGENTS, INSIGHT_BRIEFS,
    LOOKUP_CATALOG, LLM_CATALOG, LLM_CATALOG_INDEX, LLM_DEFAULTS, LLM_PURPOSES,
    DEFAULT_KEYS, MAX_UPLOAD_BYTES, ALLOWED_UPLOAD_EXTS, ALLOWED_UPLOAD_MIME,
    MENU_CATALOG, ALL_MENU_KEYS, NON_ADMIN_MENU_KEYS, default_menus_for_role,
)
from erp_agents_models import (  # noqa: F401
    ErpAgentIn, OracleDefaultsIn, UserOracleProfileIn, TestConnectionIn,
    TenantAgentConfigIn, CustomAgentIn, UserAgentOverrideIn,
    UserMenusIn, UserRoleIn, UserPasswordIn, InviteUserIn,
    LlmChoiceIn, LlmProductSettingsIn, LlmTenantSettingsIn, WatsonxConfigIn, QwenConfigIn, ScheduleIn,
)
from erp_agents_helpers import _next_run, _defaults_text  # noqa: F401

# Oracle Fusion sandbox instances often present self-signed / internal CA
# certificates. Disable httpx SSL verification only when the operator opts in
# via env (`ORACLE_VERIFY_SSL=false`, default). Production environments using
# a trusted CA should set `ORACLE_VERIFY_SSL=true` to enforce verification.
import os as _os
_VERIFY_ORACLE_SSL: bool = _os.environ.get("ORACLE_VERIFY_SSL", "false").lower() in ("1", "true", "yes")


def register(api: APIRouter, db, get_current_user, *,
             jwt_secret: str, emergent_key: str,
             oracle_base: str, oracle_user: str, oracle_pass: str,
             sendgrid_api_key: str = "", sendgrid_sender: str = "",
             new_id, iso, now_utc) -> None:
    fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(jwt_secret.encode()).digest()))

    def enc_secret(plain: str) -> str:
        return fernet.encrypt(plain.encode()).decode() if plain else ""

    def dec_secret(token: str) -> str:
        if not token:
            return ""
        try:
            return fernet.decrypt(token.encode()).decode()
        except Exception:
            return ""

    def _tenant_id(user: dict) -> str:
        """Sub-tenancy key.

        Prefer a company-level tenant_id so all users belonging to the same
        company share the RAG context. Fall back to the user's id for single-user
        accounts or when no company is set on the profile.
        """
        company = (user.get("company") or "").strip().lower()
        if company:
            return "co:" + company
        return user["id"]

    def _require_product_admin(user: dict) -> None:
        if user.get("role") != "product_admin":
            raise HTTPException(403, "Only product_admin can configure the agent catalog")

    async def _resolve_agent_cfg(tenant_id: str, agent_key: str) -> Optional[dict]:
        """Return the merged effective config for an agent in a given tenant.

        Precedence: tenant override (collection ``tenant_agent_config``) > baked-in
        ``AGENT_MAP`` default. Returns ``None`` if neither knows about this key.
        Output shape always includes: ``method, path, name, required, category,
        hint, enabled, is_custom``.
        """
        override = await db.tenant_agent_config.find_one(
            {"tenant_id": tenant_id, "agent_key": agent_key}, {"_id": 0},
        )
        base = AGENT_MAP.get(agent_key)
        if not base and not override:
            return None
        merged = {
            "agent_key": agent_key,
            "method": (override or {}).get("method") or (base or {}).get("method", "GET"),
            "path": (override or {}).get("oracle_path") or (base or {}).get("path", ""),
            "name": (override or {}).get("display_name") or (base or {}).get("name", agent_key),
            "required": (override or {}).get("required_hint") or (base or {}).get("required", ""),
            "category": (override or {}).get("category") or (base or {}).get("category", "core"),
            "hint": (override or {}).get("hint", "") or (base or {}).get("hint", ""),
            "enabled": True if (override or {}).get("enabled", True) else False,
            "is_custom": bool(override and override.get("is_custom")),
            "overridden": bool(override),
        }
        return merged

    async def _user_disabled_keys(user_id: str) -> set:
        rows = await db.user_agent_overrides.find(
            {"user_id": user_id, "enabled": False}, {"_id": 0, "agent_key": 1},
        ).to_list(500)
        return {r["agent_key"] for r in rows}

    async def _all_agent_keys_for_tenant(tenant_id: str) -> list[str]:
        """Union of baked-in + tenant-custom agent keys (de-duped, stable order)."""
        custom_rows = await db.tenant_agent_config.find(
            {"tenant_id": tenant_id, "is_custom": True}, {"_id": 0, "agent_key": 1},
        ).to_list(500)
        custom_keys = [r["agent_key"] for r in custom_rows]
        return list(AGENT_MAP.keys()) + [k for k in custom_keys if k not in AGENT_MAP]

    def _summarize_record(agent_key: str, parsed: dict, oracle_record_id: str = "") -> str:
        """Compact one-line summary of a parsed Oracle payload, used as RAG context."""
        name = AGENT_MAP.get(agent_key, {}).get("name", agent_key)
        if not isinstance(parsed, dict):
            return f"[{name}] {str(parsed)[:140]}"
        parts = []
        for k, v in parsed.items():
            if isinstance(v, (str, int, float, bool)) and v not in ("", None, False):
                parts.append(f"{k}={v}")
            elif isinstance(v, list):
                parts.append(f"{k}=[{len(v)} items]")
            if len(parts) >= 6:
                break
        base = f"[{name}] " + ", ".join(parts)
        if oracle_record_id:
            base += f" (oracle_id={oracle_record_id})"
        return base[:320]

    def _extract_oracle_id(data) -> str:
        """Best-effort extraction of the primary key returned by Oracle Fusion."""
        if not isinstance(data, dict):
            return ""
        # Direct top-level *Id or *Number key wins
        for k, v in data.items():
            if (k.endswith("Id") or k.endswith("Number")) and isinstance(v, (str, int)):
                return str(v)
        # Sometimes Oracle returns a list under "items"
        items = data.get("items")
        if isinstance(items, list) and items and isinstance(items[0], dict):
            return _extract_oracle_id(items[0])
        return ""

    async def _rag_context(tenant_id: str, agent_key: str, limit: int = 5) -> str:
        rows = await db.erp_records.find(
            {"tenant_id": tenant_id, "agent_key": agent_key, "oracle_status": {"$lt": 400}},
            {"_id": 0, "summary": 1, "created_at": 1},
        ).sort("created_at", -1).limit(limit).to_list(limit)
        if not rows:
            return "(no prior records for this tenant + agent)"
        rows.reverse()  # chronological oldest → newest for the LLM
        return "\n".join(f"- [{(r.get('created_at') or '')[:10]}] {r['summary']}" for r in rows)

    async def _llm_send(choice: dict, system_message: str, user_text: str, session_id: str) -> str:
        """Send a single prompt to the chosen model, branching for IBM watsonx (ALLaM)."""
        if choice.get("provider") == "watsonx":
            from watsonx_llm import watsonx_chat
            return await watsonx_chat(
                api_key=choice.get("api_key", ""), project_id=choice.get("project_id", ""),
                url=choice.get("url", ""), model_id=choice.get("model_id", choice.get("id", "")),
                system_message=system_message, user_text=user_text)
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        chat = LlmChat(api_key=choice["api_key"], session_id=session_id,
                       system_message=system_message).with_model(choice["provider"], choice["id"])
        return await chat.send_message(UserMessage(text=user_text))

    async def llm_parse(cfg: dict, prompt: str, defaults: dict, rag_text: str, tid: str = "",
                        access_sets: dict | None = None) -> dict:
        choice = await _resolve_llm_choice(tid, "parse")
        if not choice.get("api_key"):
            return {"error": "LLM key not configured"}
        try:
            agent_name = cfg["name"]
            required = cfg.get("required", "")
            agent_key = cfg["agent_key"]
            d_text = _defaults_text(defaults)
            sys_msg = (
                f"You are an Oracle Fusion Cloud ERP adapter for the '{agent_name}' agent. "
                "Parse the user's natural-language request into a SINGLE JSON object that exactly matches "
                "the Oracle Fusion REST API payload schema for this resource. Respond with ONLY valid JSON, "
                "no prose, no code fences, no comments.\n\n"
                f"MANDATORY FIELDS / HINTS for this agent:\n{required}\n\n"
                f"TENANT / USER DEFAULTS (use these exact values whenever a mandatory field is not specified by the user):\n{d_text}\n\n"
                f"RECENT TENANT RECORDS (use to keep numbering consistent, resolve references like "
                f"'the same supplier as last time', and avoid duplicates):\n{rag_text}\n\n"
                "Rules:\n"
                "1. ALWAYS include every mandatory field listed above. If the user did not specify a value, "
                "use a sensible default (e.g. BusinessUnit='Vision Operations', Currency='USD', today's date, "
                "Country='US'). NEVER leave a mandatory field null unless explicitly told to.\n"
                "2. Use exact Oracle Fusion field names with correct casing (PascalCase like InvoiceNumber, "
                "camelCase for child arrays like invoiceLines).\n"
                "3. For GET endpoints, output the query params object (q, fields, limit) only — not a record.\n"
                "4. Dates MUST be ISO YYYY-MM-DD. Amounts MUST be numbers, not strings.\n"
                "5. When prior records exist, increment numbering (e.g. if last InvoiceNumber was INV-0007, use INV-0008)."
            )
            if access_sets:
                acc_lines = "\n".join(
                    f"- {c.replace('_', ' ').title()}: {', '.join(sorted(vs))}"
                    for c, vs in access_sets.items())
                sys_msg += (
                    "\n\nUSER DATA ACCESS (STRICT): this user is only authorised for the values below. "
                    "For any Business Unit / Ledger / Inventory Org / Subinventory / Asset Book field, "
                    "you MUST use one of these values — never any other:\n" + acc_lines
                )
            reply = await _llm_send(choice, sys_msg, prompt, f"erp-{agent_key}-{new_id()}")
            m = _re.search(r"\{.*\}", reply, _re.S)
            return _json.loads(m.group(0)) if m else {"raw": reply}
        except Exception as e:
            return {"error": f"LLM parse failed: {e}"}

    async def _llm_insights(agent_key: str, prompt: str, oracle_data, tid: str = "") -> dict:
        """Second-pass LLM call that turns raw Oracle JSON into a CFO-readable summary.

        Returns ``{headline, bullets[], top_items[]}`` or ``{"skipped": "reason"}``.
        """
        if not emergent_key:
            return {"skipped": "LLM key not configured"}
        choice = await _resolve_llm_choice(tid, "insights")
        if not choice.get("api_key"):
            return {"skipped": "LLM key not configured"}
        try:
            from emergentintegrations.llm.chat import LlmChat, UserMessage
            brief = INSIGHT_BRIEFS.get(agent_key, "Summarise the Oracle response for a CFO.")
            sys_msg = (
                f"{brief}\n\n"
                "Respond with ONLY a valid JSON object — no prose, no code fences — matching this schema:\n"
                "{\n"
                '  "headline": "one short sentence summarising the key finding (<= 140 chars)",\n'
                '  "bullets": ["3 to 6 short findings"],\n'
                '  "top_items": [{"label": "human-readable label", "value": "amount, date, or %"}]\n'
                "}\n"
                "Use only data visible in the Oracle response. If the response is empty or has no items, "
                "return a headline saying so and bullets=[] and top_items=[]."
            )
            # Trim huge responses
            data_text = _json.dumps(oracle_data, default=str)[:8000]
            user_text = (
                f"USER REQUEST:\n{prompt}\n\n"
                f"ORACLE RESPONSE (JSON, may be truncated):\n{data_text}"
            )
            reply = await _llm_send(choice, sys_msg, user_text, f"erp-ins-{agent_key}-{new_id()}")
            m = _re.search(r"\{.*\}", reply, _re.S)
            if not m:
                return {"skipped": "LLM returned non-JSON", "raw": reply[:500]}
            obj = _json.loads(m.group(0))
            # Normalise shape
            return {
                "headline": str(obj.get("headline", ""))[:280],
                "bullets": [str(b)[:240] for b in (obj.get("bullets") or [])][:8],
                "top_items": [
                    {"label": str(it.get("label", ""))[:160], "value": str(it.get("value", ""))[:80]}
                    for it in (obj.get("top_items") or [])
                ][:8],
            }
        except Exception as e:
            return {"skipped": f"insights LLM failed: {e}"}

    def _send_narrative_email(recipient: str, agent_name: str, prompt: str,
                              insights: dict | None, oracle_data) -> dict:
        """Send the Management Narrative as an email via SendGrid.

        Returns ``{sent: bool, status: str, message: str, recipient: str}``.
        Gracefully returns ``sent: False`` when the API key isn't configured —
        no exception is raised so the agent run still succeeds.
        """
        if not sendgrid_api_key or not sendgrid_sender:
            return {"sent": False, "status": "skipped",
                    "message": "SendGrid not configured (SENDGRID_API_KEY / SENDGRID_SENDER_EMAIL missing in backend/.env).",
                    "recipient": recipient}
        try:
            from sendgrid import SendGridAPIClient
            from sendgrid.helpers.mail import Mail
        except ImportError:
            return {"sent": False, "status": "skipped",
                    "message": "sendgrid SDK not installed.", "recipient": recipient}

        headline = (insights or {}).get("headline") or "Management Narrative"
        bullets = (insights or {}).get("bullets") or []
        top_items = (insights or {}).get("top_items") or []

        bullet_html = "".join(f"<li>{b}</li>" for b in bullets)
        top_html = "".join(
            f"<tr><td style='padding:4px 8px;font-family:monospace;font-size:12px'>{it.get('label','')}</td>"
            f"<td style='padding:4px 8px;font-family:monospace;font-size:12px;text-align:right'>{it.get('value','')}</td></tr>"
            for it in top_items
        )

        html = f"""
        <div style="font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#111;max-width:680px">
          <div style="border-left:4px solid #0020C2;padding:0 0 0 16px;margin-bottom:16px">
            <div style="font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:#555;font-weight:700">
              {agent_name} · Vaku AI
            </div>
            <h2 style="margin:6px 0 0;font-size:20px">{headline}</h2>
          </div>
          <div style="font-size:13px;color:#444;margin-bottom:16px">
            <strong>Requested prompt:</strong> {prompt}
          </div>
          {f"<h3 style='font-size:14px;margin:0 0 6px'>Key findings</h3><ul style='font-size:13px;line-height:1.5'>{bullet_html}</ul>" if bullet_html else ""}
          {f"<h3 style='font-size:14px;margin:16px 0 6px'>Top items</h3><table style='border-collapse:collapse;border-top:1px solid #e5e7eb'>{top_html}</table>" if top_html else ""}
          <div style="margin-top:24px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:11px;color:#888">
            Generated automatically by Vaku AI's Management Narrative agent on top of Oracle Fusion GL data.
            Reply to this thread for follow-ups.
          </div>
        </div>
        """
        plain = (
            f"{agent_name} - Vaku AI\n\n"
            f"{headline}\n\n"
            f"Requested prompt: {prompt}\n\n"
            "Key findings:\n" + "\n".join(f"  - {b}" for b in bullets) + "\n\n"
            "Top items:\n" + "\n".join(f"  - {it.get('label','')}: {it.get('value','')}" for it in top_items)
        )

        try:
            message = Mail(
                from_email=sendgrid_sender,
                to_emails=recipient,
                subject=f"[Vaku AI] {agent_name}: {headline[:120]}",
                html_content=html,
                plain_text_content=plain,
            )
            sg = SendGridAPIClient(sendgrid_api_key)
            resp = sg.send(message)
            ok = 200 <= resp.status_code < 300
            return {"sent": ok, "status": "ok" if ok else "sendgrid_error",
                    "http_status": resp.status_code,
                    "message": "Sent" if ok else f"SendGrid returned {resp.status_code}",
                    "recipient": recipient}
        except Exception as e:
            return {"sent": False, "status": "error",
                    "message": f"SendGrid send failed: {e}", "recipient": recipient}

    @api.get("/erp-agents/catalog")
    async def agent_catalog(user: dict = Depends(get_current_user)):
        """List of agents the *current user* can see, grouped by category.

        Respects (1) per-tenant overrides + custom agents, (2) per-tenant
        ``enabled`` flag, and (3) per-user disable overrides. ``product_admin``
        users see every agent regardless of enabled state (so they can manage
        disabled ones from the setup screen).
        """
        tid = _tenant_id(user)
        is_pa = user.get("role") == "product_admin"
        disabled_for_user = set() if is_pa else await _user_disabled_keys(user["id"])
        keys = await _all_agent_keys_for_tenant(tid)
        out: dict[str, list] = {"core": [], "finance_efficiency": []}
        for k in keys:
            cfg = await _resolve_agent_cfg(tid, k)
            if not cfg:
                continue
            if not is_pa and (not cfg["enabled"] or k in disabled_for_user):
                continue
            cat = cfg["category"]
            out.setdefault(cat, []).append({
                "key": k,
                "name": cfg["name"],
                "method": cfg["method"],
                "category": cat,
                "hint": cfg["hint"],
                "purpose": (AGENT_MAP.get(k) or {}).get("purpose", ""),
                "is_custom": cfg["is_custom"],
            })
        return out

    @api.get("/erp-agents/defaults")
    async def get_defaults(_: dict = Depends(get_current_user)):
        d = await db.oracle_settings.find_one({"_id": "default"}) or {}
        d.pop("_id", None)
        return d

    @api.post("/erp-agents/defaults")
    async def save_defaults(body: OracleDefaultsIn, _: dict = Depends(get_current_user)):
        doc = body.model_dump()
        await db.oracle_settings.update_one({"_id": "default"}, {"$set": doc}, upsert=True)
        return {"ok": True, "defaults": doc}

    _DA_KEYS = ("business_unit", "ledger", "inventory_org", "subinventory", "asset_book")

    def _profile_out(p: dict) -> dict:
        out = {k: p.get(k, "") for k in DEFAULT_KEYS}
        out["oracle_username"] = p.get("oracle_username", "")
        out["oracle_base_url"] = p.get("oracle_base_url", "")
        out["effective_base_url"] = p.get("oracle_base_url") or oracle_base
        out["has_password"] = bool(p.get("oracle_password"))
        out["data_access"] = p.get("data_access", [])
        out["configured"] = bool(p.get("oracle_username") and (p.get("procurement_bu") or p.get("ledger_name") or p.get("business_unit")))
        return out

    async def _save_oracle_profile(target_user_id: str, body: UserOracleProfileIn) -> dict:
        existing = await db.user_oracle_profile.find_one({"user_id": target_user_id}) or {}
        doc = {k: getattr(body, k) or "" for k in DEFAULT_KEYS}
        doc["oracle_username"] = body.oracle_username or ""
        # Normalise base URL: trim, strip trailing slash, allow blank → fall back to env
        url = (body.oracle_base_url or "").strip().rstrip("/")
        doc["oracle_base_url"] = url
        if body.oracle_password:
            doc["oracle_password"] = enc_secret(body.oracle_password)
        elif existing.get("oracle_password"):
            doc["oracle_password"] = existing["oracle_password"]
        else:
            doc["oracle_password"] = ""
        if body.data_access is not None:
            doc["data_access"] = [
                {k: (getattr(r, k) or "").strip() for k in _DA_KEYS}
                for r in body.data_access
                if any((getattr(r, k) or "").strip() for k in _DA_KEYS)
            ]
        doc["user_id"] = target_user_id
        doc["updated_at"] = iso(now_utc())
        await db.user_oracle_profile.update_one({"user_id": target_user_id}, {"$set": doc}, upsert=True)
        return {"ok": True,
                "configured": bool(doc["oracle_username"] and (doc["procurement_bu"] or doc["ledger_name"] or doc["business_unit"])),
                "effective_base_url": url or oracle_base}

    @api.get("/erp-agents/my-profile")
    async def get_my_profile(user: dict = Depends(get_current_user)):
        p = await db.user_oracle_profile.find_one({"user_id": user["id"]}, {"_id": 0}) or {}
        return _profile_out(p)

    @api.post("/erp-agents/my-profile")
    async def save_my_profile(body: UserOracleProfileIn, user: dict = Depends(get_current_user)):
        return await _save_oracle_profile(user["id"], body)

    @api.get("/erp-agents/admin/users/{user_id}/oracle-profile")
    async def admin_get_oracle_profile(user_id: str, user: dict = Depends(get_current_user)):
        """Read any user's Oracle identity + data access. product_admin only."""
        _require_product_admin(user)
        if not await db.users.find_one({"id": user_id}, {"_id": 1}):
            raise HTTPException(404, "User not found")
        p = await db.user_oracle_profile.find_one({"user_id": user_id}, {"_id": 0}) or {}
        return _profile_out(p)

    @api.post("/erp-agents/admin/users/{user_id}/oracle-profile")
    async def admin_save_oracle_profile(user_id: str, body: UserOracleProfileIn,
                                        user: dict = Depends(get_current_user)):
        """Save any user's Oracle identity + data access rows. product_admin only."""
        _require_product_admin(user)
        if not await db.users.find_one({"id": user_id}, {"_id": 1}):
            raise HTTPException(404, "User not found")
        return await _save_oracle_profile(user_id, body)

    @api.post("/erp-agents/test-connection")
    async def test_connection(body: TestConnectionIn, user: dict = Depends(get_current_user)):
        """Probe the user's Oracle Fusion pod with basic auth + a cheap GET.

        Form-level test that lets the user verify their Pod URL + credentials BEFORE
        saving the profile. Any field left blank falls back to the saved profile, and
        finally to the server-wide env. Returns ``{ok, http_status, latency_ms, message,
        base_url, probe_path}``.
        """
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        base_url = ((body.oracle_base_url or "").strip().rstrip("/")
                    or profile.get("oracle_base_url")
                    or oracle_base)
        username = (body.oracle_username or "").strip() or profile.get("oracle_username") or oracle_user
        password = (body.oracle_password or "").strip() or dec_secret(profile.get("oracle_password", "")) or oracle_pass

        if not base_url:
            return {"ok": False, "message": "Oracle Pod URL is empty (no saved profile and no env fallback).",
                    "base_url": "", "http_status": 0, "latency_ms": 0}
        if not username or not password:
            return {"ok": False, "message": "Oracle username or password is empty (provide one or save them in your profile).",
                    "base_url": base_url, "http_status": 0, "latency_ms": 0}

        # Cheap probe: a 1-row invoices GET is light and exists in every Fusion instance.
        probe_path = "/fscmRestApi/resources/11.13.18.05/invoices"
        url = f"{base_url}{probe_path}"
        started = datetime.now(timezone.utc)
        try:
            async with httpx.AsyncClient(timeout=15, verify=_VERIFY_ORACLE_SSL) as cx:
                r = await cx.get(url, auth=(username, password),
                                 params={"limit": 1, "fields": "InvoiceId"},
                                 headers={"Accept": "application/json"})
            latency_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
            if 200 <= r.status_code < 300:
                msg = "Connected. Oracle Fusion responded successfully."
            elif r.status_code == 401:
                msg = "Authentication failed — check your Oracle username and password."
            elif r.status_code == 403:
                msg = "Authenticated but Oracle returned 403 (user lacks REST API access)."
            elif r.status_code == 404:
                msg = "Reached the host but the REST API path returned 404 — verify the Pod URL is correct."
            else:
                msg = f"Oracle responded with HTTP {r.status_code}."
            return {"ok": 200 <= r.status_code < 300, "http_status": r.status_code,
                    "latency_ms": latency_ms, "message": msg, "base_url": base_url,
                    "probe_path": probe_path}
        except httpx.ConnectError as e:
            return {"ok": False, "http_status": 0,
                    "latency_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                    "message": f"Cannot reach the host ({e}). Check the Pod URL and your network.",
                    "base_url": base_url, "probe_path": probe_path}
        except httpx.TimeoutException:
            return {"ok": False, "http_status": 0,
                    "latency_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                    "message": "The request timed out after 15s.",
                    "base_url": base_url, "probe_path": probe_path}
        except Exception as e:
            return {"ok": False, "http_status": 0,
                    "latency_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                    "message": f"Connection test failed: {e}",
                    "base_url": base_url, "probe_path": probe_path}

    # ---------------- Tenant Agent Setup (product_admin only) ----------------
    @api.get("/erp-agents/tenant-config")
    async def get_tenant_config(user: dict = Depends(get_current_user)):
        """List every agent in this tenant — baked-in + custom — with effective config.

        Visible to ``product_admin`` only. Each row shows ``effective`` (the values
        actually used at runtime) and ``override`` (the tenant override doc, if any),
        so the UI can show "Reset to default" for overridden rows.
        """
        _require_product_admin(user)
        tid = _tenant_id(user)
        keys = await _all_agent_keys_for_tenant(tid)
        overrides = {r["agent_key"]: r for r in await db.tenant_agent_config.find(
            {"tenant_id": tid}, {"_id": 0},
        ).to_list(500)}
        out = []
        for k in keys:
            cfg = await _resolve_agent_cfg(tid, k)
            if not cfg:
                continue
            base = AGENT_MAP.get(k) or {}
            out.append({
                "agent_key": k,
                "effective": cfg,
                "override": overrides.get(k),
                "baked_in_default": {
                    "method": base.get("method", ""),
                    "oracle_path": base.get("path", ""),
                    "display_name": base.get("name", ""),
                    "required_hint": base.get("required", ""),
                    "category": base.get("category", "core"),
                } if base else None,
            })
        return out

    @api.put("/erp-agents/tenant-config/{agent_key}")
    async def upsert_tenant_config(agent_key: str, body: TenantAgentConfigIn,
                                    user: dict = Depends(get_current_user)):
        """Upsert a tenant-level override for a baked-in agent. ``product_admin`` only.

        Custom agents are created via ``POST /erp-agents/tenant-config`` instead.
        """
        _require_product_admin(user)
        if agent_key not in AGENT_MAP:
            raise HTTPException(404, "Unknown baked-in agent_key — use POST /erp-agents/tenant-config to create a custom agent.")
        tid = _tenant_id(user)
        doc = body.model_dump(exclude_unset=False)
        doc.update({
            "tenant_id": tid, "agent_key": agent_key,
            "is_custom": False, "updated_at": iso(now_utc()),
            "updated_by": user.get("email", ""),
        })
        await db.tenant_agent_config.update_one(
            {"tenant_id": tid, "agent_key": agent_key},
            {"$set": doc, "$setOnInsert": {"id": new_id(), "created_at": iso(now_utc())}},
            upsert=True,
        )
        return {"ok": True, "effective": await _resolve_agent_cfg(tid, agent_key)}

    @api.post("/erp-agents/tenant-config")
    async def create_custom_agent(body: CustomAgentIn, user: dict = Depends(get_current_user)):
        """Create a brand-new tenant-scoped custom agent. ``product_admin`` only.

        ``agent_key`` must not collide with a baked-in key or an existing custom one
        in this tenant.
        """
        _require_product_admin(user)
        ak = body.agent_key.strip()
        if not ak or not _re.match(r"^[a-z0-9][a-z0-9-]{2,40}$", ak):
            raise HTTPException(400, "agent_key must be 3-40 chars, lowercase letters/digits/hyphens, starting with letter or digit.")
        if ak in AGENT_MAP:
            raise HTTPException(409, "agent_key collides with a baked-in agent.")
        tid = _tenant_id(user)
        if await db.tenant_agent_config.find_one({"tenant_id": tid, "agent_key": ak}):
            raise HTTPException(409, "agent_key already exists for this tenant.")
        doc = body.model_dump()
        doc.update({
            "id": new_id(), "tenant_id": tid, "agent_key": ak,
            "is_custom": True, "category": doc.get("category") or "core",
            "created_at": iso(now_utc()), "updated_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        })
        await db.tenant_agent_config.insert_one(doc)
        return {"ok": True, "effective": await _resolve_agent_cfg(tid, ak)}

    @api.delete("/erp-agents/tenant-config/{agent_key}")
    async def delete_tenant_config(agent_key: str, user: dict = Depends(get_current_user)):
        """Remove a tenant override. For baked-in agents this reverts to defaults;
        for custom agents it deletes the agent entirely."""
        _require_product_admin(user)
        tid = _tenant_id(user)
        res = await db.tenant_agent_config.delete_one({"tenant_id": tid, "agent_key": agent_key})
        if not res.deleted_count:
            raise HTTPException(404, "No tenant override for that agent_key")
        return {"ok": True}

    # ---------------- Per-user agent visibility (product_admin only) ----------------
    @api.get("/erp-agents/admin/users")
    async def list_tenant_users(user: dict = Depends(get_current_user)):
        """List every user in the system (product_admin is the SaaS owner and
        manages all tenants). Includes Oracle profile state, per-user agent
        overrides, and allowed_menus. ``product_admin`` only."""
        _require_product_admin(user)
        users = await db.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", -1).to_list(5000)
        out = []
        for u in users:
            comp = (u.get("company") or "").strip().lower()
            u_tid = "co:" + comp if comp else u["id"]
            profile = await db.user_oracle_profile.find_one({"user_id": u["id"]}, {"_id": 0}) or {}
            overrides = await db.user_agent_overrides.find(
                {"user_id": u["id"]}, {"_id": 0, "agent_key": 1, "enabled": 1},
            ).to_list(500)
            out.append({
                "id": u["id"], "email": u["email"], "name": u.get("name", ""),
                "company": u.get("company", ""), "role": u.get("role", "user"),
                "tenant_id": u_tid,
                "created_at": u.get("created_at"),
                "oracle_profile_configured": bool(profile.get("oracle_username")),
                "oracle_base_url": profile.get("oracle_base_url", ""),
                "agent_overrides": overrides,
                "allowed_menus": u.get("allowed_menus") or default_menus_for_role(u.get("role", "user")),
            })
        return out

    @api.put("/erp-agents/admin/users/{user_id}/agent-overrides/{agent_key}")
    async def set_user_agent_override(user_id: str, agent_key: str, body: UserAgentOverrideIn,
                                       user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        target = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not target:
            raise HTTPException(404, "User not found")
        # Resolve agent config using the target's tenant so the visibility check
        # uses *their* catalog (not the product admin's). product_admin manages
        # all tenants — no cross-tenant guard.
        tcomp = (target.get("company") or "").strip().lower()
        t_tid = "co:" + tcomp if tcomp else target["id"]
        cfg = await _resolve_agent_cfg(t_tid, agent_key)
        if not cfg:
            raise HTTPException(400, "Unknown agent_key")
        await db.user_agent_overrides.update_one(
            {"user_id": user_id, "agent_key": agent_key},
            {"$set": {"enabled": bool(body.enabled), "updated_at": iso(now_utc()),
                      "updated_by": user.get("email", "")}},
            upsert=True,
        )
        return {"ok": True, "enabled": bool(body.enabled)}

    @api.delete("/erp-agents/admin/users/{user_id}/agent-overrides/{agent_key}")
    async def clear_user_agent_override(user_id: str, agent_key: str,
                                         user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        res = await db.user_agent_overrides.delete_one({"user_id": user_id, "agent_key": agent_key})
        if not res.deleted_count:
            raise HTTPException(404, "No override for that user + agent")
        return {"ok": True}

    # ---------------- Main Menu Access Control (product_admin only) ----------------
    @api.get("/erp-agents/menu-catalog")
    async def get_menu_catalog(user: dict = Depends(get_current_user)):
        """Return the list of togglable top-level menu groups + the role-aware
        default selection. Used by the Users & Access drawer."""
        return {"menus": MENU_CATALOG, "defaults_by_role": {
            "product_admin": default_menus_for_role("product_admin"),
            "admin":         default_menus_for_role("admin"),
            "maker":         default_menus_for_role("maker"),
            "checker":       default_menus_for_role("checker"),
            "user":          default_menus_for_role("user"),
        }}

    @api.put("/erp-agents/admin/users/{user_id}/menus")
    async def set_user_menus(user_id: str, body: UserMenusIn,
                              user: dict = Depends(get_current_user)):
        """Replace a user's allowed top-level menus. ``product_admin`` only.
        Validates keys against ``ALL_MENU_KEYS`` to prevent typos."""
        _require_product_admin(user)
        target = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not target:
            raise HTTPException(404, "User not found")
        clean = [m for m in body.menus if m in ALL_MENU_KEYS]
        # If target is a product_admin we never strip the admin console from them;
        # they always retain access to the configuration surface that defines this list.
        if target.get("role") == "product_admin" and "admin" not in clean:
            clean.append("admin")
        await db.users.update_one(
            {"id": user_id},
            {"$set": {"allowed_menus": clean, "menus_updated_at": iso(now_utc()),
                      "menus_updated_by": user.get("email", "")}},
        )
        return {"ok": True, "allowed_menus": clean}

    # ---------------- Role + Invite (product_admin only) ----------------
    @api.put("/erp-agents/admin/users/{user_id}/role")
    async def set_user_role(user_id: str, body: UserRoleIn,
                             user: dict = Depends(get_current_user)):
        """Update a user's role. ``product_admin`` only.

        When promoting to ``product_admin`` we also ensure the admin menu is
        included in their allowed_menus so they don't lock themselves out.
        When demoting from ``product_admin`` we strip the admin menu (unless
        they kept it explicitly via the menu setter)."""
        _require_product_admin(user)
        target = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not target:
            raise HTTPException(404, "User not found")
        if target["id"] == user["id"] and body.role != "product_admin":
            raise HTTPException(400, "Cannot demote yourself")
        new_role = body.role
        update = {"role": new_role, "role_updated_at": iso(now_utc()),
                  "role_updated_by": user.get("email", "")}
        # Keep allowed_menus consistent with role defaults if not already set
        # appropriately (admin menu visibility).
        current_menus = target.get("allowed_menus") or default_menus_for_role(target.get("role", "user"))
        if new_role == "product_admin" and "admin" not in current_menus:
            update["allowed_menus"] = current_menus + ["admin"]
        elif new_role != "product_admin" and "admin" in current_menus:
            update["allowed_menus"] = [m for m in current_menus if m != "admin"]
        await db.users.update_one({"id": user_id}, {"$set": update})
        return {"ok": True, "role": new_role}

    @api.put("/erp-agents/admin/users/{user_id}/password")
    async def set_user_password(user_id: str, body: UserPasswordIn,
                                user: dict = Depends(get_current_user)):
        """Reset a user's password. ``product_admin`` only. The product_admin
        shares the new password with the user manually — no email is sent."""
        _require_product_admin(user)
        if not body.password or len(body.password) < 6:
            raise HTTPException(400, "Password must be at least 6 characters")
        target = await db.users.find_one({"id": user_id}, {"_id": 0, "email": 1})
        if not target:
            raise HTTPException(404, "User not found")
        from server import hash_password  # local import to avoid circulars
        await db.users.update_one(
            {"id": user_id},
            {"$set": {
                "password_hash": hash_password(body.password),
                "password_updated_at": iso(now_utc()),
                "password_updated_by": user.get("email", ""),
            }},
        )
        return {"ok": True, "email": target.get("email", "")}

    @api.post("/erp-agents/admin/users")
    async def invite_user(body: InviteUserIn, user: dict = Depends(get_current_user)):
        """Create a new user with role, company, and an initial password.
        ``product_admin`` only. Returns the created user (without password hash).
        The product_admin shares the initial password with the invitee manually
        — no email is sent."""
        _require_product_admin(user)
        email = body.email.lower().strip()
        if not email or "@" not in email:
            raise HTTPException(400, "Invalid email")
        if await db.users.find_one({"email": email}):
            raise HTTPException(400, "Email already registered")
        from server import hash_password  # local import to avoid circulars at module load
        role = body.role
        menus = default_menus_for_role(role)
        new_user = {
            "id": new_id(),
            "email": email,
            "name": body.name.strip(),
            "company": (body.company or "").strip(),
            "role": role,
            "allowed_menus": menus,
            "password_hash": hash_password(body.password),
            "created_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        }
        await db.users.insert_one(new_user)
        new_user.pop("password_hash", None)
        new_user.pop("_id", None)
        return {"ok": True, "user": new_user}

    @api.delete("/erp-agents/admin/users/{user_id}")
    async def delete_user(user_id: str, user: dict = Depends(get_current_user)):
        """Delete a user. ``product_admin`` only. Cannot delete yourself."""
        _require_product_admin(user)
        if user_id == user["id"]:
            raise HTTPException(400, "Cannot delete yourself")
        target = await db.users.find_one({"id": user_id}, {"_id": 0, "email": 1})
        if not target:
            raise HTTPException(404, "User not found")
        await db.users.delete_one({"id": user_id})
        # Best-effort cleanup of related data
        await db.user_agent_overrides.delete_many({"user_id": user_id})
        await db.user_oracle_profile.delete_many({"user_id": user_id})
        return {"ok": True, "deleted": target.get("email")}

    # ---------------- LLM Settings (product + tenant, product_admin only) ----------------
    async def _resolve_llm_choice(tid: str, purpose: str) -> dict:
        """Return ``{provider, id, label, api_key}`` for the given purpose.

        Precedence: tenant override > product default > hard-coded LLM_DEFAULTS.
        ``api_key`` is the tenant's BYOK key (Fernet-decrypted) if set, otherwise
        the Emergent universal key. Never raises — always returns *something*
        usable.
        """
        if purpose not in LLM_PURPOSES:
            purpose = "parse"
        tenant = await db.llm_settings.find_one({"_id": f"tenant:{tid}"})
        product = await db.llm_settings.find_one({"_id": "product"})

        choice = (tenant or {}).get(purpose) or (product or {}).get(purpose) or LLM_DEFAULTS[purpose]
        provider, model_id = choice.get("provider"), choice.get("id")
        # Whitelist guard: if product has a whitelist set, and the picked model isn't in it, fall back to defaults
        wl = (product or {}).get("whitelist") or []
        if wl and f"{provider}/{model_id}" not in wl:
            d = LLM_DEFAULTS[purpose]
            provider, model_id = d["provider"], d["id"]

        # BYOK
        api_key = emergent_key
        if tenant and tenant.get("byok_provider") == provider and tenant.get("byok_api_key"):
            api_key = dec_secret(tenant["byok_api_key"]) or emergent_key

        label = (LLM_CATALOG_INDEX.get(f"{provider}/{model_id}") or {}).get("label", model_id)
        return {"provider": provider, "id": model_id, "label": label, "api_key": api_key}

    @api.get("/erp-agents/llm-settings")
    async def get_llm_settings(user: dict = Depends(get_current_user)):
        """Returns product defaults + every tenant override + the model catalog.

        ``product_admin`` only. Tenant overrides carry a ``byok_set`` flag (the
        encrypted key itself is never returned).
        """
        _require_product_admin(user)
        product = await db.llm_settings.find_one({"_id": "product"}) or {}
        wx = await db.llm_settings.find_one({"_id": "watsonx"}) or {}
        qw = await db.llm_settings.find_one({"_id": "qwen"}) or {}
        tenants = []
        async for t in db.llm_settings.find({"_id": {"$regex": "^tenant:"}}):
            tenants.append({
                "tenant_id": t["_id"].split(":", 1)[1],
                "parse":    t.get("parse"),
                "suggest":  t.get("suggest"),
                "insights": t.get("insights"),
                "byok_provider": t.get("byok_provider", ""),
                "byok_project_id": t.get("byok_project_id", ""),
                "byok_set":      bool(t.get("byok_api_key")),
                "updated_at":    t.get("updated_at"),
            })
        return {
            "catalog": LLM_CATALOG,
            "defaults": LLM_DEFAULTS,
            "product": {
                "parse":    product.get("parse")    or LLM_DEFAULTS["parse"],
                "suggest":  product.get("suggest")  or LLM_DEFAULTS["suggest"],
                "insights": product.get("insights") or LLM_DEFAULTS["insights"],
                "whitelist": product.get("whitelist") or [],
            },
            "tenants": tenants,
            "watsonx": {
                "key_set": bool(wx.get("api_key")),
                "project_id": wx.get("project_id", ""),
                "url": wx.get("url", ""),
            },
            "qwen": {
                "key_set": bool(qw.get("api_key")),
                "base_url": qw.get("base_url", ""),
                "model": qw.get("model", ""),
            },
        }

    @api.put("/erp-agents/llm-settings/qwen")
    async def set_qwen_config(body: QwenConfigIn, user: dict = Depends(get_current_user)):
        """Alibaba Qwen (DashScope) credentials — powers the Planning & Budgeting AI chat."""
        _require_product_admin(user)
        update: dict = {"updated_at": iso(now_utc()), "updated_by": user.get("email", "")}
        if body.api_key:
            update["api_key"] = enc_secret(body.api_key.strip())
        if body.base_url is not None:
            update["base_url"] = body.base_url.strip()
        if body.model is not None:
            update["model"] = body.model.strip()
        await db.llm_settings.update_one({"_id": "qwen"}, {"$set": update}, upsert=True)
        return {"ok": True}

    @api.post("/erp-agents/llm-settings/qwen/test")
    async def test_qwen_config(user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        from qwen_llm import resolve_qwen_config, qwen_chat_messages
        cfg = await resolve_qwen_config(db)
        if not cfg:
            raise HTTPException(400, "Set the DashScope API key first")
        try:
            reply = await qwen_chat_messages(cfg, [{"role": "user", "content": "Reply with exactly: OK"}])
            return {"ok": True, "reply": (reply or "").strip()[:120], "model": cfg["model"]}
        except Exception as e:
            raise HTTPException(400, str(e)[:400])

    @api.put("/erp-agents/llm-settings/watsonx")
    async def set_watsonx_config(body: WatsonxConfigIn, user: dict = Depends(get_current_user)):
        """Shared Vakuai-level IBM watsonx credentials for ALLaM. product_admin only."""
        _require_product_admin(user)
        update: dict = {"updated_at": iso(now_utc()), "updated_by": user.get("email", "")}
        if body.api_key:
            update["api_key"] = enc_secret(body.api_key.strip())
        if body.project_id is not None:
            update["project_id"] = body.project_id.strip()
        if body.url is not None:
            update["url"] = body.url.strip()
        await db.llm_settings.update_one({"_id": "watsonx"}, {"$set": update}, upsert=True)
        return {"ok": True}

    @api.post("/erp-agents/llm-settings/watsonx/test")
    async def test_watsonx_config(user: dict = Depends(get_current_user)):
        """Fires a tiny prompt at ALLaM to validate the shared watsonx credentials."""
        _require_product_admin(user)
        shared = await db.llm_settings.find_one({"_id": "watsonx"}) or {}
        api_key = dec_secret(shared.get("api_key", ""))
        project_id = shared.get("project_id", "")
        if not api_key or not project_id:
            raise HTTPException(400, "Set the IBM API key and Project ID first")
        from watsonx_llm import watsonx_chat
        try:
            reply = await watsonx_chat(api_key=api_key, project_id=project_id,
                                       url=shared.get("url", ""),
                                       model_id="sdaia/allam-1-13b-instruct",
                                       system_message="", user_text="Reply with exactly: OK",
                                       max_tokens=10)
            return {"ok": True, "reply": (reply or "").strip()[:120]}
        except Exception as e:
            raise HTTPException(400, str(e)[:400])

    @api.put("/erp-agents/llm-settings/product")
    async def set_product_llm(body: LlmProductSettingsIn,
                                user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        # Validate every provided model exists in the catalog
        for purpose in LLM_PURPOSES:
            choice = getattr(body, purpose)
            if choice and f"{choice.provider}/{choice.id}" not in LLM_CATALOG_INDEX:
                raise HTTPException(400, f"Unknown model for {purpose}: {choice.provider}/{choice.id}")
        if body.whitelist:
            for item in body.whitelist:
                if item not in LLM_CATALOG_INDEX:
                    raise HTTPException(400, f"Unknown whitelist entry: {item}")
        update: dict = {"updated_at": iso(now_utc()), "updated_by": user.get("email", "")}
        for purpose in LLM_PURPOSES:
            c = getattr(body, purpose)
            if c:
                update[purpose] = {"provider": c.provider, "id": c.id}
        if body.whitelist is not None:
            update["whitelist"] = body.whitelist
        await db.llm_settings.update_one({"_id": "product"}, {"$set": update}, upsert=True)
        return {"ok": True}

    @api.put("/erp-agents/llm-settings/tenant/{tenant_id}")
    async def set_tenant_llm(tenant_id: str, body: LlmTenantSettingsIn,
                              user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        for purpose in LLM_PURPOSES:
            choice = getattr(body, purpose)
            if choice and f"{choice.provider}/{choice.id}" not in LLM_CATALOG_INDEX:
                raise HTTPException(400, f"Unknown model for {purpose}: {choice.provider}/{choice.id}")
        update: dict = {"updated_at": iso(now_utc()), "updated_by": user.get("email", "")}
        for purpose in LLM_PURPOSES:
            c = getattr(body, purpose)
            if c:
                update[purpose] = {"provider": c.provider, "id": c.id}
        if body.byok_provider is not None:
            update["byok_provider"] = body.byok_provider
        if body.byok_project_id is not None:
            update["byok_project_id"] = body.byok_project_id.strip()
        if body.byok_api_key:
            # Encrypt at rest (reuse the Oracle Fernet helper)
            update["byok_api_key"] = enc_secret(body.byok_api_key)
        elif body.byok_api_key == "":
            # Empty string explicitly clears the stored key
            update["byok_api_key"] = ""
        await db.llm_settings.update_one(
            {"_id": f"tenant:{tenant_id}"}, {"$set": update}, upsert=True,
        )
        return {"ok": True}

    @api.delete("/erp-agents/llm-settings/tenant/{tenant_id}")
    async def clear_tenant_llm(tenant_id: str, user: dict = Depends(get_current_user)):
        _require_product_admin(user)
        res = await db.llm_settings.delete_one({"_id": f"tenant:{tenant_id}"})
        if not res.deleted_count:
            raise HTTPException(404, "No tenant override")
        return {"ok": True}

    # ---------------- Wizard: lookups, agent field schemas, recent values ----------------
    async def _lookup_from_oracle(lookup_key: str, q: str, limit: int,
                                   o_user: str, o_pass: str, o_base: str) -> tuple[list[dict], str]:
        """Hit Oracle Fusion for a lookup. Returns (rows, status). status ∈
        {'ok', 'auth_error', 'network_error', 'oracle_error'}."""
        spec = LOOKUP_CATALOG.get(lookup_key)
        if not spec:
            return [], "oracle_error"
        url = f"{o_base}{spec['path']}"
        params: dict = {"limit": limit, "onlyData": "true"}
        if q:
            params["q"] = f"{spec['q']} LIKE '%{q}%'"
        try:
            async with httpx.AsyncClient(timeout=15, verify=_VERIFY_ORACLE_SSL) as cx:
                r = await cx.get(url, auth=(o_user, o_pass), params=params,
                                 headers={"Accept": "application/json"})
            if r.status_code == 401 or r.status_code == 403:
                return [], "auth_error"
            if r.status_code >= 400:
                return [], "oracle_error"
            data = r.json()
            items = data.get("items") if isinstance(data, dict) else None
            return (items or [])[:limit], "ok"
        except (httpx.ConnectError, httpx.TimeoutException):
            return [], "network_error"
        except Exception:
            return [], "oracle_error"

    async def _lookup_values(lookup_key: str, q: str, limit: int, tid: str,
                              o_user: str, o_pass: str, o_base: str) -> dict:
        """Return ``{rows, source, status}`` where rows is shaped for the UI:
        ``[{value, label, sub}, …]``. Hybrid caching:
          - cache='long'  → 24h Mongo cache (per tenant)
          - cache='short' → 60s Mongo cache (per tenant + q)
        Falls back to cache if Oracle is unreachable.
        """
        spec = LOOKUP_CATALOG.get(lookup_key)
        if not spec:
            raise HTTPException(404, f"Unknown lookup: {lookup_key}")
        ttl_seconds = 86400 if spec["cache"] == "long" else 60
        cache_key = f"{lookup_key}:{tid}:{q.lower()}"
        now = datetime.now(timezone.utc)
        cached = await db.lookup_cache.find_one({"key": cache_key})
        if cached:
            fetched = cached.get("fetched_at")
            # Mongo BSON datetimes come back naive; coerce to UTC for the diff
            if hasattr(fetched, "tzinfo") and fetched.tzinfo is None:
                fetched = fetched.replace(tzinfo=timezone.utc)
            if fetched and (now - fetched).total_seconds() < ttl_seconds:
                return {"rows": cached["rows"], "source": "cache", "status": "ok"}

        items, status = await _lookup_from_oracle(lookup_key, q, limit, o_user, o_pass, o_base)
        rows = [{
            "value": (it.get(spec["id"]) if it.get(spec["id"]) is not None else it.get(spec["label"])),
            "label": str(it.get(spec["label"], "")),
            "sub":   str(it.get(spec["sub"], "")) if spec.get("sub") else "",
        } for it in items if it.get(spec["label"]) is not None]
        if status == "ok":
            await db.lookup_cache.update_one(
                {"key": cache_key},
                {"$set": {"key": cache_key, "lookup_key": lookup_key, "tenant_id": tid,
                          "q": q, "rows": rows, "fetched_at": now}},
                upsert=True,
            )
            return {"rows": rows, "source": "oracle", "status": "ok"}

        # Fallback to stale cache if Oracle is down
        if cached:
            return {"rows": cached["rows"], "source": "stale_cache", "status": status}
        return {"rows": [], "source": "none", "status": status}

    async def _validate_lookup_value(lookup_key: str, value: str, tid: str,
                                       o_user: str, o_pass: str, o_base: str) -> tuple[str, str]:
        """Validate that ``value`` exists in the Oracle lookup.

        Returns ``(status, message)`` where status ∈ {'ok', 'not_found', 'unknown'}.
        Order of checks:
          1. Hit the cache — if exact match, ``ok``
          2. Live Oracle exact-match query — if found, ``ok``; if not, ``not_found``
          3. If Oracle is unreachable → ``unknown`` (treated as warning, not error)
        """
        spec = LOOKUP_CATALOG.get(lookup_key)
        if not spec:
            return "unknown", "Unknown lookup"
        v = str(value).strip()
        if not v:
            return "ok", ""

        # 1. Cache-fast path
        cache_rows = []
        async for c in db.lookup_cache.find({"lookup_key": lookup_key, "tenant_id": tid}, {"_id": 0, "rows": 1}):
            cache_rows.extend(c.get("rows", []))
        if any(r.get("value") == v or str(r.get("label", "")).lower() == v.lower() for r in cache_rows):
            return "ok", ""

        # 2. Live Oracle exact match
        items, status = await _lookup_from_oracle(lookup_key, v, 10, o_user, o_pass, o_base)
        if status == "ok":
            for it in items:
                if it.get(spec["id"]) == v or str(it.get(spec["label"], "")).strip().lower() == v.lower():
                    return "ok", ""
            return "not_found", f"Value not found in Oracle ({lookup_key})"
        return "unknown", f"Could not verify against Oracle ({status})"

    def _validate_field_format(field: dict, value) -> str:
        """Return an error message for format issues, or '' if clean."""
        if value in (None, ""):
            return "This field is required" if field.get("required") else ""
        if field.get("type") == "date":
            if not isinstance(value, str) or not _re.match(r"^\d{4}-\d{2}-\d{2}$", value):
                return "Use date format YYYY-MM-DD"
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                return "Invalid calendar date"
        if field.get("type") == "number":
            try:
                float(str(value).replace(",", ""))
            except (TypeError, ValueError):
                return "Must be a number"
        if field.get("type") == "textarea" and field["name"].endswith("_json"):
            try:
                _json.loads(value) if isinstance(value, str) else value
            except _json.JSONDecodeError as e:
                return f"Invalid JSON: {e.msg}"
        return ""

    @api.post("/erp-agents/attachments/upload")
    async def upload_attachment(file: UploadFile = File(...),
                                 user: dict = Depends(get_current_user)):
        """Upload a PDF or Excel file. Returns ``attachment_id`` to embed in the
        wizard's ``field_values.attachments`` array. The file is held server-side
        until the next agent run, then POSTed to Oracle as a child attachment."""
        fname = file.filename or "unnamed"
        ext = "." + fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext not in ALLOWED_UPLOAD_EXTS:
            raise HTTPException(400, f"Only {sorted(ALLOWED_UPLOAD_EXTS)} files are accepted.")
        content = await file.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File exceeds {MAX_UPLOAD_BYTES // (1024*1024)} MB limit.")
        if file.content_type and file.content_type not in ALLOWED_UPLOAD_MIME:
            # Accept extension-validated files even if browser sent a generic mime
            pass
        doc = {
            "id": new_id(),
            "user_id": user["id"],
            "tenant_id": _tenant_id(user),
            "file_name": fname,
            "content_type": file.content_type or "application/octet-stream",
            "size": len(content),
            "content_b64": base64.b64encode(content).decode("ascii"),
            "created_at": iso(now_utc()),
            "consumed_at": None,
        }
        await db.erp_attachments.insert_one(doc)
        return {
            "attachment_id": doc["id"], "file_name": fname,
            "content_type": doc["content_type"], "size": len(content),
        }

    @api.get("/erp-agents/attachments/{attachment_id}")
    async def get_attachment_meta(attachment_id: str, user: dict = Depends(get_current_user)):
        doc = await db.erp_attachments.find_one(
            {"id": attachment_id, "user_id": user["id"]},
            {"_id": 0, "content_b64": 0},
        )
        if not doc:
            raise HTTPException(404, "Attachment not found")
        return doc

    @api.delete("/erp-agents/attachments/{attachment_id}")
    async def delete_attachment(attachment_id: str, user: dict = Depends(get_current_user)):
        res = await db.erp_attachments.delete_one(
            {"id": attachment_id, "user_id": user["id"]},
        )
        if not res.deleted_count:
            raise HTTPException(404, "Attachment not found")
        return {"ok": True}

    @api.post("/erp-agents/{agent_key}/suggest")
    async def suggest_fields(agent_key: str, body: ErpAgentIn,
                              user: dict = Depends(get_current_user)):
        """Inline autosuggest: parse the free-text prompt with the LLM, extract
        candidate values for the agent's wizard fields, and validate each against
        the live Oracle lookup. Returns ``{suggestions: [{field, label, value,
        validated, source}]}``. Empty when the prompt is too short or no schema.

        Read-only — never writes anything, safe to call on every debounced keystroke.
        """
        if not body.prompt or len(body.prompt.strip()) < 8:
            return {"suggestions": [], "message": ""}
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            return {"suggestions": [], "message": ""}
        schema = AGENT_FIELDS.get(agent_key, [])
        if not schema:
            return {"suggestions": [], "message": ""}

        current = body.field_values or {}
        # Only suggest for fields that are still empty (don't overwrite user picks)
        candidates = [
            f for f in schema
            if f.get("type") != "file" and not current.get(f["name"])
        ]
        if not candidates:
            return {"suggestions": [], "message": ""}

        # Build a compact "schema hint" for the LLM
        choice = await _resolve_llm_choice(tid, "suggest")
        if not choice.get("api_key"):
            return {"suggestions": [], "message": ""}

        field_list = "\n".join(
            f"- {f['name']} ({f.get('type','text')}{', lookup=' + f['lookup'] if f.get('lookup') else ''}): {f['label']}"
            for f in candidates
        )
        try:
            session_id = f"suggest-{user['id']}-{agent_key}"
            sys_msg = (
                "You extract structured field values from a user's free-text prompt for an Oracle Fusion ERP wizard. "
                "Output ONLY a JSON object: {\"suggestions\": [{\"field\": \"<name>\", \"value\": \"<value>\"}, ...]}. "
                "Skip fields you can't confidently extract. Dates MUST be YYYY-MM-DD. Numbers MUST be plain digits. "
                "Don't invent values — only extract what the user actually wrote."
            )
            user_msg = (
                f"Agent: {cfg['name']}\n"
                f"Empty fields:\n{field_list}\n\n"
                f"User prompt:\n{body.prompt}"
            )
            raw = await _llm_send(choice, sys_msg, user_msg, session_id)
            # Strip markdown code fences if present
            txt = (raw or "").strip()
            if txt.startswith("```"):
                txt = _re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=_re.IGNORECASE | _re.DOTALL)
            try:
                parsed = _json.loads(txt)
            except _json.JSONDecodeError:
                # Find the first { ... last } pair as a fallback
                m = _re.search(r"\{.*\}", txt, _re.DOTALL)
                parsed = _json.loads(m.group(0)) if m else {"suggestions": []}
            llm_sugs = parsed.get("suggestions", []) if isinstance(parsed, dict) else []
        except Exception:
            return {"suggestions": [], "message": ""}

        # Validate each suggestion: lookups go through Oracle exact-match;
        # date/number go through the format check.
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base

        out = []
        candidate_map = {f["name"]: f for f in candidates}
        for s in llm_sugs[:10]:
            name = s.get("field")
            value = s.get("value")
            if not name or value in (None, "") or name not in candidate_map:
                continue
            f = candidate_map[name]
            validated = "unvalidated"
            if f.get("lookup") and o_base and o_user:
                status, _ = await _validate_lookup_value(f["lookup"], str(value), tid, o_user, o_pass, o_base)
                validated = "ok" if status == "ok" else ("not_found" if status == "not_found" else "unverified")
            elif f.get("type") in ("date", "number"):
                err = _validate_field_format(f, value)
                validated = "ok" if not err else "invalid"
            else:
                validated = "ok"
            out.append({
                "field": name, "label": f["label"], "value": str(value),
                "validated": validated, "type": f.get("type", "text"),
                "lookup": f.get("lookup", ""),
            })
        return {"suggestions": out, "message": ""}

    @api.post("/erp-agents/{agent_key}/validate")
    async def validate_run(agent_key: str, body: ErpAgentIn, user: dict = Depends(get_current_user)):
        """Pre-flight validation of the wizard payload.

        Returns ``{ok, field_errors, field_warnings}`` — main agent doesn't fire the
        Oracle call. Errors block submission; warnings (e.g. "Oracle unreachable")
        only display. Frontend chains: validate → on errors show inline, on
        clean continue to /run.
        """
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            raise HTTPException(404, "Unknown agent")
        schema = AGENT_FIELDS.get(agent_key, [])
        field_values = body.field_values or {}

        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base

        field_errors: dict[str, str] = {}
        field_warnings: dict[str, str] = {}

        for f in schema:
            name = f["name"]
            value = field_values.get(name, "")
            # File-upload fields are validated client-side; backend just trusts the IDs
            if f.get("type") == "file":
                continue
            # 1. Format / required
            fmt_err = _validate_field_format(f, value)
            if fmt_err:
                field_errors[name] = fmt_err
                continue
            # 2. Lookup membership (skip if Oracle is unconfigured)
            if f.get("lookup") and value and o_base and o_user:
                status, msg = await _validate_lookup_value(f["lookup"], value, tid, o_user, o_pass, o_base)
                if status == "not_found":
                    field_errors[name] = msg
                elif status == "unknown":
                    field_warnings[name] = msg

        return {
            "ok": len(field_errors) == 0,
            "field_errors": field_errors,
            "field_warnings": field_warnings,
            "agent_key": agent_key,
        }

    async def _record_recent_value(user_id: str, field_name: str, value, label: str = ""):
        """Append a value to the user's recent list (max 5, most-recent first)."""
        if value in (None, ""):
            return
        doc = await db.user_recent_values.find_one({"user_id": user_id, "field_name": field_name})
        items = (doc or {}).get("items", [])
        items = [i for i in items if i.get("value") != value]
        items.insert(0, {"value": value, "label": label or str(value),
                          "used_at": iso(now_utc())})
        items = items[:5]
        await db.user_recent_values.update_one(
            {"user_id": user_id, "field_name": field_name},
            {"$set": {"user_id": user_id, "field_name": field_name, "items": items}},
            upsert=True,
        )

    @api.get("/erp-agents/agent-fields/{agent_key}")
    async def get_agent_fields(agent_key: str, user: dict = Depends(get_current_user)):
        """Return the wizard field schema for an agent plus user-defaults + recent values."""
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            raise HTTPException(404, "Unknown agent")
        fields = AGENT_FIELDS.get(agent_key, [])
        # Per-user recent values for any field that appears
        recent_docs = await db.user_recent_values.find(
            {"user_id": user["id"], "field_name": {"$in": [f["name"] for f in fields]}},
            {"_id": 0},
        ).to_list(50)
        recent_map = {d["field_name"]: d["items"][:5] for d in recent_docs}
        # Tenant default seeds (BU, Ledger, Currency, etc.)
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        tenant = await db.oracle_settings.find_one({"_id": "default"}) or {}
        default_for = {
            "business_unit":  profile.get("business_unit") or tenant.get("business_unit") or "",
            "procurement_bu": profile.get("procurement_bu") or tenant.get("procurement_bu") or "",
            "legal_employer": profile.get("legal_employer") or tenant.get("legal_employer") or "",
            "ledger_name":    profile.get("ledger_name") or tenant.get("ledger_name") or "",
            "currency":       profile.get("default_currency") or tenant.get("default_currency") or "USD",
            "country":        profile.get("default_country") or tenant.get("default_country") or "US",
        }
        enriched = []
        for f in fields:
            seed = default_for.get(f["name"])  # Match on field NAME
            enriched.append({
                **f,
                "recent": recent_map.get(f["name"], []),
                "tenant_default": seed or f.get("default", ""),
            })
        return {
            "agent_key": agent_key, "agent_name": cfg["name"],
            "fields": enriched,
            "lookup_specs": {k: {"create_agent": v.get("create_agent")} for k, v in LOOKUP_CATALOG.items()},
        }

    @api.get("/erp-agents/lookups/{lookup_key}")
    async def lookup_values_endpoint(lookup_key: str, q: str = "", limit: int = 20,
                                      user: dict = Depends(get_current_user)):
        """Searchable Oracle-backed dropdown source. Falls back to stale cache when
        Oracle is unreachable."""
        if lookup_key not in LOOKUP_CATALOG:
            raise HTTPException(404, f"Unknown lookup: {lookup_key}")
        tid = _tenant_id(user)
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        if not o_base or not o_user:
            return {"rows": [], "source": "unconfigured", "status": "unconfigured",
                    "message": "Set up your Oracle profile to enable live lookups."}
        result = await _lookup_values(lookup_key, q.strip(), min(limit, 50), tid, o_user, o_pass, o_base)
        # Restrict dropdown values to the user's assigned data access rows (if any)
        cat = {"business_units": "business_unit", "procurement_bus": "business_unit",
               "ledgers": "ledger", "inventory_orgs": "inventory_org",
               "subinventories": "subinventory", "asset_books": "asset_book"}.get(lookup_key)
        if cat:
            allowed = _access_sets(profile).get(cat)
            if allowed:
                low = {a.lower() for a in allowed}
                result["rows"] = [r for r in result.get("rows", [])
                                  if str(r.get("value", "")).lower() in low
                                  or str(r.get("label", "")).lower() in low]
                result["restricted"] = True
        return result

    @api.get("/erp-agents/recent-values/{field_name}")
    async def get_recent_values(field_name: str, user: dict = Depends(get_current_user)):
        doc = await db.user_recent_values.find_one(
            {"user_id": user["id"], "field_name": field_name}, {"_id": 0},
        )
        return {"items": (doc or {}).get("items", [])[:5]}

    # ---------------- Data access enforcement ----------------
    _ACCESS_CATEGORIES = ("business_unit", "ledger", "inventory_org", "subinventory", "asset_book")

    def _access_sets(profile: dict) -> dict:
        """{"business_unit": {...allowed values...}, ...} from the user's data_access rows.
        A category with no values in any row means: no restriction for that category."""
        rows = profile.get("data_access") or []
        out: dict = {}
        for cat in _ACCESS_CATEGORIES:
            vals = {str(r.get(cat, "")).strip() for r in rows if str(r.get(cat, "")).strip()}
            if vals:
                out[cat] = vals
        return out

    def _access_category_for_key(key: str) -> Optional[str]:
        k = key.lower().replace("_", "").replace(" ", "")
        if "subinventory" in k:
            return "subinventory"
        if "businessunit" in k or k in ("buname", "bu") or "procurementbu" in k or "requisitioningbu" in k:
            return "business_unit"
        if "ledger" in k:
            return "ledger"
        if "booktypecode" in k or "assetbook" in k:
            return "asset_book"
        if "organizationcode" in k or "inventoryorganization" in k:
            return "inventory_org"
        return None

    def _find_access_violations(payload, sets: dict, path: str = "") -> list:
        v: list = []
        if isinstance(payload, dict):
            for key, val in payload.items():
                if isinstance(val, (dict, list)):
                    v.extend(_find_access_violations(val, sets, f"{path}{key}."))
                elif isinstance(val, str) and val.strip():
                    cat = _access_category_for_key(key)
                    if cat and cat in sets and val.strip().lower() not in {a.lower() for a in sets[cat]}:
                        v.append({"field": f"{path}{key}", "value": val.strip(), "category": cat,
                                  "allowed": sorted(sets[cat])})
        elif isinstance(payload, list):
            for i, item in enumerate(payload):
                v.extend(_find_access_violations(item, sets, f"{path}[{i}]."))
        return v

    @api.post("/erp-agents/{agent_key}/run")
    async def run_agent(agent_key: str, body: ErpAgentIn, user: dict = Depends(get_current_user)):
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key)
        if not cfg:
            raise HTTPException(404, f"Unknown agent: {agent_key}")
        if not cfg["enabled"] and user.get("role") != "product_admin":
            raise HTTPException(403, "This agent is disabled for your tenant.")
        if user.get("role") != "product_admin":
            disabled = await _user_disabled_keys(user["id"])
            if agent_key in disabled:
                raise HTTPException(403, "This agent is disabled for your user account.")

        tenant = await db.oracle_settings.find_one({"_id": "default"}) or {}
        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        defaults = {k: (profile.get(k) or tenant.get(k) or "") for k in DEFAULT_KEYS}

        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        if not o_base or not o_user:
            return {"status": "unconfigured", "message": "Oracle Fusion credentials not configured. Set up your Oracle profile or backend/.env."}

        # ============ Wizard: structured field collection ============
        schema = AGENT_FIELDS.get(agent_key, [])
        field_values = body.field_values or {}
        if schema and not body.force_run:
            # Missing required fields → ask the user for them
            missing = []
            for f in schema:
                if f.get("type") == "file":
                    continue  # File uploads are optional + validated client-side
                v = field_values.get(f["name"], "")
                if f.get("required") and (v in (None, "")):
                    missing.append(f["name"])
            if missing:
                return {
                    "status": "needs_input",
                    "agent_key": agent_key,
                    "agent_name": cfg["name"],
                    "missing_fields": missing,
                    "field_values": field_values,
                    "message": f"Please provide {len(missing)} more field(s) to run this agent.",
                }

        # If the wizard supplied structured values, persist them as 'recent' for next time.
        for name, val in field_values.items():
            await _record_recent_value(user["id"], name, val)

        # Build the LLM prompt: original free-text + structured values (helps the LLM produce
        # a precise Oracle payload).
        merged_prompt = body.prompt or ""
        if field_values:
            extra = "\n".join(f"  - {k}: {v}" for k, v in field_values.items() if v not in (None, ""))
            if extra:
                merged_prompt = (merged_prompt + "\n\nStructured field values:\n" + extra).strip()

        rag_text = await _rag_context(tid, agent_key)
        parsed = await llm_parse(cfg, merged_prompt, defaults, rag_text, tid=tid,
                                 access_sets=_access_sets(profile))
        if "error" in parsed:
            return {"status": "llm_error", "message": parsed["error"], "parsed": parsed}
        # Pass any uploaded attachments through to the Oracle child-attachment step.
        att_ids = field_values.get("attachments") if field_values else None
        if att_ids:
            if isinstance(att_ids, str):
                att_ids = [att_ids]
            parsed["attachment_ids"] = att_ids
        return await _execute_with_payload(agent_key, cfg, merged_prompt, parsed, user,
                                            o_user, o_pass, tid, o_base=o_base, source="prompt")

    async def _post_attachments_to_oracle(agent_key: str, parent_id: str,
                                            attachment_ids: list, user: dict,
                                            o_user: str, o_pass: str, base_url: str,
                                            parent_path: str) -> list:
        """For agents that support file attachments, POST each uploaded file to
        Oracle's child attachments resource. Returns a list of per-file results.
        """
        spec = ATTACHMENT_SUPPORT.get(agent_key)
        if not spec or not parent_id or not attachment_ids:
            return []
        results = []
        url = f"{base_url}{parent_path}/{parent_id}/{spec['child']}"
        headers = {"Content-Type": "application/vnd.oracle.adf.resourceitem+json", "Accept": "application/json"}
        async with httpx.AsyncClient(timeout=60, verify=_VERIFY_ORACLE_SSL) as cx:
            for aid in attachment_ids:
                doc = await db.erp_attachments.find_one(
                    {"id": aid, "user_id": user["id"]},
                )
                if not doc:
                    results.append({"attachment_id": aid, "status": "missing"})
                    continue
                payload = {
                    "FileName": doc["file_name"],
                    "Title": doc["file_name"],
                    "DatatypeCode": "FILE",
                    "CategoryName": "MISC",
                    "FileContents": doc["content_b64"],
                    "ContentType": doc["content_type"],
                }
                try:
                    r = await cx.post(url, auth=(o_user, o_pass), headers=headers, json=payload)
                    results.append({
                        "attachment_id": aid, "file_name": doc["file_name"],
                        "http_status": r.status_code,
                        "status": "ok" if 200 <= r.status_code < 300 else "oracle_error",
                        "preview": r.text[:300],
                    })
                    if 200 <= r.status_code < 300:
                        await db.erp_attachments.update_one(
                            {"id": aid},
                            {"$set": {"consumed_at": iso(now_utc()),
                                      "parent_agent_key": agent_key,
                                      "parent_record_id": parent_id}},
                        )
                except Exception as e:
                    results.append({"attachment_id": aid, "file_name": doc["file_name"],
                                    "status": "network_error", "message": str(e)})
        return results

    async def _execute_with_payload(agent_key: str, cfg: dict, prompt: str,
                                     parsed: dict, user: dict,
                                     o_user: str, o_pass: str, tid: str,
                                     o_base: str = "", source: str = "prompt") -> dict:
        """Send a parsed Oracle payload to Fusion, persist the result + run insights + email.

        Shared by ``run_agent`` (LLM-parsed) and ``replay_saved_query`` (cached payload).
        ``o_base`` is the effective Fusion base URL (per-user override or env fallback).
        """
        base_url = o_base or oracle_base
        # ---- Data access enforcement: block writes outside the user's assigned rows ----
        if cfg["method"] != "GET":
            prof = await db.user_oracle_profile.find_one({"user_id": user.get("id", "")}) or {}
            sets = _access_sets(prof)
            violations = _find_access_violations(parsed, sets) if sets else []
            if violations:
                first = violations[0]
                msg = (f"Access denied — '{first['value']}' is outside your assigned "
                       f"{first['category'].replace('_', ' ')} access. "
                       f"Allowed: {', '.join(first['allowed'])}.")
                await db.erp_records.insert_one({
                    "id": new_id(), "tenant_id": tid, "agent_key": agent_key,
                    "agent_name": cfg["name"], "method": cfg["method"], "prompt": prompt,
                    "parsed_payload": parsed, "oracle_status": 0, "oracle_record_id": "",
                    "oracle_response_preview": "", "summary": f"Blocked by data access: {msg}",
                    "source": source, "status": "access_denied",
                    "created_at": iso(now_utc()), "created_by": user.get("email", ""),
                })
                return {"status": "access_denied", "message": msg,
                        "violations": violations, "parsed": parsed}
        url = f"{base_url}{cfg['path']}"
        auth = (o_user, o_pass)
        headers = {"Content-Type": "application/vnd.oracle.adf.resourceitem+json", "Accept": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=30, verify=_VERIFY_ORACLE_SSL) as cx:
                if cfg["method"] == "GET":
                    params = {k: v for k, v in parsed.items() if k in ("q", "fields", "limit", "offset", "orderBy") and v}
                    if "limit" not in params:
                        params["limit"] = 25
                    r = await cx.get(url, auth=auth, params=params)
                else:
                    r = await cx.post(url, auth=auth, headers=headers, json=parsed)
            body_text = r.text[:4000]
            try:
                data = r.json()
            except Exception:
                data = {"raw": body_text}

            oracle_record_id = _extract_oracle_id(data) if r.status_code < 400 else ""
            summary = _summarize_record(agent_key, parsed, oracle_record_id)

            # Push file attachments to the Oracle child resource for supported agents.
            attachment_ids = parsed.pop("attachment_ids", None) if isinstance(parsed, dict) else None
            attachment_results = []
            if (r.status_code < 400 and oracle_record_id and attachment_ids
                    and agent_key in ATTACHMENT_SUPPORT):
                attachment_results = await _post_attachments_to_oracle(
                    agent_key, oracle_record_id, attachment_ids, user,
                    o_user, o_pass, base_url, cfg["path"],
                )

            insights = None
            if r.status_code < 400 and agent_key in INSIGHT_AGENTS:
                insights = await _llm_insights(agent_key, prompt, data, tid=tid)

            email_result = None
            if (
                r.status_code < 400
                and agent_key == "finance-narrative"
                and isinstance(parsed, dict)
                and isinstance(parsed.get("recipient_email"), str)
                and "@" in parsed["recipient_email"]
            ):
                email_result = _send_narrative_email(
                    parsed["recipient_email"], cfg["name"], prompt, insights, data
                )

            await db.erp_records.insert_one({
                "id": new_id(),
                "tenant_id": tid,
                "agent_key": agent_key,
                "agent_name": cfg["name"],
                "method": cfg["method"],
                "prompt": prompt,
                "parsed_payload": parsed,
                "oracle_status": r.status_code,
                "oracle_record_id": oracle_record_id,
                "oracle_response_preview": body_text[:1000],
                "insights": insights,
                "email_result": email_result,
                "summary": summary,
                "source": source,
                "created_at": iso(now_utc()),
                "created_by": user.get("email", ""),
            })
            # Also persist to the per-agent collection so the Vakuai Database
            # Explorer surfaces a dedicated table for each agent. Best-effort —
            # never fail the user-facing request on a logging issue.
            try:
                from seed_collections import _agent_collection_name
                await db[_agent_collection_name(agent_key)].insert_one({
                    "id": new_id(),
                    "tenant_id": tid,
                    "agent_key": agent_key,
                    "agent_name": cfg["name"],
                    "category": cfg.get("category", "core"),
                    "method": cfg["method"],
                    "path": cfg["path"],
                    "prompt": prompt,
                    "parsed_payload": parsed,
                    "oracle_status": r.status_code,
                    "oracle_record_id": oracle_record_id,
                    "oracle_response_preview": body_text[:1000],
                    "insights": insights,
                    "summary": summary,
                    "source": source,
                    "_demo": False,
                    "created_at": iso(now_utc()),
                    "created_by": user.get("email", ""),
                })
            except Exception:
                pass
            return {"status": "ok" if r.status_code < 400 else "oracle_error",
                    "http_status": r.status_code, "parsed_payload": parsed, "oracle_response": data,
                    "insights": insights,
                    "email_result": email_result,
                    "attachment_results": attachment_results,
                    "summary": summary, "oracle_record_id": oracle_record_id}
        except Exception as e:
            return {"status": "network_error", "message": str(e), "parsed_payload": parsed}

    @api.get("/erp-agents/records")
    async def list_records(agent_key: Optional[str] = None, limit: int = 50,
                           user: dict = Depends(get_current_user)):
        """List ERP records for the current tenant (company-level if set on the user, else user.id).

        Returns the data captured from prior agent runs — used for history UIs and
        as the source for the RAG context injected on subsequent runs.
        """
        q = {"tenant_id": _tenant_id(user)}
        if agent_key:
            tid = _tenant_id(user)
            cfg = await _resolve_agent_cfg(tid, agent_key)
            if not cfg:
                raise HTTPException(400, "Unknown agent_key")
            q["agent_key"] = agent_key
        return await db.erp_records.find(q, {"_id": 0}).sort("created_at", -1).limit(min(limit, 500)).to_list(min(limit, 500))

    @api.delete("/erp-agents/records/{rid}")
    async def delete_record(rid: str, user: dict = Depends(get_current_user)):
        res = await db.erp_records.delete_one({"id": rid, "tenant_id": _tenant_id(user)})
        if not res.deleted_count:
            raise HTTPException(404, "Record not found")
        return {"ok": True}

    # ---------------- Saved Queries ----------------
    @api.post("/erp-agents/saved-queries")
    async def save_query(body: dict, user: dict = Depends(get_current_user)):
        """Star a successful run as a saved query for one-click replay.

        Expects ``{agent_key, label, prompt, parsed_payload}``. Tenant-scoped.
        Replay later via POST /api/erp-agents/saved-queries/{id}/replay.
        """
        agent_key = body.get("agent_key")
        tid = _tenant_id(user)
        cfg = await _resolve_agent_cfg(tid, agent_key) if agent_key else None
        if not cfg:
            raise HTTPException(400, "Unknown agent_key")
        label = (body.get("label") or "").strip()[:120]
        prompt = (body.get("prompt") or "").strip()
        parsed = body.get("parsed_payload")
        if not label or not prompt or not isinstance(parsed, dict):
            raise HTTPException(400, "label, prompt, and parsed_payload (object) are required")
        doc = {
            "id": new_id(),
            "tenant_id": tid,
            "agent_key": agent_key,
            "agent_name": cfg["name"],
            "label": label,
            "prompt": prompt,
            "parsed_payload": parsed,
            "run_count": 0,
            "last_run_at": None,
            "created_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        }
        await db.erp_saved_queries.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.get("/erp-agents/saved-queries")
    async def list_saved_queries(agent_key: Optional[str] = None,
                                 user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tenant_id(user)}
        if agent_key:
            cfg = await _resolve_agent_cfg(q["tenant_id"], agent_key)
            if not cfg:
                raise HTTPException(400, "Unknown agent_key")
            q["agent_key"] = agent_key
        return await db.erp_saved_queries.find(q, {"_id": 0}).sort("created_at", -1).limit(200).to_list(200)

    @api.delete("/erp-agents/saved-queries/{sid}")
    async def delete_saved_query(sid: str, user: dict = Depends(get_current_user)):
        res = await db.erp_saved_queries.delete_one({"id": sid, "tenant_id": _tenant_id(user)})
        if not res.deleted_count:
            raise HTTPException(404, "Saved query not found")
        return {"ok": True}

    @api.post("/erp-agents/saved-queries/{sid}/replay")
    async def replay_saved_query(sid: str, user: dict = Depends(get_current_user)):
        """Replay a saved query using its cached parsed_payload (skips the LLM parse step)."""
        tid = _tenant_id(user)
        saved = await db.erp_saved_queries.find_one({"id": sid, "tenant_id": tid})
        if not saved:
            raise HTTPException(404, "Saved query not found")

        profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        if not o_base or not o_user:
            return {"status": "unconfigured",
                    "message": "Oracle Fusion credentials not configured."}

        cfg = await _resolve_agent_cfg(tid, saved["agent_key"])
        if not cfg:
            raise HTTPException(400, "Saved query references an unknown agent.")
        result = await _execute_with_payload(
            saved["agent_key"], cfg, saved["prompt"], saved["parsed_payload"],
            user, o_user, o_pass, tid, o_base=o_base, source=f"saved_query:{sid}",
        )
        await db.erp_saved_queries.update_one(
            {"id": sid, "tenant_id": tid},
            {"$set": {"last_run_at": iso(now_utc())}, "$inc": {"run_count": 1}},
        )
        return {**result, "saved_query_id": sid, "replayed": True}

    # ---------------- Schedules ----------------
    @api.post("/erp-agents/schedules")
    async def create_schedule(body: ScheduleIn, user: dict = Depends(get_current_user)):
        """Create a schedule that will replay a saved query on a daily/weekly/monthly cadence."""
        tid = _tenant_id(user)
        saved = await db.erp_saved_queries.find_one({"id": body.saved_query_id, "tenant_id": tid})
        if not saved:
            raise HTTPException(400, "saved_query_id not found for this tenant")
        nxt = _next_run(body.cadence, body.day_of_week or 0, body.day_of_month or 1, body.hour_utc)
        doc = {
            "id": new_id(),
            "tenant_id": tid,
            "saved_query_id": body.saved_query_id,
            "agent_key": saved["agent_key"],
            "label": saved["label"],
            "cadence": body.cadence,
            "day_of_week": body.day_of_week or 0,
            "day_of_month": body.day_of_month or 1,
            "hour_utc": body.hour_utc,
            "enabled": bool(body.enabled),
            "owner_user_id": user["id"],
            "owner_email": user.get("email", ""),
            "last_run_at": None,
            "last_status": None,
            "next_run_at": iso(nxt),
            "run_count": 0,
            "created_at": iso(now_utc()),
            "created_by": user.get("email", ""),
        }
        await db.erp_schedules.insert_one(doc)
        doc.pop("_id", None)
        return doc

    @api.get("/erp-agents/schedules")
    async def list_schedules(saved_query_id: Optional[str] = None,
                              user: dict = Depends(get_current_user)):
        q = {"tenant_id": _tenant_id(user)}
        if saved_query_id:
            q["saved_query_id"] = saved_query_id
        return await db.erp_schedules.find(q, {"_id": 0}).sort("next_run_at", 1).to_list(500)

    @api.delete("/erp-agents/schedules/{sid}")
    async def delete_schedule(sid: str, user: dict = Depends(get_current_user)):
        res = await db.erp_schedules.delete_one({"id": sid, "tenant_id": _tenant_id(user)})
        if not res.deleted_count:
            raise HTTPException(404, "Schedule not found")
        return {"ok": True}

    @api.post("/erp-agents/schedules/{sid}/toggle")
    async def toggle_schedule(sid: str, user: dict = Depends(get_current_user)):
        sched = await db.erp_schedules.find_one({"id": sid, "tenant_id": _tenant_id(user)})
        if not sched:
            raise HTTPException(404, "Schedule not found")
        new_enabled = not bool(sched.get("enabled"))
        await db.erp_schedules.update_one(
            {"id": sid}, {"$set": {"enabled": new_enabled}},
        )
        return {"ok": True, "enabled": new_enabled}

    async def _run_one_schedule(s: dict, now: datetime) -> dict:
        """Execute a single schedule doc and advance its bookkeeping fields.

        Returns ``{schedule_id, status, next_run_at?}``. Idempotent at the
        schedule level — even if called twice, ``next_run_at`` is recomputed
        from "now", so subsequent ticks won't double-fire.
        """
        saved = await db.erp_saved_queries.find_one(
            {"id": s["saved_query_id"], "tenant_id": s["tenant_id"]}, {"_id": 0},
        )
        if not saved:
            await db.erp_schedules.update_one(
                {"id": s["id"]},
                {"$set": {"last_status": "saved_query_missing", "last_run_at": iso(now)}},
            )
            return {"schedule_id": s["id"], "status": "saved_query_missing"}
        owner = await db.users.find_one({"id": s["owner_user_id"]}, {"_id": 0})
        if not owner:
            await db.erp_schedules.update_one(
                {"id": s["id"]},
                {"$set": {"last_status": "owner_missing", "last_run_at": iso(now)}},
            )
            return {"schedule_id": s["id"], "status": "owner_missing"}

        profile = await db.user_oracle_profile.find_one({"user_id": owner["id"]}) or {}
        o_user = profile.get("oracle_username") or oracle_user
        o_pass = dec_secret(profile.get("oracle_password", "")) or oracle_pass
        o_base = profile.get("oracle_base_url") or oracle_base
        status = "unconfigured"
        if o_base and o_user:
            cfg = await _resolve_agent_cfg(s["tenant_id"], saved["agent_key"])
            if cfg:
                result = await _execute_with_payload(
                    saved["agent_key"], cfg, saved["prompt"], saved["parsed_payload"],
                    owner, o_user, o_pass, s["tenant_id"], o_base=o_base, source=f"schedule:{s['id']}",
                )
                status = result.get("status", "unknown")
                await db.erp_saved_queries.update_one(
                    {"id": s["saved_query_id"], "tenant_id": s["tenant_id"]},
                    {"$set": {"last_run_at": iso(now)}, "$inc": {"run_count": 1}},
                )
            else:
                status = "unknown_agent"

        nxt = _next_run(s["cadence"], s.get("day_of_week", 0),
                        s.get("day_of_month", 1), s.get("hour_utc", 8), from_dt=now)
        await db.erp_schedules.update_one(
            {"id": s["id"]},
            {
                "$set": {"last_run_at": iso(now), "last_status": status, "next_run_at": iso(nxt)},
                "$inc": {"run_count": 1},
            },
        )
        return {"schedule_id": s["id"], "status": status, "next_run_at": iso(nxt)}

    async def _run_due_schedules_impl() -> dict:
        """Find every enabled schedule whose ``next_run_at`` is in the past and replay it."""
        now = datetime.now(timezone.utc)
        cutoff = iso(now)
        due = await db.erp_schedules.find(
            {"enabled": True, "next_run_at": {"$lte": cutoff}},
            {"_id": 0},
        ).limit(50).to_list(50)
        ran = [await _run_one_schedule(s, now) for s in due]
        return {"scanned_at": iso(now), "due_count": len(due), "ran": ran}

    @api.post("/erp-agents/schedules/run-due")
    async def run_due_schedules(_: dict = Depends(get_current_user)):
        """HTTP-callable trigger for the same tick the background task runs every 60s."""
        return await _run_due_schedules_impl()

    @api.post("/erp-agents/schedules/{sid}/run-now")
    async def run_schedule_now(sid: str, user: dict = Depends(get_current_user)):
        """Replay one specific schedule immediately, regardless of ``next_run_at``.

        Tenant-scoped: 404 if the schedule isn't owned by the caller's tenant.
        """
        s = await db.erp_schedules.find_one(
            {"id": sid, "tenant_id": _tenant_id(user)}, {"_id": 0},
        )
        if not s:
            raise HTTPException(404, "Schedule not found")
        return await _run_one_schedule(s, datetime.now(timezone.utc))

    return _run_due_schedules_impl


"""Corporate Treasury Management API.

Modules:
- Auth (JWT)
- Currencies, FX Rates (manual + Bloomberg stub)
- Bank Accounts
- Fixed Deposits
- Loans
- Transactions (Ledger)
- Currency Exchange (FX deals)
- MTM Revaluation
- Bank Statement (CSV upload + Lean Tech API stub)
- Reconciliation (auto-match + manual)
"""
from dotenv import load_dotenv
from pathlib import Path
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import os
import io
import csv
import uuid
import secrets
import asyncio
import hashlib
import base64
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal

import jwt
import bcrypt
import httpx
from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr

from erp_agents_catalog import default_menus_for_role
from email_helper import send_email

# ---------- Config ----------
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALGO = "HS256"
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@digitrans.partners")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")
FX_API_KEY = os.environ.get("FX_API_KEY", "")
LEAN_APP_TOKEN = os.environ.get("LEAN_APP_TOKEN", "")
LEAN_CUSTOMER_ID = os.environ.get("LEAN_CUSTOMER_ID", "")

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

app = FastAPI(title="Corporate Treasury API")
api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("treasury")

# ---------- Helpers ----------
def now_utc():
    return datetime.now(timezone.utc)

def iso(dt: datetime) -> str:
    return dt.isoformat()

def new_id() -> str:
    return str(uuid.uuid4())

def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False

def create_token(user_id: str, email: str, ttl_minutes: int = 60 * 24) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "exp": now_utc() + timedelta(minutes=ttl_minutes),
        "iat": now_utc(),
        "type": "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


# Cookie defaults for the access token. We deliberately keep these centralised
# so every set / delete site uses identical attributes (otherwise some browsers
# refuse to delete the cookie). `secure=True` is safe because both preview and
# production are served over HTTPS — local pytest hits the same HTTPS URL.
ACCESS_COOKIE_KWARGS = dict(
    httponly=True,
    samesite="lax",
    secure=True,
    max_age=86400,
    path="/",
)

async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
    if not user:
        raise HTTPException(401, "User not found")
    return user

# ---------- Models ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    name: str
    company: Optional[str] = None

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str

class ForgotPasswordIn(BaseModel):
    email: EmailStr

class ResetPasswordIn(BaseModel):
    token: str
    new_password: str

# ---------- Auth Endpoints ----------
@api.post("/auth/register")
async def register(body: RegisterIn, response: Response):
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "Email already registered")
    user = {
        "id": new_id(),
        "email": email,
        "name": body.name,
        "company": body.company or "",
        "role": "user",
        "allowed_menus": default_menus_for_role("user"),
        "password_hash": hash_password(body.password),
        "created_at": iso(now_utc()),
    }
    await db.users.insert_one(user)
    token = create_token(user["id"], email)
    response.set_cookie("access_token", token, **ACCESS_COOKIE_KWARGS)
    user.pop("password_hash")
    user.pop("_id", None)
    return {"user": user, "token": token}

@api.post("/auth/login")
async def login(body: LoginIn, response: Response):
    email = body.email.lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Invalid credentials")
    token = create_token(user["id"], email)
    response.set_cookie("access_token", token, **ACCESS_COOKIE_KWARGS)
    user.pop("password_hash", None)
    user.pop("_id", None)
    return {"user": user, "token": token}

@api.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}

@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user

@api.post("/auth/change-password")
async def change_password(body: ChangePasswordIn, user: dict = Depends(get_current_user)):
    full = await db.users.find_one({"id": user["id"]})
    if not full or not verify_password(body.current_password, full["password_hash"]):
        raise HTTPException(401, "Current password is incorrect")
    if len(body.new_password) < 6:
        raise HTTPException(400, "New password must be at least 6 characters")
    await db.users.update_one({"id": user["id"]}, {"$set": {"password_hash": hash_password(body.new_password)}})
    return {"ok": True}

@api.post("/auth/forgot-password")
async def forgot_password(body: ForgotPasswordIn):
    email = body.email.lower()
    user = await db.users.find_one({"email": email})
    # Always return the same generic response so callers can't enumerate emails.
    if user:
        token = secrets.token_urlsafe(32)
        await db.password_reset_tokens.insert_one({
            "token": token,
            "user_id": user["id"],
            "email": email,
            "expires_at": iso(now_utc() + timedelta(hours=1)),
            "used": False,
            "created_at": iso(now_utc()),
        })
        link = f"{FRONTEND_URL}/reset-password?token={token}"
        html = (f"<p>We received a request to reset your Vakuai password.</p>"
                f'<p><a href="{link}">Click here to reset your password</a> — this link expires in 1 hour.</p>'
                f"<p>If you didn't request this, you can ignore this email.</p>")
        asyncio.get_event_loop().run_in_executor(
            None, lambda: send_email(email, "[Vakuai] Reset your password", html))
    return {"ok": True, "message": "If that email exists, a reset link has been sent."}

@api.post("/auth/reset-password")
async def reset_password(body: ResetPasswordIn):
    if len(body.new_password) < 6:
        raise HTTPException(400, "New password must be at least 6 characters")
    rec = await db.password_reset_tokens.find_one({"token": body.token})
    if not rec or rec.get("used") or rec["expires_at"] < iso(now_utc()):
        raise HTTPException(400, "This reset link is invalid or has expired")
    await db.users.update_one({"id": rec["user_id"]}, {"$set": {"password_hash": hash_password(body.new_password)}})
    await db.password_reset_tokens.update_one({"token": body.token}, {"$set": {"used": True}})
    return {"ok": True}

# ---------- Currencies ----------
DEFAULT_CURRENCIES = [
    {"code": "USD", "name": "US Dollar", "symbol": "$"},
    {"code": "EUR", "name": "Euro", "symbol": "€"},
    {"code": "GBP", "name": "British Pound", "symbol": "£"},
    {"code": "AED", "name": "UAE Dirham", "symbol": "د.إ"},
    {"code": "INR", "name": "Indian Rupee", "symbol": "₹"},
    {"code": "JPY", "name": "Japanese Yen", "symbol": "¥"},
    {"code": "CHF", "name": "Swiss Franc", "symbol": "CHF"},
    {"code": "SGD", "name": "Singapore Dollar", "symbol": "S$"},
]

# ---------- FX Rates ----------
async def get_latest_rate(base: str, quote: str) -> Optional[float]:
    if base == quote:
        return 1.0
    doc = await db.fx_rates.find_one({"base": base, "quote": quote}, sort=[("as_of", -1)])
    if doc:
        return doc["rate"]
    # try inverse
    inv = await db.fx_rates.find_one({"base": quote, "quote": base}, sort=[("as_of", -1)])
    if inv and inv["rate"]:
        return 1.0 / inv["rate"]
    return None

# ---------- Bank Accounts ----------
async def collect_active_collateral():
    """Return active (non-expired) cash-collateral entries from BGs and LCs.
    Each entry: {instrument, reference, account_id, currency, amount}."""
    today = now_utc().date().isoformat()
    out = []
    for coll, label in ((db.bank_guarantees, "BG"), (db.letters_of_credit, "LC")):
        docs = await coll.find({"collateral_account_id": {"$nin": [None, ""]}}, {"_id": 0}).to_list(5000)
        for d in docs:
            amt = d.get("collateral_amount") or 0
            if amt <= 0:
                continue
            if d.get("expiry_date") and d["expiry_date"] < today:
                continue  # expired — collateral released
            out.append({
                "instrument": label, "reference": d.get("reference", ""),
                "account_id": d["collateral_account_id"], "currency": d["currency"], "amount": amt,
            })
    return out

# ---------- Transactions ----------
def initial_status(user: Optional[dict]) -> str:
    """Maker creates pending records; admin/checker creates approved."""
    if not user:
        return "approved"
    return "pending" if user.get("role") == "maker" else "approved"

async def post_transaction(payload: dict, user: Optional[dict] = None) -> dict:
    doc = {
        "id": new_id(),
        "created_at": iso(now_utc()),
        "reconciled": False,
        "direction_sign": payload.pop("direction_sign", 0),
        "status": payload.pop("status", initial_status(user)),
        "created_by": (user or {}).get("email"),
        **payload,
    }
    await db.transactions.insert_one(doc)
    doc.pop("_id", None)
    return doc

# ---------- Fixed Deposits ----------
async def compute_accrued_interest(start: str, principal: float, rate_pct: float, as_of: Optional[str] = None) -> float:
    end = as_of or iso(now_utc())[:10]
    end_d = datetime.fromisoformat(end).date()
    start_d = datetime.fromisoformat(start).date()
    days = max(0, (end_d - start_d).days)
    return round(principal * (rate_pct / 100.0) * (days / 365.0), 2)

# ---------- Startup ----------
@app.on_event("startup")
async def startup():
    # Run DB initialization in the background so the server becomes ready
    # immediately. This prevents slow/failed Atlas operations from blocking
    # the readiness probe and causing a deploy crash-loop.
    asyncio.create_task(_init_db())

async def _init_db():
    # Indexes — each guarded so an Atlas conflict/duplicate-key never crashes boot.
    index_specs = [
        (db.users, "email", {"unique": True}),
        (db.currencies, "code", {"unique": True}),
        (db.fx_rates, [("base", 1), ("quote", 1), ("as_of", -1)], {}),
        (db.transactions, "value_date", {}),
        (db.transactions, "instrument_id", {}),
        (db.bank_lines, "bank_account_id", {}),
        (db.erp_records, [("tenant_id", 1), ("agent_key", 1), ("created_at", -1)], {}),
        (db.erp_records, "id", {"unique": True}),
        (db.erp_saved_queries, [("tenant_id", 1), ("agent_key", 1), ("created_at", -1)], {}),
        (db.erp_saved_queries, "id", {"unique": True}),
        (db.erp_schedules, [("enabled", 1), ("next_run_at", 1)], {}),
        (db.erp_schedules, [("tenant_id", 1), ("saved_query_id", 1)], {}),
        (db.erp_schedules, "id", {"unique": True}),
        (db.password_reset_tokens, "token", {"unique": True}),
    ]
    for coll, keys, opts in index_specs:
        try:
            await coll.create_index(keys, **opts)
        except Exception as e:
            log.warning("Index creation skipped for %s: %s", keys, e)

    # Seed admin
    try:
        admin = await db.users.find_one({"email": ADMIN_EMAIL})
        if not admin:
            await db.users.insert_one({
                "id": new_id(),
                "email": ADMIN_EMAIL,
                "name": "Vakuai Admin",
                "company": "Vakuai",
                "role": "admin",
                "allowed_menus": default_menus_for_role("admin"),
                "password_hash": hash_password(ADMIN_PASSWORD),
                "created_at": iso(now_utc()),
            })
            log.info("Seeded admin: %s", ADMIN_EMAIL)
    except Exception as e:
        log.warning("Admin seed skipped: %s", e)

    # Seed product_admin (tenant-level master who configures the ERP agent catalog)
    try:
        product_email = os.environ.get("PRODUCT_ADMIN_EMAIL", "product@digitrans.partners")
        product_password = os.environ.get("PRODUCT_ADMIN_PASSWORD", "product123")
        existing = await db.users.find_one({"email": product_email})
        if not existing:
            await db.users.insert_one({
                "id": new_id(),
                "email": product_email,
                "name": "Vakuai Product Admin",
                "company": "Vakuai",
                "role": "product_admin",
                "allowed_menus": default_menus_for_role("product_admin"),
                "password_hash": hash_password(product_password),
                "created_at": iso(now_utc()),
            })
            log.info("Seeded product_admin: %s", product_email)
    except Exception as e:
        log.warning("Product admin seed skipped: %s", e)

    # Backfill allowed_menus for legacy users that pre-date this feature.
    try:
        async for u in db.users.find({"allowed_menus": {"$exists": False}}, {"id": 1, "role": 1}):
            role = u.get("role", "user")
            menus = default_menus_for_role(role)
            await db.users.update_one({"id": u["id"]}, {"$set": {"allowed_menus": menus}})
    except Exception as e:
        log.warning("allowed_menus backfill skipped: %s", e)

    # Backfill new menu keys ($addToSet is idempotent).
    try:
        await db.users.update_many(
            {"role": "product_admin"},
            {"$addToSet": {"allowed_menus": "vakuai_db"}},
        )
        await db.users.update_many(
            {"allowed_menus": {"$exists": True}},
            {"$addToSet": {"allowed_menus": "p2p_compliance"}},
        )
        await db.users.update_many(
            {"allowed_menus": {"$exists": True}},
            {"$addToSet": {"allowed_menus": "epm"}},
        )
        await db.users.update_many(
            {"allowed_menus": {"$exists": True}},
            {"$addToSet": {"allowed_menus": "epbcs"}},
        )
        await db.users.update_many(
            {"allowed_menus": {"$exists": True}},
            {"$addToSet": {"allowed_menus": "reporting_agent"}},
        )
        await db.users.update_many(
            {"allowed_menus": {"$exists": True}},
            {"$addToSet": {"allowed_menus": "commodity"}},
        )
        await db.users.update_many(
            {"allowed_menus": {"$exists": True}},
            {"$addToSet": {"allowed_menus": "consolidation"}},
        )
    except Exception as e:
        log.warning("Menu key backfill skipped: %s", e)

    # Materialize one Mongo collection per ERP agent + Telecom dashboard.
    try:
        from seed_collections import seed_vakuai_collections
        from routes.erp_agents import AGENT_MAP
        result = await seed_vakuai_collections(db, AGENT_MAP, iso, now_utc)
        if result["created"]:
            log.info("Seeded %d Vakuai-native collections: %s",
                     len(result["created"]), ", ".join(result["created"][:5]) + ("…" if len(result["created"]) > 5 else ""))
    except Exception as e:
        log.warning("Vakuai-native collection seed skipped: %s", e)

    # Seed currencies
    try:
        for c in DEFAULT_CURRENCIES:
            await db.currencies.update_one({"code": c["code"]}, {"$setOnInsert": c}, upsert=True)
    except Exception as e:
        log.warning("Currency seed skipped: %s", e)

    # Seed a few FX rates if none
    try:
        if await db.fx_rates.count_documents({}) == 0:
            seeds = [
                ("EUR", "USD", 1.08), ("USD", "EUR", 0.926),
                ("GBP", "USD", 1.27), ("USD", "GBP", 0.787),
                ("USD", "INR", 83.2), ("INR", "USD", 0.012),
                ("USD", "AED", 3.67), ("AED", "USD", 0.272),
                ("USD", "JPY", 149.5), ("JPY", "USD", 0.0067),
                ("EUR", "GBP", 0.851), ("GBP", "EUR", 1.175),
                ("USD", "CHF", 0.88), ("CHF", "USD", 1.136),
                ("USD", "SGD", 1.34), ("SGD", "USD", 0.746),
            ]
            for base, quote, rate in seeds:
                await db.fx_rates.insert_one({
                    "id": new_id(), "base": base, "quote": quote, "rate": rate,
                    "source": "manual", "as_of": iso(now_utc()),
                })
    except Exception as e:
        log.warning("FX seed skipped: %s", e)

@app.on_event("shutdown")
async def shutdown():
    client.close()

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@api.get("/")
async def root():
    return {"service": "Corporate Treasury API", "status": "ok"}

@api.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/health")
async def health_root():
    return {"status": "ok"}


@app.on_event("startup")
async def _start_erp_scheduler():
    """Spawn the ERP-agents scheduler background task (60s tick).

    Safe with hot reload: the task is bound to the FastAPI app instance so it dies
    on reload and is recreated on the next startup. No-op if erp_agents didn't load.
    """
    import asyncio
    if not _erp_tick_fn:
        log.warning("ERP scheduler not started (erp_agents module didn't load)")
        return

    async def _loop():
        # Initial small delay so startup completes cleanly before the first tick
        await asyncio.sleep(15)
        # The EPM module exposes its own monitor tick on the imported register
        # function — pick it up lazily so an import-order swap won't crash us.
        try:
            from routes import epm as _epm_module
            epm_tick = getattr(_epm_module.register, "tb_monitor_tick", None)
        except Exception:  # noqa: BLE001
            epm_tick = None
        while True:
            try:
                await _erp_tick_fn()
            except Exception as e:
                log.error("ERP scheduler tick failed: %s", e)
            if epm_tick is not None:
                try:
                    await epm_tick()
                except Exception as e:  # noqa: BLE001
                    log.error("EPM monitor tick failed: %s", e)
            await asyncio.sleep(60)

    asyncio.create_task(_loop())
    log.info("ERP scheduler started (60s tick)")


@app.on_event("startup")
async def _start_epbcs_sla_scheduler():
    """EPBCS approval SLA reminder/escalation emails — ticks every 5 minutes."""
    import asyncio
    if not _epbcs_tick_fn:
        log.warning("EPBCS SLA scheduler not started (epbcs module didn't load)")
        return

    async def _loop():
        await asyncio.sleep(30)
        while True:
            try:
                await _epbcs_tick_fn()
            except Exception as e:
                log.error("EPBCS SLA tick failed: %s", e)
            await asyncio.sleep(300)

    asyncio.create_task(_loop())
    log.info("EPBCS SLA scheduler started (5min tick)")


@api.get("/health/modules")
async def health_modules():
    """Lightweight introspection: list which route modules loaded successfully."""
    return {
        "status": "ok",
        "modules": sorted([m for m in LOADED_MODULES]),
        "count": len(LOADED_MODULES),
        "server_lines": "see /app/backend/server.py",
    }

# Register modular routes
from routes.alm import register as register_alm  # noqa: E402
from routes.erp_agents import register as register_erp_agents  # noqa: E402
from routes.mtm import register as register_mtm  # noqa: E402
from routes.dashboard import register as register_dashboard  # noqa: E402
from routes.leads import register as register_leads  # noqa: E402
from routes.users_approvals import register as register_users_approvals  # noqa: E402
from routes.trade_finance import register as register_trade_finance  # noqa: E402
from routes.currencies_fx import register as register_currencies_fx  # noqa: E402
from routes.treasury import register as register_treasury  # noqa: E402
from routes.statements import register as register_statements  # noqa: E402
from routes.telecom import register as register_telecom  # noqa: E402
from routes.vakuai_db import register_vakuai_db_routes  # noqa: E402
from routes.marketing import register_marketing_routes  # noqa: E402
from routes.p2p_compliance import register as register_p2p  # noqa: E402
from routes.epm import register as register_epm  # noqa: E402
from routes.epbcs import register as register_epbcs  # noqa: E402
from routes.fin_reports import register as register_fin_reports  # noqa: E402
from routes.fin_analyzer import register as register_fin_analyzer  # noqa: E402
from routes.reporting_agent import register as register_reporting  # noqa: E402
from routes.consolidation import register as register_consolidation  # noqa: E402

LOADED_MODULES: set[str] = set()
_erp_tick_fn = None  # populated by erp_agents.register, used by the scheduler background task

def _safe_register(name: str, fn, *args, **kwargs):
    try:
        ret = fn(*args, **kwargs)
        LOADED_MODULES.add(name)
        return ret
    except Exception as e:
        log.error("Route module %s failed to load: %s", name, e)
        return None

_safe_register("alm", register_alm, api, db, get_current_user)
_safe_register("vakuai_db", register_vakuai_db_routes, api, db, get_current_user)
_safe_register("marketing", register_marketing_routes, api)
_safe_register("p2p", register_p2p, api, db, get_current_user,
               jwt_secret=JWT_SECRET,
               oracle_base=os.environ.get("ORACLE_FUSION_BASE_URL", ""),
               oracle_user=os.environ.get("ORACLE_FUSION_USERNAME", ""),
               oracle_pass=os.environ.get("ORACLE_FUSION_PASSWORD", ""))
_safe_register("epm", register_epm, api, db, get_current_user, new_id=new_id,
               jwt_secret=JWT_SECRET,
               oracle_base=os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/"),
               oracle_user=os.environ.get("ORACLE_FUSION_USERNAME", ""),
               oracle_pass=os.environ.get("ORACLE_FUSION_PASSWORD", ""))
_epbcs_tick_fn = _safe_register("epbcs", register_epbcs, api, db, get_current_user, new_id=new_id,
               emergent_key=os.environ.get("EMERGENT_LLM_KEY", ""))
_safe_register("fin_reports", register_fin_reports, api, db, get_current_user, new_id=new_id)
_safe_register("fin_analyzer", register_fin_analyzer, api, db, get_current_user, new_id=new_id,
               jwt_secret=JWT_SECRET,
               emergent_key=os.environ.get("EMERGENT_LLM_KEY", ""),
               oracle_base=os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/"),
               oracle_user=os.environ.get("ORACLE_FUSION_USERNAME", ""),
               oracle_pass=os.environ.get("ORACLE_FUSION_PASSWORD", ""))
_safe_register("consolidation", register_consolidation, api, db, get_current_user, new_id=new_id)
from routes import commodity as register_cam_mod  # noqa: E402
_safe_register("cam", register_cam_mod.register, api, db, get_current_user, new_id=new_id,
               emergent_key=os.environ.get("EMERGENT_LLM_KEY", ""))
_safe_register("reporting", register_reporting, api, db, get_current_user,
               jwt_secret=JWT_SECRET,
               oracle_base=os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/"),
               oracle_user=os.environ.get("ORACLE_FUSION_USERNAME", ""),
               oracle_pass=os.environ.get("ORACLE_FUSION_PASSWORD", ""),
               emergent_key=os.environ.get("EMERGENT_LLM_KEY", ""))
_safe_register("telecom", register_telecom, api, db, get_current_user, iso=iso, now_utc=now_utc)
_erp_tick_fn = _safe_register(
    "erp_agents", register_erp_agents,
    api, db, get_current_user,
    jwt_secret=JWT_SECRET,
    emergent_key=os.environ.get("EMERGENT_LLM_KEY", ""),
    oracle_base=os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/"),
    oracle_user=os.environ.get("ORACLE_FUSION_USERNAME", ""),
    oracle_pass=os.environ.get("ORACLE_FUSION_PASSWORD", ""),
    sendgrid_api_key=os.environ.get("SENDGRID_API_KEY", ""),
    sendgrid_sender=os.environ.get("SENDGRID_SENDER_EMAIL", ""),
    new_id=new_id, iso=iso, now_utc=now_utc,
)
_safe_register(
    "mtm", register_mtm,
    api, db, get_current_user,
    get_latest_rate=get_latest_rate, post_transaction=post_transaction,
    new_id=new_id, iso=iso, now_utc=now_utc,
)
_safe_register(
    "dashboard", register_dashboard,
    api, db, get_current_user,
    get_latest_rate=get_latest_rate,
    compute_accrued_interest=compute_accrued_interest,
    collect_active_collateral=collect_active_collateral,
)
_safe_register("leads", register_leads, api, db, get_current_user, new_id=new_id, iso=iso, now_utc=now_utc)
_safe_register("users_approvals", register_users_approvals, api, db, get_current_user, iso=iso, now_utc=now_utc)
from routes import my_tasks as _my_tasks_mod  # noqa: E402
_safe_register("my_tasks", _my_tasks_mod.register, api, db, get_current_user)
from routes import voice as _voice_mod  # noqa: E402
_safe_register("voice", _voice_mod.register, api, db, get_current_user)
_safe_register("trade_finance", register_trade_finance, api, db, get_current_user, new_id=new_id, iso=iso, now_utc=now_utc)
_safe_register(
    "currencies_fx", register_currencies_fx,
    api, db, get_current_user,
    post_transaction=post_transaction,
    fx_api_key=FX_API_KEY,
    new_id=new_id, iso=iso, now_utc=now_utc,
)
_safe_register(
    "treasury", register_treasury,
    api, db, get_current_user,
    post_transaction=post_transaction,
    compute_accrued_interest=compute_accrued_interest,
    collect_active_collateral=collect_active_collateral,
    get_latest_rate=get_latest_rate,
    new_id=new_id, iso=iso, now_utc=now_utc,
)
_safe_register(
    "statements", register_statements,
    api, db, get_current_user,
    lean_app_token=LEAN_APP_TOKEN,
    lean_customer_id=LEAN_CUSTOMER_ID,
    new_id=new_id, iso=iso, now_utc=now_utc,
)

app.include_router(api)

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

# ---------- Config ----------
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALGO = "HS256"
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@treasury.com")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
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

class CurrencyIn(BaseModel):
    code: str
    name: str
    symbol: Optional[str] = ""

class FxRateIn(BaseModel):
    base: str
    quote: str
    rate: float
    source: Literal["manual", "bloomberg"] = "manual"
    as_of: Optional[str] = None  # ISO

class BankAccountIn(BaseModel):
    name: str
    bank_name: str
    account_number: str
    currency: str
    opening_balance: float = 0.0

class FixedDepositIn(BaseModel):
    counterparty: str
    principal: float
    currency: str
    interest_rate: float  # annual % (e.g., 5.5)
    start_date: str  # ISO date
    maturity_date: str  # ISO date
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""

class LoanIn(BaseModel):
    counterparty: str
    principal: float
    currency: str
    interest_rate: float
    start_date: str
    maturity_date: str
    direction: Literal["borrowed", "lent"] = "borrowed"
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""

class TransactionIn(BaseModel):
    txn_type: Literal[
        "principal_disbursement", "principal_repayment",
        "interest_accrual", "interest_payment",
        "fx_deal", "mtm_revaluation",
        "bank_credit", "bank_debit"
    ]
    amount: float
    currency: str
    value_date: str
    reference: Optional[str] = ""
    description: Optional[str] = ""
    instrument_type: Optional[Literal["fd", "loan", "fx", "bank", "other"]] = "other"
    instrument_id: Optional[str] = None
    bank_account_id: Optional[str] = None
    counter_currency: Optional[str] = None
    counter_amount: Optional[float] = None
    fx_rate: Optional[float] = None

class FxDealIn(BaseModel):
    deal_date: str
    buy_currency: str
    buy_amount: float
    sell_currency: str
    sell_amount: float
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""

class ReconcileMatchIn(BaseModel):
    bank_line_id: str
    transaction_id: str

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
        "password_hash": hash_password(body.password),
        "created_at": iso(now_utc()),
    }
    await db.users.insert_one(user)
    token = create_token(user["id"], email)
    response.set_cookie("access_token", token, httponly=True, samesite="lax", max_age=86400, path="/")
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
    response.set_cookie("access_token", token, httponly=True, samesite="lax", max_age=86400, path="/")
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

@api.get("/currencies")
async def list_currencies(_: dict = Depends(get_current_user)):
    rows = await db.currencies.find({}, {"_id": 0}).to_list(500)
    return rows

@api.post("/currencies")
async def add_currency(body: CurrencyIn, _: dict = Depends(get_current_user)):
    code = body.code.upper()
    existing = await db.currencies.find_one({"code": code})
    if existing:
        raise HTTPException(400, "Currency exists")
    doc = {"code": code, "name": body.name, "symbol": body.symbol or ""}
    await db.currencies.insert_one(doc)
    doc.pop("_id", None)
    return doc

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

@api.get("/fx-rates")
async def list_fx_rates(_: dict = Depends(get_current_user)):
    rows = await db.fx_rates.find({}, {"_id": 0}).sort("as_of", -1).to_list(500)
    return rows

@api.post("/fx-rates")
async def upsert_fx_rate(body: FxRateIn, _: dict = Depends(get_current_user)):
    doc = {
        "id": new_id(),
        "base": body.base.upper(),
        "quote": body.quote.upper(),
        "rate": float(body.rate),
        "source": body.source,
        "as_of": body.as_of or iso(now_utc()),
    }
    await db.fx_rates.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api.post("/fx-rates/sync-bloomberg")
async def sync_bloomberg(_: dict = Depends(get_current_user)):
    """Sync FX rates from Bloomberg API.

    NOTE: Bloomberg's enterprise APIs (BLPAPI / SAPI) require an enterprise
    license and a Bloomberg Terminal/server. Without configured BLOOMBERG/FX_API_KEY,
    this endpoint returns a clear unconfigured response. When credentials are
    provided, the integration should call the Bloomberg endpoint and upsert rates.
    """
    if not FX_API_KEY:
        return {
            "synced": 0,
            "status": "unconfigured",
            "message": "Bloomberg API key not configured. Set FX_API_KEY in backend/.env. Until then, add FX rates manually.",
        }
    # If a key is configured, attempt a placeholder external call.
    return {"synced": 0, "status": "stub", "message": "Bloomberg integration scaffolded; awaiting enterprise SDK setup."}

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

@api.get("/bank-accounts")
async def list_bank_accounts(_: dict = Depends(get_current_user)):
    rows = await db.bank_accounts.find({}, {"_id": 0}).to_list(500)
    collateral = await collect_active_collateral()
    # Batch-fetch all transactions for all accounts in one query, then group.
    account_ids = [r["id"] for r in rows]
    all_txns = await db.transactions.find(
        {"bank_account_id": {"$in": account_ids}}, {"_id": 0}
    ).to_list(100000)
    txns_by_account = {}
    for t in all_txns:
        txns_by_account.setdefault(t["bank_account_id"], []).append(t)

    for r in rows:
        bal = r.get("opening_balance", 0.0)
        for t in txns_by_account.get(r["id"], []):
            if t["txn_type"] in ("bank_credit", "principal_repayment", "interest_payment"):
                bal += t["amount"] if t.get("direction", "in") == "in" else 0
            bal += t.get("direction_sign", 0)
        r["current_balance"] = round(bal, 2)
        # locked collateral on this account (converted to the account currency)
        locked = 0.0
        for c in collateral:
            if c["account_id"] != r["id"]:
                continue
            if c["currency"] == r["currency"]:
                locked += c["amount"]
            else:
                rate = await get_latest_rate(c["currency"], r["currency"])
                if rate is not None:
                    locked += c["amount"] * rate
        r["locked_collateral"] = round(locked, 2)
        r["available_balance"] = round(r["current_balance"] - locked, 2)
    return rows

@api.post("/bank-accounts")
async def create_bank_account(body: BankAccountIn, _: dict = Depends(get_current_user)):
    doc = {
        "id": new_id(),
        "name": body.name,
        "bank_name": body.bank_name,
        "account_number": body.account_number,
        "currency": body.currency.upper(),
        "opening_balance": float(body.opening_balance),
        "created_at": iso(now_utc()),
    }
    await db.bank_accounts.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api.delete("/bank-accounts/{aid}")
async def delete_bank_account(aid: str, _: dict = Depends(get_current_user)):
    res = await db.bank_accounts.delete_one({"id": aid})
    if not res.deleted_count:
        raise HTTPException(404, "Not found")
    return {"ok": True}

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

@api.get("/transactions")
async def list_transactions(
    instrument_type: Optional[str] = None,
    instrument_id: Optional[str] = None,
    bank_account_id: Optional[str] = None,
    _: dict = Depends(get_current_user),
):
    q = {"status": {"$ne": "rejected"}}
    if instrument_type:
        q["instrument_type"] = instrument_type
    if instrument_id:
        q["instrument_id"] = instrument_id
    if bank_account_id:
        q["bank_account_id"] = bank_account_id
    rows = await db.transactions.find(q, {"_id": 0}).sort("value_date", -1).to_list(5000)
    return rows

@api.post("/transactions")
async def create_transaction(body: TransactionIn, user: dict = Depends(get_current_user)):
    p = body.model_dump()
    # determine direction sign for bank balance
    sign_map = {
        "principal_disbursement": -1,
        "principal_repayment": 1,
        "interest_accrual": 0,
        "interest_payment": 1,
        "fx_deal": 0,
        "mtm_revaluation": 0,
        "bank_credit": 1,
        "bank_debit": -1,
    }
    p["direction_sign"] = sign_map.get(p["txn_type"], 0) * float(p["amount"])
    return await post_transaction(p, user)

# ---------- Fixed Deposits ----------
def days_between(a: str, b: str) -> int:
    return max(0, (datetime.fromisoformat(b).date() - datetime.fromisoformat(a).date()).days)

async def compute_accrued_interest(start: str, principal: float, rate_pct: float, as_of: Optional[str] = None) -> float:
    end = as_of or iso(now_utc())[:10]
    end_d = datetime.fromisoformat(end).date()
    start_d = datetime.fromisoformat(start).date()
    days = max(0, (end_d - start_d).days)
    return round(principal * (rate_pct / 100.0) * (days / 365.0), 2)

@api.get("/fixed-deposits")
async def list_fds(_: dict = Depends(get_current_user)):
    rows = await db.fixed_deposits.find({}, {"_id": 0}).to_list(1000)
    for r in rows:
        r["accrued_interest"] = await compute_accrued_interest(r["start_date"], r["principal"], r["interest_rate"])
        r["status"] = "matured" if datetime.fromisoformat(r["maturity_date"]).date() <= now_utc().date() else "active"
    return rows

@api.post("/fixed-deposits")
async def create_fd(body: FixedDepositIn, user: dict = Depends(get_current_user)):
    doc = {"id": new_id(), "created_at": iso(now_utc()), "matured_settled": False, **body.model_dump()}
    await db.fixed_deposits.insert_one(doc)
    # Auto-post principal disbursement transaction
    await post_transaction({
        "txn_type": "principal_disbursement",
        "amount": float(body.principal),
        "currency": body.currency.upper(),
        "value_date": body.start_date,
        "reference": f"FD-{doc['id'][:8]}",
        "description": f"FD principal placed with {body.counterparty}",
        "instrument_type": "fd",
        "instrument_id": doc["id"],
        "bank_account_id": body.bank_account_id,
        "direction_sign": -float(body.principal),
    }, user)
    doc.pop("_id", None)
    return doc

@api.post("/fixed-deposits/{fid}/accrue")
async def accrue_fd(fid: str, _: dict = Depends(get_current_user)):
    fd = await db.fixed_deposits.find_one({"id": fid}, {"_id": 0})
    if not fd:
        raise HTTPException(404, "FD not found")
    accrued_total = await compute_accrued_interest(fd["start_date"], fd["principal"], fd["interest_rate"])
    # Already posted accruals
    posted = await db.transactions.find({"instrument_id": fid, "txn_type": "interest_accrual"}).to_list(1000)
    already = sum(t["amount"] for t in posted)
    delta = round(accrued_total - already, 2)
    if abs(delta) < 0.005:
        return {"posted": 0, "accrued_total": accrued_total}
    txn = await post_transaction({
        "txn_type": "interest_accrual",
        "amount": delta,
        "currency": fd["currency"],
        "value_date": iso(now_utc())[:10],
        "reference": f"FD-{fid[:8]}-ACC",
        "description": "Interest accrual",
        "instrument_type": "fd",
        "instrument_id": fid,
        "direction_sign": 0,
    })
    return {"posted": delta, "accrued_total": accrued_total, "transaction": txn}

@api.delete("/fixed-deposits/{fid}")
async def delete_fd(fid: str, _: dict = Depends(get_current_user)):
    res = await db.fixed_deposits.delete_one({"id": fid})
    await db.transactions.delete_many({"instrument_type": "fd", "instrument_id": fid})
    if not res.deleted_count:
        raise HTTPException(404, "Not found")
    return {"ok": True}

# ---------- Loans ----------
@api.get("/loans")
async def list_loans(_: dict = Depends(get_current_user)):
    rows = await db.loans.find({}, {"_id": 0}).to_list(1000)
    # Batch-fetch all principal repayments for all loans in one query.
    loan_ids = [r["id"] for r in rows]
    all_repays = await db.transactions.find(
        {"instrument_id": {"$in": loan_ids}, "txn_type": "principal_repayment"}, {"_id": 0}
    ).to_list(50000)
    repaid_by_loan = {}
    for t in all_repays:
        repaid_by_loan[t["instrument_id"]] = repaid_by_loan.get(t["instrument_id"], 0.0) + t["amount"]

    for r in rows:
        r["accrued_interest"] = await compute_accrued_interest(r["start_date"], r["principal"], r["interest_rate"])
        r["outstanding"] = round(r["principal"] - repaid_by_loan.get(r["id"], 0.0), 2)
        r["status"] = "closed" if r["outstanding"] <= 0 else (
            "matured" if datetime.fromisoformat(r["maturity_date"]).date() <= now_utc().date() else "active"
        )
    return rows

@api.post("/loans")
async def create_loan(body: LoanIn, user: dict = Depends(get_current_user)):
    doc = {"id": new_id(), "created_at": iso(now_utc()), "matured_settled": False, **body.model_dump()}
    await db.loans.insert_one(doc)
    sign = 1 if body.direction == "borrowed" else -1
    await post_transaction({
        "txn_type": "principal_disbursement",
        "amount": float(body.principal),
        "currency": body.currency.upper(),
        "value_date": body.start_date,
        "reference": f"LN-{doc['id'][:8]}",
        "description": f"Loan {body.direction} with {body.counterparty}",
        "instrument_type": "loan",
        "instrument_id": doc["id"],
        "bank_account_id": body.bank_account_id,
        "direction_sign": sign * float(body.principal),
    }, user)
    doc.pop("_id", None)
    return doc

@api.post("/loans/{lid}/accrue")
async def accrue_loan(lid: str, _: dict = Depends(get_current_user)):
    ln = await db.loans.find_one({"id": lid}, {"_id": 0})
    if not ln:
        raise HTTPException(404, "Loan not found")
    accrued_total = await compute_accrued_interest(ln["start_date"], ln["principal"], ln["interest_rate"])
    posted = await db.transactions.find({"instrument_id": lid, "txn_type": "interest_accrual"}).to_list(1000)
    already = sum(t["amount"] for t in posted)
    delta = round(accrued_total - already, 2)
    if abs(delta) < 0.005:
        return {"posted": 0, "accrued_total": accrued_total}
    txn = await post_transaction({
        "txn_type": "interest_accrual",
        "amount": delta,
        "currency": ln["currency"],
        "value_date": iso(now_utc())[:10],
        "reference": f"LN-{lid[:8]}-ACC",
        "description": "Interest accrual",
        "instrument_type": "loan",
        "instrument_id": lid,
        "direction_sign": 0,
    })
    return {"posted": delta, "accrued_total": accrued_total, "transaction": txn}

@api.delete("/loans/{lid}")
async def delete_loan(lid: str, _: dict = Depends(get_current_user)):
    res = await db.loans.delete_one({"id": lid})
    await db.transactions.delete_many({"instrument_type": "loan", "instrument_id": lid})
    if not res.deleted_count:
        raise HTTPException(404, "Not found")
    return {"ok": True}

# ---------- FX Deals ----------
@api.post("/fx-deals")
async def create_fx_deal(body: FxDealIn, user: dict = Depends(get_current_user)):
    rate = body.sell_amount / body.buy_amount if body.buy_amount else 0
    deal = {
        "id": new_id(),
        "deal_date": body.deal_date,
        "buy_currency": body.buy_currency.upper(),
        "buy_amount": float(body.buy_amount),
        "sell_currency": body.sell_currency.upper(),
        "sell_amount": float(body.sell_amount),
        "rate": rate,
        "bank_account_id": body.bank_account_id,
        "notes": body.notes or "",
        "created_at": iso(now_utc()),
    }
    await db.fx_deals.insert_one(deal)
    await post_transaction({
        "txn_type": "fx_deal",
        "amount": body.buy_amount,
        "currency": body.buy_currency.upper(),
        "counter_currency": body.sell_currency.upper(),
        "counter_amount": body.sell_amount,
        "fx_rate": rate,
        "value_date": body.deal_date,
        "reference": f"FX-{deal['id'][:8]}",
        "description": f"FX: Buy {body.buy_amount} {body.buy_currency} / Sell {body.sell_amount} {body.sell_currency}",
        "instrument_type": "fx",
        "instrument_id": deal["id"],
        "bank_account_id": body.bank_account_id,
        "direction_sign": 0,
    }, user)
    deal.pop("_id", None)
    return deal

@api.get("/fx-deals")
async def list_fx_deals(_: dict = Depends(get_current_user)):
    return await db.fx_deals.find({}, {"_id": 0}).sort("deal_date", -1).to_list(2000)

# ---------- Marketing leads (public: Book a Demo) ----------
class LeadIn(BaseModel):
    name: str
    email: EmailStr
    message: Optional[str] = ""
    source: Optional[str] = "book-a-demo"

@api.post("/leads")
async def create_lead(body: LeadIn):
    doc = {
        "id": new_id(),
        "name": body.name.strip(),
        "email": body.email,
        "message": (body.message or "").strip(),
        "source": body.source or "book-a-demo",
        "status": "new",
        "created_at": iso(now_utc()),
    }
    await db.leads.insert_one(doc)
    return {"ok": True, "message": "Demo requested successfully. Our team will contact you."}

@api.get("/leads")
async def list_leads(user: dict = Depends(get_current_user)):
    rows = await db.leads.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
    return rows


# ---------- MTM Revaluation ----------
@api.post("/revaluation/run")
async def run_revaluation(payload: dict, _: dict = Depends(get_current_user)):
    base_ccy = (payload.get("base_currency") or "USD").upper()
    as_of = payload.get("as_of") or iso(now_utc())[:10]

    # Sum exposures: FD principal + loan outstanding + bank account balances per currency
    exposures: dict[str, float] = {}

    fds = await db.fixed_deposits.find({}, {"_id": 0}).to_list(2000)
    for fd in fds:
        exposures[fd["currency"]] = exposures.get(fd["currency"], 0) + fd["principal"]

    loans = await db.loans.find({}, {"_id": 0}).to_list(2000)
    loan_ids = [ln["id"] for ln in loans]
    all_loan_repays = await db.transactions.find(
        {"instrument_id": {"$in": loan_ids}, "txn_type": "principal_repayment"}, {"_id": 0}
    ).to_list(50000)
    repaid_by_loan = {}
    for t in all_loan_repays:
        repaid_by_loan[t["instrument_id"]] = repaid_by_loan.get(t["instrument_id"], 0.0) + t["amount"]
    for ln in loans:
        sign = 1 if ln.get("direction") == "lent" else -1
        outstanding = ln["principal"] - repaid_by_loan.get(ln["id"], 0.0)
        exposures[ln["currency"]] = exposures.get(ln["currency"], 0) + sign * outstanding

    accts = await db.bank_accounts.find({}, {"_id": 0}).to_list(500)
    acct_ids = [a["id"] for a in accts]
    all_acct_txns = await db.transactions.find(
        {"bank_account_id": {"$in": acct_ids}}, {"_id": 0}
    ).to_list(100000)
    sign_by_account = {}
    for t in all_acct_txns:
        sign_by_account[t["bank_account_id"]] = sign_by_account.get(t["bank_account_id"], 0.0) + t.get("direction_sign", 0)
    for a in accts:
        bal = a.get("opening_balance", 0.0) + sign_by_account.get(a["id"], 0.0)
        exposures[a["currency"]] = exposures.get(a["currency"], 0) + bal

    rows = []
    total_pnl = 0.0
    for ccy, amt in exposures.items():
        rate = await get_latest_rate(ccy, base_ccy)
        if rate is None:
            rows.append({
                "currency": ccy, "amount": round(amt, 2), "rate": None,
                "base_value": None, "pnl": 0, "note": "No FX rate"
            })
            continue
        base_value = amt * rate
        # find previous revaluation snapshot for delta
        prev = await db.revaluations.find_one(
            {"base_currency": base_ccy, "currency": ccy}, sort=[("as_of", -1)]
        )
        prev_base = prev["base_value"] if prev else amt * rate
        pnl = round(base_value - prev_base, 2)
        total_pnl += pnl
        rows.append({
            "currency": ccy, "amount": round(amt, 2), "rate": rate,
            "base_value": round(base_value, 2), "pnl": pnl
        })
        await db.revaluations.insert_one({
            "id": new_id(), "base_currency": base_ccy, "currency": ccy,
            "amount": amt, "rate": rate, "base_value": base_value,
            "pnl": pnl, "as_of": as_of, "created_at": iso(now_utc()),
        })
        if abs(pnl) > 0.005:
            await post_transaction({
                "txn_type": "mtm_revaluation",
                "amount": pnl,
                "currency": base_ccy,
                "value_date": as_of,
                "reference": f"MTM-{as_of}-{ccy}",
                "description": f"MTM revaluation of {ccy} exposure to {base_ccy}",
                "instrument_type": "other",
                "instrument_id": None,
                "direction_sign": 0,
            })
    return {"base_currency": base_ccy, "as_of": as_of, "rows": rows, "total_pnl": round(total_pnl, 2)}

@api.get("/revaluation/history")
async def revaluation_history(_: dict = Depends(get_current_user)):
    return await db.revaluations.find({}, {"_id": 0}).sort("as_of", -1).limit(500).to_list(500)

# ---------- Bank Statement Import ----------
@api.post("/bank-statements/upload-csv")
async def upload_csv(bank_account_id: str, file: UploadFile = File(...), _: dict = Depends(get_current_user)):
    acct = await db.bank_accounts.find_one({"id": bank_account_id}, {"_id": 0})
    if not acct:
        raise HTTPException(404, "Bank account not found")
    content = (await file.read()).decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(content))
    imported = 0
    for row in reader:
        norm = {k.lower().strip(): (v or "").strip() for k, v in row.items()}
        date_v = norm.get("date") or norm.get("value_date") or norm.get("posting_date") or ""
        desc = norm.get("description") or norm.get("narration") or norm.get("details") or ""
        ref = norm.get("reference") or norm.get("ref") or ""
        debit = float(norm.get("debit") or 0 or 0)
        credit = float(norm.get("credit") or 0 or 0)
        amount = credit - debit
        if not amount and norm.get("amount"):
            try:
                amount = float(norm["amount"])
            except ValueError:
                amount = 0
        try:
            iso_date = datetime.fromisoformat(date_v).date().isoformat() if date_v else iso(now_utc())[:10]
        except ValueError:
            iso_date = iso(now_utc())[:10]
        line = {
            "id": new_id(),
            "bank_account_id": bank_account_id,
            "value_date": iso_date,
            "description": desc,
            "reference": ref,
            "amount": round(amount, 2),
            "currency": acct["currency"],
            "matched": False,
            "matched_transaction_id": None,
            "source": "csv",
            "created_at": iso(now_utc()),
        }
        await db.bank_lines.insert_one(line)
        imported += 1
    return {"imported": imported}

@api.post("/bank-statements/sync-lean")
async def sync_lean(payload: dict, _: dict = Depends(get_current_user)):
    """Pull bank statement from Lean Tech API.

    Requires LEAN_APP_TOKEN and LEAN_CUSTOMER_ID env vars. Without them, returns
    an unconfigured status. Frontend should fallback to CSV upload.
    """
    bank_account_id = payload.get("bank_account_id")
    if not bank_account_id:
        raise HTTPException(400, "bank_account_id required")
    if not LEAN_APP_TOKEN or not LEAN_CUSTOMER_ID:
        return {
            "imported": 0,
            "status": "unconfigured",
            "message": "Lean Tech credentials not configured. Set LEAN_APP_TOKEN and LEAN_CUSTOMER_ID in backend/.env. Until then, use CSV upload.",
        }
    return {"imported": 0, "status": "stub", "message": "Lean Tech integration scaffolded; awaiting customer onboarding."}

@api.get("/bank-statements")
async def list_bank_lines(bank_account_id: Optional[str] = None, _: dict = Depends(get_current_user)):
    q = {}
    if bank_account_id:
        q["bank_account_id"] = bank_account_id
    return await db.bank_lines.find(q, {"_id": 0}).sort("value_date", -1).to_list(5000)

# ---------- Reconciliation ----------
@api.get("/reconciliation/suggestions")
async def reconcile_suggestions(bank_account_id: str, _: dict = Depends(get_current_user)):
    lines = await db.bank_lines.find(
        {"bank_account_id": bank_account_id, "matched": False}, {"_id": 0}
    ).to_list(5000)
    txns = await db.transactions.find(
        {"bank_account_id": bank_account_id, "reconciled": False}, {"_id": 0}
    ).to_list(5000)
    suggestions = []
    for line in lines:
        line_amt = line["amount"]
        line_date = datetime.fromisoformat(line["value_date"]).date()
        candidates = []
        for t in txns:
            t_amt = t.get("direction_sign", 0)
            if abs(t_amt) < 0.005:
                continue
            try:
                t_date = datetime.fromisoformat(t["value_date"][:10]).date()
            except Exception:
                continue
            days = abs((line_date - t_date).days)
            if days > 5:
                continue
            if abs(t_amt - line_amt) < 0.01:
                score = 100 - days * 5
                candidates.append({"transaction": t, "score": score, "days_diff": days})
        candidates.sort(key=lambda x: -x["score"])
        suggestions.append({"bank_line": line, "candidates": candidates[:3]})
    return {"suggestions": suggestions}

@api.post("/reconciliation/match")
async def reconcile_match(body: ReconcileMatchIn, _: dict = Depends(get_current_user)):
    line = await db.bank_lines.find_one({"id": body.bank_line_id})
    txn = await db.transactions.find_one({"id": body.transaction_id})
    if not line or not txn:
        raise HTTPException(404, "Bank line or transaction not found")
    await db.bank_lines.update_one({"id": body.bank_line_id}, {
        "$set": {"matched": True, "matched_transaction_id": body.transaction_id, "matched_at": iso(now_utc())}
    })
    await db.transactions.update_one({"id": body.transaction_id}, {
        "$set": {"reconciled": True, "reconciled_bank_line_id": body.bank_line_id, "reconciled_at": iso(now_utc())}
    })
    return {"ok": True}

@api.post("/reconciliation/unmatch")
async def reconcile_unmatch(body: ReconcileMatchIn, _: dict = Depends(get_current_user)):
    await db.bank_lines.update_one({"id": body.bank_line_id}, {
        "$set": {"matched": False, "matched_transaction_id": None}
    })
    await db.transactions.update_one({"id": body.transaction_id}, {
        "$set": {"reconciled": False, "reconciled_bank_line_id": None}
    })
    return {"ok": True}

# ---------- Dashboard ----------
@api.get("/dashboard")
async def dashboard(base_currency: str = "USD", _: dict = Depends(get_current_user)):
    base = base_currency.upper()

    fds = await db.fixed_deposits.find({}, {"_id": 0}).to_list(2000)
    loans = await db.loans.find({}, {"_id": 0}).to_list(2000)
    accts = await db.bank_accounts.find({}, {"_id": 0}).to_list(500)

    # Convert helper
    async def to_base(amount: float, ccy: str) -> Optional[float]:
        r = await get_latest_rate(ccy, base)
        return amount * r if r is not None else None

    total_fd = 0.0
    total_fd_known = True
    total_accrued = 0.0
    for fd in fds:
        v = await to_base(fd["principal"], fd["currency"])
        if v is None:
            total_fd_known = False
        else:
            total_fd += v
        acc = await compute_accrued_interest(fd["start_date"], fd["principal"], fd["interest_rate"])
        vb = await to_base(acc, fd["currency"])
        if vb is not None:
            total_accrued += vb

    total_loan = 0.0
    total_loan_known = True
    loan_ids = [ln["id"] for ln in loans]
    all_loan_repays = await db.transactions.find(
        {"instrument_id": {"$in": loan_ids}, "txn_type": "principal_repayment"}, {"_id": 0}
    ).to_list(50000)
    repaid_by_loan = {}
    for t in all_loan_repays:
        repaid_by_loan[t["instrument_id"]] = repaid_by_loan.get(t["instrument_id"], 0.0) + t["amount"]
    for ln in loans:
        outstanding = ln["principal"] - repaid_by_loan.get(ln["id"], 0.0)
        v = await to_base(outstanding, ln["currency"])
        if v is None:
            total_loan_known = False
        else:
            total_loan += v

    cash_by_ccy: dict[str, float] = {}
    total_cash = 0.0
    total_cash_known = True
    acct_ids = [a["id"] for a in accts]
    all_acct_txns = await db.transactions.find(
        {"bank_account_id": {"$in": acct_ids}}, {"_id": 0}
    ).to_list(100000)
    sign_by_account = {}
    for t in all_acct_txns:
        sign_by_account[t["bank_account_id"]] = sign_by_account.get(t["bank_account_id"], 0.0) + t.get("direction_sign", 0)
    for a in accts:
        bal = a.get("opening_balance", 0.0) + sign_by_account.get(a["id"], 0.0)
        cash_by_ccy[a["currency"]] = cash_by_ccy.get(a["currency"], 0) + bal
        v = await to_base(bal, a["currency"])
        if v is None:
            total_cash_known = False
        else:
            total_cash += v

    last_revals = await db.revaluations.find({"base_currency": base}, {"_id": 0}).sort("as_of", -1).limit(50).to_list(50)
    mtm_pnl = sum(r["pnl"] for r in last_revals[:20]) if last_revals else 0.0

    # Collateral locked across active BGs/LCs (converted to base)
    collateral = await collect_active_collateral()
    collateral_locked = 0.0
    collateral_locked_known = True
    for c in collateral:
        v = await to_base(c["amount"], c["currency"])
        if v is None:
            collateral_locked_known = False
        else:
            collateral_locked += v

    recent_txns = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)

    return {
        "base_currency": base,
        "kpis": {
            "total_fd": round(total_fd, 2) if total_fd_known else None,
            "total_loan": round(total_loan, 2) if total_loan_known else None,
            "total_cash": round(total_cash, 2) if total_cash_known else None,
            "accrued_interest": round(total_accrued, 2),
            "mtm_pnl": round(mtm_pnl, 2),
            "collateral_locked": round(collateral_locked, 2) if collateral_locked_known else None,
        },
        "cash_by_currency": [{"currency": k, "amount": round(v, 2)} for k, v in cash_by_ccy.items()],
        "recent_transactions": recent_txns,
    }

# ---------- Loan Repayment ----------
class LoanRepayIn(BaseModel):
    amount: float
    value_date: str
    interest_amount: Optional[float] = 0.0
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""

@api.post("/loans/{lid}/repay")
async def repay_loan(lid: str, body: LoanRepayIn, user: dict = Depends(get_current_user)):
    ln = await db.loans.find_one({"id": lid}, {"_id": 0})
    if not ln:
        raise HTTPException(404, "Loan not found")
    sign = -1 if ln.get("direction") == "borrowed" else 1
    txns = []
    if body.amount > 0:
        txns.append(await post_transaction({
            "txn_type": "principal_repayment",
            "amount": float(body.amount),
            "currency": ln["currency"],
            "value_date": body.value_date,
            "reference": f"LN-{lid[:8]}-RPY",
            "description": f"Loan principal repayment to {ln['counterparty']}",
            "instrument_type": "loan",
            "instrument_id": lid,
            "bank_account_id": body.bank_account_id or ln.get("bank_account_id"),
            "direction_sign": sign * float(body.amount),
        }, user))
    if body.interest_amount and body.interest_amount > 0:
        txns.append(await post_transaction({
            "txn_type": "interest_payment",
            "amount": float(body.interest_amount),
            "currency": ln["currency"],
            "value_date": body.value_date,
            "reference": f"LN-{lid[:8]}-INT",
            "description": f"Loan interest payment to {ln['counterparty']}",
            "instrument_type": "loan",
            "instrument_id": lid,
            "bank_account_id": body.bank_account_id or ln.get("bank_account_id"),
            "direction_sign": sign * float(body.interest_amount),
        }, user))
    return {"transactions": txns}


# ---------- Maturity Auto-Postings ----------
@api.post("/maturity/run")
async def run_maturity(user: dict = Depends(get_current_user)):
    today = now_utc().date()
    posted = []

    # Fixed Deposits
    fds = await db.fixed_deposits.find({"matured_settled": {"$ne": True}}, {"_id": 0}).to_list(2000)
    for fd in fds:
        try:
            mat = datetime.fromisoformat(fd["maturity_date"]).date()
        except Exception:
            continue
        if mat > today:
            continue
        # Principal back
        posted.append(await post_transaction({
            "txn_type": "principal_repayment",
            "amount": fd["principal"],
            "currency": fd["currency"],
            "value_date": fd["maturity_date"],
            "reference": f"FD-{fd['id'][:8]}-MAT",
            "description": f"FD maturity principal from {fd['counterparty']}",
            "instrument_type": "fd",
            "instrument_id": fd["id"],
            "bank_account_id": fd.get("bank_account_id"),
            "direction_sign": fd["principal"],
        }, user))
        # Final accrued interest -> realised as interest_payment
        accrued_total = await compute_accrued_interest(fd["start_date"], fd["principal"], fd["interest_rate"], fd["maturity_date"])
        prior = await db.transactions.find({"instrument_id": fd["id"], "txn_type": "interest_accrual"}).to_list(1000)
        already = sum(t["amount"] for t in prior)
        accrual_delta = round(accrued_total - already, 2)
        if accrual_delta > 0.005:
            posted.append(await post_transaction({
                "txn_type": "interest_accrual",
                "amount": accrual_delta,
                "currency": fd["currency"],
                "value_date": fd["maturity_date"],
                "reference": f"FD-{fd['id'][:8]}-ACC-MAT",
                "description": "Final accrual to maturity",
                "instrument_type": "fd",
                "instrument_id": fd["id"],
                "direction_sign": 0,
            }, user))
        if accrued_total > 0.005:
            posted.append(await post_transaction({
                "txn_type": "interest_payment",
                "amount": accrued_total,
                "currency": fd["currency"],
                "value_date": fd["maturity_date"],
                "reference": f"FD-{fd['id'][:8]}-INT",
                "description": f"FD interest received from {fd['counterparty']}",
                "instrument_type": "fd",
                "instrument_id": fd["id"],
                "bank_account_id": fd.get("bank_account_id"),
                "direction_sign": accrued_total,
            }, user))
        await db.fixed_deposits.update_one({"id": fd["id"]}, {"$set": {"matured_settled": True, "matured_at": iso(now_utc())}})

    # Loans
    loans = await db.loans.find({"matured_settled": {"$ne": True}}, {"_id": 0}).to_list(2000)
    for ln in loans:
        try:
            mat = datetime.fromisoformat(ln["maturity_date"]).date()
        except Exception:
            continue
        if mat > today:
            continue
        # Outstanding principal at maturity
        repays = await db.transactions.find({"instrument_id": ln["id"], "txn_type": "principal_repayment"}).to_list(1000)
        outstanding = ln["principal"] - sum(t["amount"] for t in repays)
        sign = -1 if ln.get("direction") == "borrowed" else 1
        if outstanding > 0.005:
            posted.append(await post_transaction({
                "txn_type": "principal_repayment",
                "amount": outstanding,
                "currency": ln["currency"],
                "value_date": ln["maturity_date"],
                "reference": f"LN-{ln['id'][:8]}-MAT",
                "description": f"Loan maturity settlement with {ln['counterparty']}",
                "instrument_type": "loan",
                "instrument_id": ln["id"],
                "bank_account_id": ln.get("bank_account_id"),
                "direction_sign": sign * outstanding,
            }, user))
        await db.loans.update_one({"id": ln["id"]}, {"$set": {"matured_settled": True, "matured_at": iso(now_utc())}})

    return {"posted": len(posted), "transactions": posted}


# ---------- Approvals (Maker/Checker) ----------
def require_checker(user: dict):
    if user.get("role") not in ("admin", "checker"):
        raise HTTPException(403, "Only checker or admin can approve")

@api.get("/approvals")
async def list_pending(user: dict = Depends(get_current_user)):
    rows = await db.transactions.find({"status": "pending"}, {"_id": 0}).sort("created_at", -1).to_list(2000)
    return {"count": len(rows), "transactions": rows}

@api.post("/approvals/{txn_id}/approve")
async def approve_txn(txn_id: str, user: dict = Depends(get_current_user)):
    require_checker(user)
    res = await db.transactions.update_one(
        {"id": txn_id, "status": "pending"},
        {"$set": {"status": "approved", "approved_by": user["email"], "approved_at": iso(now_utc())}},
    )
    if not res.matched_count:
        raise HTTPException(404, "Pending transaction not found")
    return {"ok": True}

@api.post("/approvals/{txn_id}/reject")
async def reject_txn(txn_id: str, user: dict = Depends(get_current_user)):
    require_checker(user)
    res = await db.transactions.update_one(
        {"id": txn_id, "status": "pending"},
        {"$set": {"status": "rejected", "rejected_by": user["email"], "rejected_at": iso(now_utc())}},
    )
    if not res.matched_count:
        raise HTTPException(404, "Pending transaction not found")
    return {"ok": True}


# ---------- User & Role Management ----------
class RoleUpdateIn(BaseModel):
    email: EmailStr
    role: Literal["admin", "maker", "checker", "user"]

@api.get("/users")
async def list_users(user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Admins only")
    rows = await db.users.find({}, {"_id": 0, "password_hash": 0}).to_list(1000)
    return rows

@api.post("/users/role")
async def update_role(body: RoleUpdateIn, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Admins only")
    res = await db.users.update_one({"email": body.email.lower()}, {"$set": {"role": body.role}})
    if not res.matched_count:
        raise HTTPException(404, "User not found")
    return {"ok": True}


# ---------- Bank Guarantees ----------
class BankGuaranteeIn(BaseModel):
    reference: str
    beneficiary: str
    amount: float
    currency: str
    issue_date: str
    expiry_date: str
    purpose: Optional[str] = ""
    collateral_account_id: Optional[str] = None
    collateral_amount: Optional[float] = 0.0

@api.get("/bank-guarantees")
async def list_bgs(_: dict = Depends(get_current_user)):
    return await db.bank_guarantees.find({}, {"_id": 0}).sort("issue_date", -1).to_list(2000)

@api.post("/bank-guarantees")
async def create_bg(body: BankGuaranteeIn, _: dict = Depends(get_current_user)):
    doc = {"id": new_id(), "created_at": iso(now_utc()), **body.model_dump()}
    doc["currency"] = doc["currency"].upper()
    await db.bank_guarantees.insert_one(doc)
    doc.pop("_id", None)
    return doc


# ---------- Letters of Credit ----------
class LcIn(BaseModel):
    reference: str
    applicant: str
    beneficiary: str
    amount: float
    currency: str
    lc_type: Literal["sight", "usance", "standby", "revolving"] = "sight"
    issue_date: str
    expiry_date: str
    goods_description: Optional[str] = ""
    collateral_account_id: Optional[str] = None
    collateral_amount: Optional[float] = 0.0

@api.get("/letters-of-credit")
async def list_lcs(_: dict = Depends(get_current_user)):
    return await db.letters_of_credit.find({}, {"_id": 0}).sort("issue_date", -1).to_list(2000)

@api.post("/letters-of-credit")
async def create_lc(body: LcIn, _: dict = Depends(get_current_user)):
    doc = {"id": new_id(), "created_at": iso(now_utc()), **body.model_dump()}
    doc["currency"] = doc["currency"].upper()
    await db.letters_of_credit.insert_one(doc)
    doc.pop("_id", None)
    return doc


# ---------- ERP AI Agents (Oracle Fusion + LLM) ----------
ORACLE_BASE = os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/")
ORACLE_USER = os.environ.get("ORACLE_FUSION_USERNAME", "")
ORACLE_PASS = os.environ.get("ORACLE_FUSION_PASSWORD", "")
EMERGENT_KEY = os.environ.get("EMERGENT_LLM_KEY", "")

# ---- Fernet encryption for per-user Oracle credentials (key derived from JWT_SECRET) ----
from cryptography.fernet import Fernet
_FERNET = Fernet(base64.urlsafe_b64encode(hashlib.sha256(JWT_SECRET.encode()).digest()))

def enc_secret(plain: str) -> str:
    if not plain:
        return ""
    return _FERNET.encrypt(plain.encode()).decode()

def dec_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _FERNET.decrypt(token.encode()).decode()
    except Exception:
        return ""

AGENT_MAP = {
    "invoice-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/invoices", "name": "Invoice Creation",
        "required": "InvoiceNumber, InvoiceCurrency (e.g. USD), InvoiceAmount, InvoiceDate (YYYY-MM-DD), Supplier, SupplierSite, BusinessUnit (e.g. 'Vision Operations'), InvoiceType ('Standard'). Include invoiceLines array each with LineNumber, LineAmount, LineType ('Item' or 'Miscellaneous'), DistributionCombination."},
    "supplier-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/suppliers", "name": "Supplier Creation",
        "required": "Supplier (name), SupplierType ('Supplier'), TaxOrganizationType ('Corporation'), BusinessRelationship ('SPEND_AUTHORIZED'), TaxpayerCountry. Include addresses array with Country, AddressLine1, City, State, PostalCode, AddressPurpose ('PURCHASING' or 'ORDERING'). Include sites array with SiteName, ProcurementBU (e.g. 'Vision Operations'), Procurement 'Y', Pay 'Y'."},
    "invoice-ageing": {"method": "GET", "path": "/fscmRestApi/resources/11.13.18.05/invoices", "name": "Invoice Ageing",
        "required": "Build an Oracle 'q' (query) param. Example output: {\"q\": \"PaidStatus='N' AND InvoiceDate < '2025-01-01'\", \"fields\": \"InvoiceNumber,Supplier,InvoiceAmount,InvoiceDate,DueDate,UnpaidAmount\", \"limit\": 50}."},
    "supplier-ageing": {"method": "GET", "path": "/fscmRestApi/resources/11.13.18.05/suppliers", "name": "Supplier Ageing",
        "required": "Build query for suppliers. Example: {\"q\": \"Supplier LIKE '%'\", \"fields\": \"Supplier,SupplierNumber,InactiveDate\", \"limit\": 25}."},
    "journal-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/journals", "name": "Journal Creation",
        "required": "JournalSourceName ('Manual'), JournalCategoryName ('Adjustment'), LedgerName (e.g. 'Vision Operations (USA)'), AccountingDate, JournalBatch (name), Description. Include journalLines array — each line MUST have AccountedCRX/DRX, EnteredCRX/DRX, Currency (e.g. USD), AccountCombination (e.g. '01-000-1110-0000-000'). Lines must balance (sum of debits = sum of credits)."},
    "receipt-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/receivablesStandardReceipts", "name": "Receipt Creation",
        "required": "ReceiptNumber, ReceiptDate (YYYY-MM-DD), ReceiptAmount, Currency (e.g. USD), CustomerName or CustomerAccountNumber, BusinessUnit (e.g. 'Vision Operations'), ReceiptMethod (e.g. 'Manual'), PaymentMethod ('CASH'). Optionally applications array to apply to specific invoices."},
    "customer-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/customers", "name": "Customer Creation",
        "required": "OrganizationName, OrganizationDFF empty, sites array with party site info (Country, AddressLine1, City, State, PostalCode), accounts array with AccountNumber (or auto), AccountTypeCode ('EXTERNAL'), AccountUsageCode ('BILL_TO_CUSTOMER'). Include profile activity classification."},
    "get-hr": {"method": "GET", "path": "/hcmRestApi/resources/11.13.18.05/workers", "name": "Get HR Data",
        "required": "Build query. Example: {\"q\": \"AssignmentStatusType=ACTIVE\", \"fields\": \"PersonNumber,DisplayName,BusinessUnit,Department,JobName\", \"limit\": 25}. For jobs use resource 'jobs'; for applications use 'recruitingJobApplications'."},
    "create-hr": {"method": "POST", "path": "/hcmRestApi/resources/11.13.18.05/workers", "name": "Create HR",
        "required": "PersonNumber (or null for auto), names array with LegalName 'Y', LastName, FirstName, LegalNameLanguage 'US'. Include addresses, workRelationships array with LegalEmployerName, WorkerType 'E', StartDate; assignments array with BusinessUnitName, DepartmentName, JobName, LocationName, AssignmentStatusType 'ACTIVE_PROCESS'."},
    "purchase-req-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/purchaseRequisitions", "name": "Purchase Requisition Creation",
        "required": "RequisitioningBUName (e.g. 'Vision Operations'), PreparerEmail or PreparerName, Description/Justification. Include 'lines' array — each line MUST have LineTypeCode ('Goods' or 'Services'), CategoryName, ItemDescription, Quantity, UOMCode (e.g. 'Ea'), Price, CurrencyCode (e.g. USD), RequestedDeliveryDate (YYYY-MM-DD), DestinationTypeCode ('EXPENSE'), DeliverToLocationCode, DestinationOrganizationCode."},
    "purchase-order-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/draftPurchaseOrders", "name": "Purchase Order Creation",
        "required": "ProcurementBU, RequisitioningBU, Supplier, SupplierSite, Currency (e.g. USD), Buyer. Include 'lines' array — each line MUST have LineType ('Goods'/'Services'), ItemDescription, CategoryName, Quantity, UOM, Price; with nested 'schedules' (ShipToLocation, RequestedDeliveryDate) and 'distributions' (DestinationType 'EXPENSE', PODistributionCcid or charge account)."},
    "rfp-create": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/supplierNegotiations", "name": "RFP Creation & Publish",
        "required": "ProcurementBUName, NegotiationStyle ('RFP'), NegotiationType, Title, OutcomeType ('Purchase Order'), Synopsis, OpenDate and CloseDate (YYYY-MM-DD). Include 'lines' array (LineType 'Goods', LineDescription, CategoryName, Quantity, UOM, optional TargetPrice) and 'suppliers' (invited supplier names). NOTE: publishing is a follow-up action ValidateAndPublishNegotiation on the created negotiation id; this agent creates/saves the draft RFP."},
    "bank-transfer": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/cashBankAccountTransfers", "name": "Bank Transfers",
        "required": "SourceBankAccountName (or SourceBankAccountNumber), DestinationBankAccountName (or DestinationBankAccountNumber), TransferAmount (number), TransferCurrencyCode (e.g. USD), TransferDate (YYYY-MM-DD), Description. Optionally SettlementPriority and PaymentReason."},
    "bank-balance": {"method": "GET", "path": "/fscmRestApi/resources/11.13.18.05/cashBankStatements", "name": "Bank Balance (Real-time)",
        "required": "Build query to fetch latest bank statement balances. Example: {\"q\": \"BankAccountName='Corporate USD'\", \"fields\": \"BankAccountName,StatementDate,OpeningBalance,ClosingBalance,Currency\", \"orderBy\": \"StatementDate:desc\", \"limit\": 10}. Use the bank account name/number the user mentions."},
    "asset-addition": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/fixedAssets", "name": "Fixed Asset Addition",
        "required": "TransactionTypeCode 'ADDITION', BookTypeCode (e.g. 'US CORP'), AssetCategory (Major-Minor, e.g. 'COMPUTER-PC'), Description, DatePlacedInService (YYYY-MM-DD), Cost (number), CurrencyCode. Include 'assetDistributions' array — each with Units, DepreciationExpenseAccount/DepreciationExpenseCcid, LocationCombination (e.g. 'US-CA-SAN JOSE'), and optionally EmployeeName/EmployeeNumber."},
    "asset-transfer": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/fixedAssets", "name": "Asset Location Transfer",
        "required": "TransactionTypeCode 'TRANSFER', AssetNumber (or AssetId), BookTypeCode, TransactionDate (YYYY-MM-DD). Include 'assetDistributions' array describing the FROM and TO distributions: Units to transfer, new LocationCombination, new DepreciationExpenseAccount/Ccid and/or new EmployeeName. Sum of transferred units must balance."},
    "asset-reconcile": {"method": "POST", "path": "/fscmRestApi/resources/11.13.18.05/fixedAssets", "name": "Asset Reconciliation (Physical Count)",
        "required": "Reconcile assets after a physical count by posting the adjustment. Use TransactionTypeCode 'TRANSFER' (for relocations found during count) or 'UNIT ADJUSTMENT' (for unit/quantity corrections). Provide AssetNumber, BookTypeCode, TransactionDate (YYYY-MM-DD), and 'assetDistributions' with corrected Units and LocationCombination reflecting the physically counted state."},

}

class ErpAgentIn(BaseModel):
    prompt: str
    resource: Optional[str] = None  # for HR sub-resource: workers|jobs|recruitingJobApplications

class OracleDefaultsIn(BaseModel):
    procurement_bu: Optional[str] = ""
    legal_employer: Optional[str] = ""
    ledger_name: Optional[str] = ""
    default_currency: Optional[str] = "USD"
    default_country: Optional[str] = "US"
    business_unit: Optional[str] = ""

class UserOracleProfileIn(BaseModel):
    oracle_username: Optional[str] = ""
    oracle_password: Optional[str] = ""  # blank means "keep existing"
    procurement_bu: Optional[str] = ""
    business_unit: Optional[str] = ""
    legal_employer: Optional[str] = ""
    ledger_name: Optional[str] = ""
    default_currency: Optional[str] = "USD"
    default_country: Optional[str] = "US"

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

DEFAULT_KEYS = ["procurement_bu", "business_unit", "legal_employer", "ledger_name", "default_currency", "default_country"]

@api.get("/erp-agents/my-profile")
async def get_my_profile(user: dict = Depends(get_current_user)):
    p = await db.user_oracle_profile.find_one({"user_id": user["id"]}, {"_id": 0}) or {}
    has_password = bool(p.get("oracle_password"))
    out = {k: p.get(k, "") for k in DEFAULT_KEYS}
    out["oracle_username"] = p.get("oracle_username", "")
    out["has_password"] = has_password
    # configured = at least username + one defaults field set
    out["configured"] = bool(p.get("oracle_username") and (p.get("procurement_bu") or p.get("ledger_name") or p.get("business_unit")))
    return out

@api.post("/erp-agents/my-profile")
async def save_my_profile(body: UserOracleProfileIn, user: dict = Depends(get_current_user)):
    existing = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
    doc = {k: getattr(body, k) or "" for k in DEFAULT_KEYS}
    doc["oracle_username"] = body.oracle_username or ""
    # only overwrite password when a new one is provided
    if body.oracle_password:
        doc["oracle_password"] = enc_secret(body.oracle_password)
    elif existing.get("oracle_password"):
        doc["oracle_password"] = existing["oracle_password"]
    else:
        doc["oracle_password"] = ""
    doc["user_id"] = user["id"]
    doc["updated_at"] = iso(now_utc())
    await db.user_oracle_profile.update_one({"user_id": user["id"]}, {"$set": doc}, upsert=True)
    return {"ok": True, "configured": bool(doc["oracle_username"] and (doc["procurement_bu"] or doc["ledger_name"] or doc["business_unit"]))}

def _defaults_text(defaults: dict) -> str:
    labels = {
        "procurement_bu": "ProcurementBU", "business_unit": "BusinessUnit",
        "legal_employer": "LegalEmployerName", "ledger_name": "LedgerName",
        "default_currency": "Currency", "default_country": "Country",
    }
    lines = [f"- {labels[k]}: {defaults[k]}" for k in labels if defaults.get(k)]
    return "\n".join(lines) if lines else "(none provided — infer sensible Oracle Fusion defaults)"

async def llm_parse(agent_key: str, prompt: str, defaults: dict) -> dict:
    if not EMERGENT_KEY:
        return {"error": "LLM key not configured"}
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        agent_name = AGENT_MAP[agent_key]["name"]
        required = AGENT_MAP[agent_key].get("required", "")
        d_text = _defaults_text(defaults)
        sys_msg = (
            f"You are an Oracle Fusion Cloud ERP adapter for the '{agent_name}' agent. "
            "Parse the user's natural-language request into a SINGLE JSON object that exactly matches "
            "the Oracle Fusion REST API payload schema for this resource. Respond with ONLY valid JSON, "
            "no prose, no code fences, no comments.\n\n"
            f"MANDATORY FIELDS / HINTS for this agent:\n{required}\n\n"
            f"TENANT / USER DEFAULTS (use these exact values whenever a mandatory field is not specified by the user):\n{d_text}\n\n"
            "Rules:\n"
            "1. ALWAYS include every mandatory field listed above. If the user did not specify a value, "
            "use a sensible default (e.g. BusinessUnit='Vision Operations', Currency='USD', today's date, "
            "Country='US'). NEVER leave a mandatory field null unless explicitly told to.\n"
            "2. Use exact Oracle Fusion field names with correct casing (PascalCase like InvoiceNumber, "
            "camelCase for child arrays like invoiceLines).\n"
            "3. For GET endpoints, output the query params object (q, fields, limit) only — not a record.\n"
            "4. Dates MUST be ISO YYYY-MM-DD. Amounts MUST be numbers, not strings."
        )
        chat = LlmChat(api_key=EMERGENT_KEY, session_id=f"erp-{agent_key}-{new_id()}", system_message=sys_msg).with_model("anthropic", "claude-sonnet-4-5-20250929")
        reply = await chat.send_message(UserMessage(text=prompt))
        import json as _json, re as _re
        m = _re.search(r"\{.*\}", reply, _re.S)
        return _json.loads(m.group(0)) if m else {"raw": reply}
    except Exception as e:
        return {"error": f"LLM parse failed: {e}"}

@api.post("/erp-agents/{agent_key}/run")
async def run_agent(agent_key: str, body: ErpAgentIn, user: dict = Depends(get_current_user)):
    if agent_key not in AGENT_MAP:
        raise HTTPException(404, f"Unknown agent: {agent_key}")

    # Merge tenant defaults with per-user profile (user profile wins)
    tenant = await db.oracle_settings.find_one({"_id": "default"}) or {}
    profile = await db.user_oracle_profile.find_one({"user_id": user["id"]}) or {}
    defaults = {k: (profile.get(k) or tenant.get(k) or "") for k in DEFAULT_KEYS}

    # Resolve Oracle credentials: per-user profile first, fall back to backend .env
    o_user = profile.get("oracle_username") or ORACLE_USER
    o_pass = dec_secret(profile.get("oracle_password", "")) or ORACLE_PASS
    if not ORACLE_BASE or not o_user:
        return {"status": "unconfigured", "message": "Oracle Fusion credentials not configured. Set up your Oracle profile or backend/.env."}

    cfg = AGENT_MAP[agent_key]
    parsed = await llm_parse(agent_key, body.prompt, defaults)
    if "error" in parsed:
        return {"status": "llm_error", "message": parsed["error"], "parsed": parsed}
    url = f"{ORACLE_BASE}{cfg['path']}"
    auth = (o_user, o_pass)
    headers = {"Content-Type": "application/vnd.oracle.adf.resourceitem+json", "Accept": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=30, verify=False) as cx:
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
        await db.erp_agent_runs.insert_one({
            "id": new_id(), "agent": agent_key, "user_id": user["id"], "prompt": body.prompt, "parsed": parsed,
            "status_code": r.status_code, "response_preview": body_text[:1000],
            "created_at": iso(now_utc()),
        })
        return {"status": "ok" if r.status_code < 400 else "oracle_error",
                "http_status": r.status_code, "parsed_payload": parsed, "oracle_response": data}
    except Exception as e:
        return {"status": "network_error", "message": str(e), "parsed_payload": parsed}


# =====================================================================
# ASSET LIFECYCLE MANAGEMENT (ALM)
# =====================================================================
# Modules: Product Master, Site Master, Location Master, Plan to Procure,
# Receiving Process, Asset Tracking, Movement of Items, Asset Capitalization,
# Asset Maintenance, Asset Retirement.

class ALMProductIn(BaseModel):
    code: str
    name: str
    description: Optional[str] = ""
    classification: Optional[str] = ""  # e.g. Active / Passive / Network
    category: Optional[str] = ""
    manufacturer: Optional[str] = ""
    mfg_part_number: Optional[str] = ""
    oss_mapping: Optional[str] = ""
    uom: Optional[str] = "EA"
    substitutes: Optional[List[str]] = []   # list of substitute product codes
    cross_refs: Optional[List[str]] = []    # OSS / mfg cross-refs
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
    plan_date: str  # ISO
    procurement_category: Optional[str] = ""
    notes: Optional[str] = ""

class ALMReceiptIn(BaseModel):
    po_number: str
    product_id: str
    qty_received: float
    serials: Optional[List[str]] = []
    substitute_product_id: Optional[str] = None
    receiving_location_id: Optional[str] = None  # ALM location id
    received_date: str  # ISO
    project_code: Optional[str] = ""
    notes: Optional[str] = ""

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

class ALMMovementIn(BaseModel):
    asset_id: str
    from_location_id: Optional[str] = None
    to_location_id: str
    movement_date: str  # ISO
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


def _alm_doc(payload: dict, user: dict) -> dict:
    return {
        "id": new_id(),
        **payload,
        "created_by": user["id"],
        "created_at": iso(now_utc()),
    }


# ----- Product Master -----
@api.get("/alm/products")
async def alm_products_list(user: dict = Depends(get_current_user)):
    return await db.alm_products.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)

@api.post("/alm/products")
async def alm_products_create(body: ALMProductIn, user: dict = Depends(get_current_user)):
    if await db.alm_products.find_one({"code": body.code}):
        raise HTTPException(400, "Product code already exists")
    doc = _alm_doc(body.model_dump(), user)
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
    doc = _alm_doc(body.model_dump(), user)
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
    doc = _alm_doc(body.model_dump(), user)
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
    # enrich with product code/name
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
    doc = _alm_doc({**body.model_dump(), "status": "planned"}, user)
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
        {"$set": {"status": "pr_generated", "pr_number": pr_no, "pr_generated_at": iso(now_utc())}}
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
    locs = {l["id"]: l for l in await db.alm_locations.find({"id": {"$in": lids}}, {"_id": 0}).to_list(2000)} if lids else {}
    for r in rows:
        p = prods.get(r.get("product_id"))
        l = locs.get(r.get("receiving_location_id"))
        r["product_code"] = p["code"] if p else ""
        r["product_name"] = p["name"] if p else ""
        r["receiving_location_name"] = l["name"] if l else ""
    return rows

@api.post("/alm/receipts")
async def alm_receipts_create(body: ALMReceiptIn, user: dict = Depends(get_current_user)):
    product = await db.alm_products.find_one({"id": body.product_id})
    if not product:
        raise HTTPException(400, "Invalid product_id")
    doc = _alm_doc(body.model_dump(), user)
    await db.alm_receipts.insert_one(doc)

    # Auto-create assets for each serial (or quantity if no serials)
    serials = body.serials or []
    n_assets = len(serials) if serials else int(body.qty_received)
    created = []
    for i in range(n_assets):
        sn = serials[i] if i < len(serials) else ""
        asset_tag = f"AST-{product['code']}-{(await db.alm_assets.count_documents({})) + 1:06d}"
        asset_doc = {
            "id": new_id(),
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
            "created_at": iso(now_utc()),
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
    locs = {l["id"]: l for l in await db.alm_locations.find({"id": {"$in": lids}}, {"_id": 0}).to_list(2000)} if lids else {}
    sids = list({r.get("site_id") for r in rows if r.get("site_id")})
    sites = {s["id"]: s for s in await db.alm_sites.find({"id": {"$in": sids}}, {"_id": 0}).to_list(2000)} if sids else {}
    for r in rows:
        p = prods.get(r.get("product_id"))
        l = locs.get(r.get("current_location_id"))
        s = sites.get(r.get("site_id"))
        r["product_code"] = p["code"] if p else ""
        r["product_name"] = p["name"] if p else ""
        r["current_location_name"] = l["name"] if l else ""
        r["site_number"] = s["site_number"] if s else ""
    return rows

@api.post("/alm/assets")
async def alm_assets_create(body: ALMAssetIn, user: dict = Depends(get_current_user)):
    if not await db.alm_products.find_one({"id": body.product_id}):
        raise HTTPException(400, "Invalid product_id")
    doc = _alm_doc(body.model_dump(), user)
    await db.alm_assets.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api.delete("/alm/assets/{aid}")
async def alm_assets_delete(aid: str, user: dict = Depends(get_current_user)):
    await db.alm_assets.delete_one({"id": aid})
    return {"status": "deleted"}


# ----- Movement -----
@api.get("/alm/movements")
async def alm_movements_list(user: dict = Depends(get_current_user)):
    rows = await db.alm_movements.find({}, {"_id": 0}).sort("created_at", -1).to_list(5000)
    aids = list({r.get("asset_id") for r in rows if r.get("asset_id")})
    assets = {a["id"]: a for a in await db.alm_assets.find({"id": {"$in": aids}}, {"_id": 0}).to_list(5000)} if aids else {}
    lids = list({lid for r in rows for lid in (r.get("from_location_id"), r.get("to_location_id")) if lid})
    locs = {l["id"]: l for l in await db.alm_locations.find({"id": {"$in": lids}}, {"_id": 0}).to_list(2000)} if lids else {}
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
    doc = _alm_doc(payload, user)
    await db.alm_movements.insert_one(doc)
    # Update asset location. Preserve in_service / under_maintenance / retired status;
    # only flip in_transit/(empty) movements to in_stock at the destination.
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
    doc = _alm_doc(body.model_dump(), user)
    await db.alm_capitalizations.insert_one(doc)
    # Mark asset as in_service with the cost
    await db.alm_assets.update_one(
        {"id": body.asset_id},
        {"$set": {"status": "in_service", "cost": body.cost, "capitalized_at": body.cap_date}}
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
    doc = _alm_doc(body.model_dump(), user)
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
        {"$set": {"status": "completed", "completed_date": iso(now_utc())}}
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
    doc = _alm_doc(payload, user)
    await db.alm_retirements.insert_one(doc)
    await db.alm_assets.update_one(
        {"id": body.asset_id},
        {"$set": {"status": "retired", "retired_at": body.retire_date}}
    )
    doc.pop("_id", None)
    return doc

@api.delete("/alm/retirements/{rid}")
async def alm_retire_delete(rid: str, user: dict = Depends(get_current_user)):
    await db.alm_retirements.delete_one({"id": rid})
    return {"status": "deleted"}


# ----- ALM Dashboard summary -----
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
                "name": "Treasury Admin",
                "company": "Treasury Corp",
                "role": "admin",
                "password_hash": hash_password(ADMIN_PASSWORD),
                "created_at": iso(now_utc()),
            })
            log.info("Seeded admin: %s", ADMIN_EMAIL)
    except Exception as e:
        log.warning("Admin seed skipped: %s", e)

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


app.include_router(api)

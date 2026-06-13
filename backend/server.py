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


# Register modular routes
from routes.alm import register as register_alm  # noqa: E402
from routes.erp_agents import register as register_erp_agents  # noqa: E402
from routes.mtm import register as register_mtm  # noqa: E402
from routes.dashboard import register as register_dashboard  # noqa: E402

register_alm(api, db, get_current_user)
register_erp_agents(
    api, db, get_current_user,
    jwt_secret=JWT_SECRET,
    emergent_key=os.environ.get("EMERGENT_LLM_KEY", ""),
    oracle_base=os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/"),
    oracle_user=os.environ.get("ORACLE_FUSION_USERNAME", ""),
    oracle_pass=os.environ.get("ORACLE_FUSION_PASSWORD", ""),
    new_id=new_id, iso=iso, now_utc=now_utc,
)
register_mtm(
    api, db, get_current_user,
    get_latest_rate=get_latest_rate, post_transaction=post_transaction,
    new_id=new_id, iso=iso, now_utc=now_utc,
)
register_dashboard(
    api, db, get_current_user,
    get_latest_rate=get_latest_rate,
    compute_accrued_interest=compute_accrued_interest,
    collect_active_collateral=collect_active_collateral,
)


app.include_router(api)

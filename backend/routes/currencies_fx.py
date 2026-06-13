"""Currencies, FX Rates, FX Deals.

Endpoints:
- GET/POST  /api/currencies
- GET       /api/fx-rates
- POST      /api/fx-rates
- POST      /api/fx-rates/sync-bloomberg
- POST/GET  /api/fx-deals

Wired in via ``register(api, db, get_current_user, *, post_transaction, fx_api_key,
new_id, iso, now_utc)``.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel


class CurrencyIn(BaseModel):
    code: str
    name: str
    symbol: Optional[str] = ""


class FxRateIn(BaseModel):
    base: str
    quote: str
    rate: float
    source: Literal["manual", "bloomberg"] = "manual"
    as_of: Optional[str] = None


class FxDealIn(BaseModel):
    deal_date: str
    buy_currency: str
    buy_amount: float
    sell_currency: str
    sell_amount: float
    bank_account_id: Optional[str] = None
    notes: Optional[str] = ""


def register(api: APIRouter, db, get_current_user, *,
             post_transaction, fx_api_key: str,
             new_id, iso, now_utc) -> None:

    # ----- Currencies -----
    @api.get("/currencies")
    async def list_currencies(_: dict = Depends(get_current_user)):
        return await db.currencies.find({}, {"_id": 0}).to_list(500)

    @api.post("/currencies")
    async def add_currency(body: CurrencyIn, _: dict = Depends(get_current_user)):
        code = body.code.upper()
        if await db.currencies.find_one({"code": code}):
            raise HTTPException(400, "Currency exists")
        doc = {"code": code, "name": body.name, "symbol": body.symbol or ""}
        await db.currencies.insert_one(doc)
        doc.pop("_id", None)
        return doc

    # ----- FX Rates -----
    @api.get("/fx-rates")
    async def list_fx_rates(_: dict = Depends(get_current_user)):
        return await db.fx_rates.find({}, {"_id": 0}).sort("as_of", -1).to_list(500)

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
        if not fx_api_key:
            return {
                "synced": 0,
                "status": "unconfigured",
                "message": "Bloomberg API key not configured. Set FX_API_KEY in backend/.env. Until then, add FX rates manually.",
            }
        return {"synced": 0, "status": "stub", "message": "Bloomberg integration scaffolded; awaiting enterprise SDK setup."}

    # ----- FX Deals -----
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

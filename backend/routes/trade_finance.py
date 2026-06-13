"""Trade Finance instruments: Bank Guarantees + Letters of Credit.

Endpoints:
- GET/POST  /api/bank-guarantees
- GET/POST  /api/letters-of-credit

Wired in via ``register(api, db, get_current_user, *, new_id, iso, now_utc)``.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel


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


def register(api: APIRouter, db, get_current_user, *, new_id, iso, now_utc) -> None:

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

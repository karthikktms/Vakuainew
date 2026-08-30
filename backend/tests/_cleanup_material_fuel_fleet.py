"""Cleanup helper: remove budget_lines created by material/fuel/fleet testing."""
import asyncio
import os

from dotenv import dotenv_values
from motor.motor_asyncio import AsyncIOMotorClient

env = dotenv_values("/app/backend/.env")
MONGO_URL = os.environ.get("MONGO_URL") or env.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or env.get("DB_NAME")


async def main():
    db = AsyncIOMotorClient(MONGO_URL)[DB_NAME]
    res = await db.epbcs_budget_lines.delete_many(
        {"form": {"$in": ["opex_material", "opex_fuel", "opex_fleet"]}})
    print("deleted budget lines:", res.deleted_count)
    res2 = await db.epbcs_bom_master.delete_many({"entity": "E900"})
    print("deleted stray E900 bom rows:", res2.deleted_count)
    remaining = await db.epbcs_bom_master.find({}, {"_id": 0}).to_list(50)
    print("remaining bom rows:", [(r["entity"], r["finished_good"], r["raw_material"], r["qty"]) for r in remaining])


asyncio.run(main())

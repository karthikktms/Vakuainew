"""One-time migration to rename Treasury Corp → Vakuai and re-key emails.

Runs idempotently — safe to invoke multiple times.

Changes applied (in order):
  1. Update the two seeded user docs (email + company + name + display name).
  2. Re-key every doc that stores a tenant_id from ``co:treasury corp`` →
     ``co:vakuai`` so saved queries / schedules / records / agent config / etc.
     remain attached to the migrated users.
"""
import asyncio
import os
import sys
from pathlib import Path

# Make project root importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

OLD_TENANT = "co:treasury corp"
NEW_TENANT = "co:vakuai"

# (collection_name, dict-of-rename-mappings)
EMAIL_USER_UPDATES = [
    {
        "match_email": "admin@treasury.com",
        "new_email": "admin@digitrans.partners",
        "new_name": "Vakuai Admin",
        "new_company": "Vakuai",
        "role": "admin",
    },
    {
        "match_email": "product@treasury.com",
        "new_email": "product@digitrans.partners",
        "new_name": "Vakuai Product Admin",
        "new_company": "Vakuai",
        "role": "product_admin",
    },
]

# All collections that store a ``tenant_id`` field that must be re-keyed.
TENANT_COLLECTIONS = [
    "erp_records",
    "erp_saved_queries",
    "erp_schedules",
    "tenant_agent_config",
    "marketing_leads",
    "alm_assets",
    "alm_inspections",
    "alm_maintenance",
    "alm_meters",
    "alm_warranties",
    "alm_documents",
    "alm_costs",
    "alm_dispositions",
    "alm_locations",
    "alm_categories",
]


async def main():
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ["DB_NAME"]]

    # --- Step 1: rename users (idempotent — only when old still exists) ---
    print("=== Step 1: rename users ===")
    for u in EMAIL_USER_UPDATES:
        existing_old = await db.users.find_one({"email": u["match_email"]})
        existing_new = await db.users.find_one({"email": u["new_email"]})
        if existing_old and not existing_new:
            await db.users.update_one(
                {"email": u["match_email"]},
                {"$set": {
                    "email": u["new_email"],
                    "name": u["new_name"],
                    "company": u["new_company"],
                    "role": u["role"],
                }},
            )
            print(f"  Renamed {u['match_email']} -> {u['new_email']}")
        elif existing_old and existing_new:
            # Both exist; keep the new one, drop the old to avoid duplicates.
            await db.users.delete_one({"email": u["match_email"]})
            print(f"  Deleted stale old user {u['match_email']} (new already exists)")
        else:
            # Force company/name on the new user just in case
            if existing_new:
                await db.users.update_one(
                    {"email": u["new_email"]},
                    {"$set": {
                        "name": u["new_name"],
                        "company": u["new_company"],
                        "role": u["role"],
                    }},
                )
                print(f"  Normalised {u['new_email']} -> Vakuai")
            else:
                print(f"  Skip {u['match_email']} (no row found)")

    # Also normalise ANY remaining user whose company is "Treasury Corp"
    res = await db.users.update_many(
        {"company": "Treasury Corp"},
        {"$set": {"company": "Vakuai"}},
    )
    if res.modified_count:
        print(f"  Bumped {res.modified_count} other users to company=Vakuai")

    # --- Step 2: re-key tenant_id across all tenant-scoped collections ---
    print("=== Step 2: re-key tenant_id ===")
    for coll in TENANT_COLLECTIONS:
        existing = await db.list_collection_names()
        if coll not in existing:
            continue
        res = await db[coll].update_many(
            {"tenant_id": OLD_TENANT},
            {"$set": {"tenant_id": NEW_TENANT}},
        )
        if res.modified_count:
            print(f"  {coll}: {res.modified_count} docs re-keyed")

    print("Done.")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())

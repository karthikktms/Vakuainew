"""Commodity Asset Management (CAM) — RightAngle-style CTRM for crude, refined
products & biofuels, split into submodules: masters, deals, movements,
back office (tickets + reconciliation), inventory/dashboard, demo seed, AI agent."""
from fastapi import APIRouter

from . import ai, backoffice, deals, demo, inventory, masters, movements


def register(api: APIRouter, db, get_current_user, *, new_id, emergent_key: str = "") -> None:
    masters.register(api, db, get_current_user, new_id)
    deals.register(api, db, get_current_user, new_id)
    movements.register(api, db, get_current_user, new_id)
    backoffice.register(api, db, get_current_user, new_id)
    inventory.register(api, db, get_current_user, new_id)
    demo.register(api, db, get_current_user, new_id)
    ai.register(api, db, get_current_user, new_id, emergent_key)

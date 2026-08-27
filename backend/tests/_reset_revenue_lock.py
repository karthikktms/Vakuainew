"""One-off helper: clear leftover TEST approval locks on revenue POVs."""
import os

import requests
from dotenv import dotenv_values

BASE = (os.environ.get("REACT_APP_BACKEND_URL")
        or dotenv_values("/app/frontend/.env").get("REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE}/api"
tok = requests.post(f"{API}/auth/login", json={
    "email": "admin@digitrans.partners", "password": "admin123"}, timeout=60).json()["token"]
H = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}

for version in ("V1", "VTEST"):
    pov = {"entity": "E100", "division": "D10", "scenario": "BUD", "version": version}
    for action in ("approve", "reopen"):
        r = requests.post(f"{API}/epbcs/approvals/action", headers=H,
                          json={"section": "revenue", "pov": pov, "action": action,
                                "comment": "TEST unlock"}, timeout=60)
        print(version, action, r.status_code, r.text[:120])
    lst = requests.post(f"{API}/epbcs/approvals/list", headers=H, json={"pov": pov}, timeout=60).json()
    print(version, [(a["section"], a["status"]) for a in lst["approvals"]])

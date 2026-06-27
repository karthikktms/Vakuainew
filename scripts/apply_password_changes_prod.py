#!/usr/bin/env python3
"""One-shot script to apply the same password reset / user creation to
production (https://vakuai.com) that we just ran in preview.

Run it AFTER you redeploy the latest code (which contains the new
``PUT /api/erp-agents/admin/users/{id}/password`` endpoint).

Usage:
    python apply_password_changes_prod.py

The script:
  1) Logs in with the current product_admin credentials.
  2) Resets ``product@digitrans.partners`` password to ``Karthikk2026$``.
  3) Creates ``karthikk@digitrans.partners`` (product_admin role) with
     password ``Karthik2030$`` — skips if it already exists.

If the old product password no longer works (you've already changed it),
edit ``CURRENT_PRODUCT_PASSWORD`` below to whatever it currently is.
"""
import sys

import requests

PROD_BASE = "https://vakuai.com/api"
CURRENT_PRODUCT_PASSWORD = "product123"   # change if already updated
NEW_PRODUCT_PASSWORD = "Karthikk2026$"
KARTHIKK_PASSWORD = "Karthik2030$"


def main() -> int:
    print(f"Logging in to {PROD_BASE} as product@digitrans.partners ...")
    r = requests.post(f"{PROD_BASE}/auth/login",
                      json={"email": "product@digitrans.partners",
                            "password": CURRENT_PRODUCT_PASSWORD},
                      timeout=15)
    if r.status_code != 200:
        print(f"❌ Login failed: HTTP {r.status_code} — {r.text}")
        return 1
    token = r.json()["token"]
    headers = {"Authorization": f"Bearer {token}",
               "Content-Type": "application/json"}

    # Find product user id
    r = requests.get(f"{PROD_BASE}/erp-agents/admin/users", headers=headers, timeout=15)
    users = r.json().get("users") or r.json()
    product_user = next((u for u in users if u["email"] == "product@digitrans.partners"), None)
    karthikk_user = next((u for u in users if u["email"] == "karthikk@digitrans.partners"), None)
    if not product_user:
        print("❌ product@digitrans.partners not found in production users list")
        return 2

    # Reset product password
    print(f"Resetting password for product@digitrans.partners (id={product_user['id']}) ...")
    r = requests.put(
        f"{PROD_BASE}/erp-agents/admin/users/{product_user['id']}/password",
        headers=headers,
        json={"password": NEW_PRODUCT_PASSWORD},
        timeout=15,
    )
    if r.status_code == 200:
        print(f"✅ Reset OK: {r.json()}")
    else:
        print(f"❌ Reset failed: HTTP {r.status_code} — {r.text}")
        return 3

    # Create / update karthikk
    if karthikk_user:
        print(f"karthikk@digitrans.partners already exists — resetting password ...")
        r = requests.put(
            f"{PROD_BASE}/erp-agents/admin/users/{karthikk_user['id']}/password",
            headers=headers,
            json={"password": KARTHIKK_PASSWORD},
            timeout=15,
        )
        if r.status_code != 200:
            print(f"❌ Reset failed: HTTP {r.status_code} — {r.text}")
            return 4
        print(f"✅ karthikk reset OK: {r.json()}")
    else:
        print("Creating karthikk@digitrans.partners (product_admin) ...")
        r = requests.post(
            f"{PROD_BASE}/erp-agents/admin/users",
            headers=headers,
            json={
                "email": "karthikk@digitrans.partners",
                "name": "Karthik K",
                "password": KARTHIKK_PASSWORD,
                "role": "product_admin",
                "company": "Digitrans Partners",
            },
            timeout=15,
        )
        if r.status_code != 200:
            print(f"❌ Create failed: HTTP {r.status_code} — {r.text}")
            return 5
        print(f"✅ karthikk created: {r.json()['user']['id']}")

    # Verification
    print("\nVerifying logins ...")
    for email, pw in (
        ("product@digitrans.partners", NEW_PRODUCT_PASSWORD),
        ("karthikk@digitrans.partners", KARTHIKK_PASSWORD),
    ):
        r = requests.post(f"{PROD_BASE}/auth/login",
                          json={"email": email, "password": pw}, timeout=15)
        ok = r.status_code == 200 and "token" in r.json()
        print(f"  {email}: {'✅ login OK' if ok else f'❌ failed HTTP {r.status_code}'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Temporary TEST_ 2nd entity for Schedule III entity-filter UI testing. Usage: python s3_entity_seed.py create|delete
import os, sys, json, requests
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
STATE = "/tmp/s3_entity_seed.json"
s = requests.Session()
r = s.post(f"{BASE}/api/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"})
r.raise_for_status()
MASHREQ = "54ced41b-cfe1-4d04-b86f-4a24ee252d35"
SRC_TB = "9ca68288-6eb1-4150-aac5-d56ca7e55f93"
if sys.argv[1] == "create":
    led = next(l for l in s.get(f"{BASE}/api/epm/ledgers").json() if l["id"] == MASHREQ)
    nl = s.post(f"{BASE}/api/epm/ledgers", json={"name": "TEST_UAE Branch", "coa_id": led["coa_id"], "currency": "AED"}).json()
    lines = s.get(f"{BASE}/api/epm/trial-balances/{SRC_TB}/lines").json()
    tbs = []
    for p in ["2026-08", "2026-09"]:
        tb = s.post(f"{BASE}/api/epm/trial-balances", json={"ledger_id": nl["id"], "period": p, "currency": "AED", "source": "manual", "lines": lines}).json()
        tbs.append(tb["id"])
    json.dump({"ledger": nl["id"], "tbs": tbs}, open(STATE, "w"))
    print("created", nl["id"], tbs, len(lines))
else:
    st = json.load(open(STATE))
    for t in st["tbs"]:
        print(s.delete(f"{BASE}/api/epm/trial-balances/{t}").json())
    print(s.delete(f"{BASE}/api/epm/ledgers/{st['ledger']}").json())

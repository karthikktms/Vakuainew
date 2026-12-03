# One-off cleanup of Consolidation backend-test data (entities TP*/TS* with TEST_ names, FY2091 records). Usage: python this.py CODE1 CODE2 ...
import os
import sys
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/consolidation"
s = requests.Session()
tok = s.post(f"{BASE_URL}/api/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"}).json()["token"]
s.headers.update({"Authorization": f"Bearer {tok}"})
codes = set(sys.argv[1:])
YEAR = "FY2091"

for d in s.get(f"{API}/dimensions/entity").json():
    if d["code"] in codes and d["name"].startswith("TEST_"):
        print("del entity", d["code"], s.delete(f"{API}/dimensions/entity/{d['id']}").status_code)
for d in s.get(f"{API}/dimensions/intercompany").json():
    if d.get("entity_code") in codes:
        print("del ic", d["code"], s.delete(f"{API}/dimensions/intercompany/{d['id']}").status_code)
for o in s.get(f"{API}/ownership").json():
    if o["entity"] in codes or o["parent_entity"] in codes:
        print("del own", o["entity"], s.delete(f"{API}/ownership/{o['id']}").status_code)
for j in s.get(f"{API}/journals", params={"year": YEAR}).json():
    if j["journal_name"].startswith("TEST_") and any(ln.get("entity") in codes for ln in j.get("lines", [])):
        if j["status"] == "posted":
            s.post(f"{API}/journals/{j['id']}/action", json={"action": "unpost"})
        print("del jv", j["journal_name"], s.post(f"{API}/journals/{j['id']}/action", json={"action": "delete"}).status_code)
for m in s.get(f"{API}/account-mapping", params={"year": YEAR}).json():
    if m["entity"] in codes:
        s.delete(f"{API}/account-mapping/{m['id']}")
for a in s.get(f"{API}/adjustments", params={"year": YEAR}).json():
    if a["entity"] in codes:
        s.delete(f"{API}/adjustments/{a['id']}")
print("done")

# Temp seed for iter41 UI tests: ZZTEST ledgers + 2026-09 TBs. Usage: python s3_iter41_ui_seed.py setup|cleanup
import os, sys, json, requests
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
STATE = "/tmp/s3_iter41_ui_state.json"
t = requests.post(f"{B}/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"}).json()
h = {"Authorization": f"Bearer {t.get('access_token') or t.get('token')}"}
MASH_SEP = "9ca68288-6eb1-4150-aac5-d56ca7e55f93"
CODES = ["992000001", "992000002"]


def setup():
    s = {"ledgers": {}, "tbs": [], "codes": CODES}
    lines = requests.get(f"{B}/epm/trial-balances/{MASH_SEP}/lines", headers=h).json()
    extra = [{"account": CODES[0], "description": "ZZTEST UI acct 1", "debit": 500.0, "credit": 0.0},
             {"account": CODES[1], "description": "ZZTEST UI acct 2", "debit": 0.0, "credit": 500.0}]
    for nm, cur in [("ZZTEST_iter41_UI_INR", "INR"), ("ZZTEST_iter41_UI_AED", "AED")]:
        lid = requests.post(f"{B}/epm/ledgers", headers=h, json={"name": nm, "currency": cur, "source": "manual"}).json()["id"]
        s["ledgers"][nm] = lid
        r = requests.post(f"{B}/epm/trial-balances", headers=h, json={"ledger_id": lid, "period": "2026-09", "source": "manual",
                                                                       "lines": lines + (extra if cur == "INR" else [])})
        s["tbs"].append(r.json()["id"])
        s["tb_" + nm] = r.json()["id"]
    json.dump(s, open(STATE, "w"))
    print(json.dumps(s))


def cleanup():
    s = json.load(open(STATE))
    for m in requests.get(f"{B}/epbcs/fin-reports/mapping?format_type=ind_as", headers=h).json():
        if m["account_code"] in s["codes"]:
            print("del map", m["account_code"], requests.delete(f"{B}/epbcs/fin-reports/mapping/{m['id']}", headers=h).status_code)
    for tb in s["tbs"]:
        print("del tb", requests.delete(f"{B}/epm/trial-balances/{tb}", headers=h).status_code)
    for lid in s["ledgers"].values():
        print("del ledger", requests.delete(f"{B}/epm/ledgers/{lid}", headers=h).status_code)


{"setup": setup, "cleanup": cleanup}[sys.argv[1]]()

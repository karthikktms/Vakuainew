# Schedule III focused re-test (movement math, ledger create, consolidation, exports). Usage: python s3_retest_api.py run|cleanup
import os, sys, json, io, requests
from openpyxl import load_workbook
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
STATE = "/tmp/s3_retest_state.json"
s = requests.Session()
s.post(f"{BASE}/api/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"}).raise_for_status()
R = []
def chk(name, cond, info=""):
    R.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name, info)

def run():
    st = {"ledgers": [], "tbs": []}
    leds = s.get(f"{BASE}/api/epm/ledgers").json()
    mash = next(l for l in leds if l["name"] == "Mashreq MGN India PRL")
    tbs = [t for t in s.get(f"{BASE}/api/epm/trial-balances").json() if t["ledger_id"] == mash["id"]]
    print("Mashreq currency", mash.get("currency"), "TBs", sorted(t["period"] for t in tbs))
    sep = next(t for t in tbs if t["period"] == "2026-09"); aug = next(t for t in tbs if t["period"] == "2026-08")
    # --- Movement math
    bs_sep = s.post(f"{BASE}/api/epbcs/fin-reports/balance-sheet", json={"format_type": "ind_as", "tb_id": sep["id"]}).json()
    bs_aug = s.post(f"{BASE}/api/epbcs/fin-reports/balance-sheet", json={"format_type": "ind_as", "tb_id": aug["id"]}).json()
    chk("BS has_movement", bs_sep["has_movement"], bs_sep.get("movement_tb", {}).get("period"))
    for gs, ga in zip(bs_sep["grand_totals"], bs_aug["grand_totals"]):
        exp = round(gs["amount"] - ga["amount"], 2)
        chk(f"grand movement {gs['label']}", abs((gs["movement"] or 0) - exp) < 0.02, f"shown={gs['movement']} expected={exp} sep={gs['amount']} aug={ga['amount']}")
    aug_rows = {r["key"]: r["amount"] for sec in bs_aug["sections"] for r in sec["rows"]}
    bad = [(r["key"], r["movement"], round(r["amount"] - aug_rows.get(r["key"], 0), 2)) for sec in bs_sep["sections"] for r in sec["rows"]
           if abs(r["movement"] - round(r["amount"] - aug_rows.get(r["key"], 0), 2)) > 0.02]
    chk("all row movements == Sep-Aug", not bad, bad[:5])
    sec_bad = [s_["key"] for s_ in bs_sep["sections"] if abs(s_["movement_total"] - sum(r["movement"] for r in s_["rows"])) > 0.05]
    chk("section movement_total == sum rows", not sec_bad, sec_bad)
    for sec in bs_sep["sections"]:
        for r in sec["rows"]:
            if any(k in r["label"].lower() for k in ["provision", "cash and cash"]):
                print("   ROW", sec["label"], "|", r["label"], r["amount"], "mov", r["movement"])
    # P&L movement
    pl = s.post(f"{BASE}/api/epbcs/fin-reports/profit-loss", json={"format_type": "ind_as", "tb_ids": [sep["id"]]}).json()
    pla = s.post(f"{BASE}/api/epbcs/fin-reports/profit-loss", json={"format_type": "ind_as", "tb_ids": [aug["id"]]}).json()
    for gs, ga in zip(pl["grand_totals"], pla["grand_totals"]):
        exp = round(gs["amount"] - ga["amount"], 2)
        chk(f"P&L grand movement {gs['label']}", abs((gs["movement"] or 0) - exp) < 0.02, f"shown={gs['movement']} exp={exp}")
    # --- Ledger create without coa_id
    lines = s.get(f"{BASE}/api/epm/trial-balances/{sep['id']}/lines").json()
    cur = mash.get("currency") or "INR"
    other = "AED" if cur != "AED" else "USD"
    ids = {}
    for nm, c in [("TEST_S3RT_A", cur), ("TEST_S3RT_B", cur), ("TEST_S3RT_FX", other)]:
        r = s.post(f"{BASE}/api/epm/ledgers", json={"name": nm, "currency": c})
        chk(f"create ledger {nm} no coa_id", r.status_code == 200, r.status_code)
        if r.status_code == 200:
            ids[nm] = r.json()["id"]; st["ledgers"].append(ids[nm])
    json.dump(st, open(STATE, "w"))
    chk("new ledgers in /epm/ledgers", all(i in [l["id"] for l in s.get(f"{BASE}/api/epm/ledgers").json()] for i in ids.values()))
    # TB for A and FX (2026-09); B also 2026-09
    for nm in ids:
        r = s.post(f"{BASE}/api/epm/trial-balances", json={"ledger_id": ids[nm], "period": "2026-09", "source": "manual", "lines": lines})
        chk(f"TB create {nm}", r.status_code == 200, r.status_code)
        if r.status_code == 200: st["tbs"].append(r.json()["id"])
    json.dump(st, open(STATE, "w"))
    single = s.post(f"{BASE}/api/epbcs/fin-reports/balance-sheet", json={"format_type": "ind_as", "tb_id": st["tbs"][0]}).json()
    sg = {g["label"]: g["amount"] for g in single["grand_totals"]}
    # --- Consolidation same currency
    r = s.post(f"{BASE}/api/epbcs/fin-reports/consolidated-balance-sheet", json={"format_type": "ind_as", "ledger_ids": [ids["TEST_S3RT_A"], ids["TEST_S3RT_B"]], "period": "2026-09", "target_currency": cur})
    chk("consol BS same ccy 200", r.status_code == 200, r.text[:200])
    if r.ok:
        for g in r.json()["grand_totals"]:
            chk(f"consol {g['label']} == 2x single", abs(g["amount"] - 2 * sg[g["label"]]) < 0.05, f"{g['amount']} vs {2*sg[g['label']]}")
        print("   ledger_name:", r.json()["tb"]["ledger_name"])
    # duplicate
    r = s.post(f"{BASE}/api/epbcs/fin-reports/consolidated-balance-sheet", json={"format_type": "ind_as", "ledger_ids": [ids["TEST_S3RT_A"], ids["TEST_S3RT_A"]], "period": "2026-09", "target_currency": cur})
    chk("dup ledger -> 400 distinct msg", r.status_code == 400 and "distinct" in r.text, r.text)
    r = s.post(f"{BASE}/api/epbcs/fin-reports/consolidated-profit-loss", json={"format_type": "ind_as", "ledger_ids": [ids["TEST_S3RT_A"], ids["TEST_S3RT_A"]], "periods": ["2026-09"], "target_currency": cur})
    chk("dup ledger P&L -> 400", r.status_code == 400 and "distinct" in r.text, r.text)
    # different ccy no fx
    r = s.post(f"{BASE}/api/epbcs/fin-reports/consolidated-balance-sheet", json={"format_type": "ind_as", "ledger_ids": [ids["TEST_S3RT_A"], ids["TEST_S3RT_FX"]], "period": "2026-09", "target_currency": cur})
    chk("diff ccy no FX -> 400", r.status_code == 400 and "FX" in r.text, r.text)
    r = s.post(f"{BASE}/api/epbcs/fin-reports/consolidated-balance-sheet", json={"format_type": "ind_as", "ledger_ids": [ids["TEST_S3RT_A"], ids["TEST_S3RT_FX"]], "period": "2026-09", "target_currency": cur, "fx_rates": {other: 2.5}})
    chk("diff ccy FX 200", r.status_code == 200, r.text[:200])
    if r.ok:
        for g in r.json()["grand_totals"]:
            chk(f"FX consol {g['label']} == 3.5x", abs(g["amount"] - 3.5 * sg[g["label"]]) < 0.1, f"{g['amount']} vs {3.5*sg[g['label']]}")
    r = s.post(f"{BASE}/api/epbcs/fin-reports/consolidated-profit-loss", json={"format_type": "standard", "ledger_ids": [ids["TEST_S3RT_A"], ids["TEST_S3RT_FX"]], "periods": ["2026-09"], "target_currency": cur, "fx_rates": {other: 2.5}})
    chk("consol P&L FX 200", r.status_code == 200, r.text[:200])
    # --- Exports
    r = s.get(f"{BASE}/api/epbcs/fin-reports/balance-sheet/export", params={"format_type": "ind_as", "tb_id": sep["id"]})
    chk("BS export 200", r.status_code == 200, r.status_code)
    hdr = lambda c: [str(x) for row in load_workbook(io.BytesIO(c)).active.iter_rows(max_row=12, values_only=True) for x in row if x]
    if r.ok:
        h = hdr(r.content); chk("BS export Comparative+Movement headers", any("Comparative" in x for x in h) and any("Movement" in x for x in h), [x for x in h if "ompar" in x or "ovem" in x])
    # BS export for new TEST ledger (no comparative/movement)
    r = s.get(f"{BASE}/api/epbcs/fin-reports/balance-sheet/export", params={"format_type": "ind_as", "tb_id": st["tbs"][0]})
    if r.ok:
        h = hdr(r.content); chk("BS export (no siblings) still has Comparative header", any("Comparative" in x for x in h), "")
    scheds = s.get(f"{BASE}/api/epbcs/fin-reports/schedules", params={"format_type": "ind_as"}).json()
    sk = (scheds[0] if isinstance(scheds, list) else (scheds.get("schedules") or [{}])[0])
    sk = sk.get("key") or sk.get("schedule_key")
    r = s.get(f"{BASE}/api/epbcs/fin-reports/schedule-detail/export", params={"format_type": "ind_as", "schedule_key": sk, "closing_tb_id": sep["id"], "opening_tb_id": aug["id"]})
    chk("schedule-detail export 200", r.status_code == 200, f"{sk} {r.status_code} {r.text[:150] if not r.ok else ''}")
    if r.ok:
        h = hdr(r.content); chk("sched export Comparative header", any("Comparative" in x for x in h), h[:15])
    pr = s.get(f"{BASE}/api/epbcs/fin-reports/profit-loss/export", params={"format_type": "ind_as", "tb_ids": sep["id"]})
    chk("P&L export 200", pr.status_code == 200, pr.status_code)
    print(f"\n{sum(p for _, p in R)}/{len(R)} passed")

def cleanup():
    st = json.load(open(STATE))
    for t in st["tbs"]: print(s.delete(f"{BASE}/api/epm/trial-balances/{t}").status_code)
    for l in st["ledgers"]: print(s.delete(f"{BASE}/api/epm/ledgers/{l}").status_code)

run() if sys.argv[1] == "run" else cleanup()

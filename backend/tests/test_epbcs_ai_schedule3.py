# EPBCS AI Assistant x Schedule III integration (iteration 37)
# Covers: AI chat engine stability (Claude fallback after Qwen key unset), Schedule III READ tools
# (list TBs, unmapped, schedule detail, BS/P&L) answer accuracy, propose_schedule3_mapping -> confirm
# -> mapping persisted with sub_category, dismiss, and regression of a pre-existing tool (get_context).
import os
import re

import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
CSV = (
    "account,account_name,debit,credit\n"
    "TAI101,TEST AI Share Capital,0,200000\n"
    "TAI102,TEST AI Trade Payables,0,50000\n"
    "TAI103,TEST AI Cash,120000,0\n"
    "TAI104,TEST AI Receivable A,45000,0\n"
    "TAI105,TEST AI Receivable B,35000,0\n"
    "TAI106,TEST AI Revenue,0,90000\n"
    "TAI107,TEST AI Salaries,60000,0\n"
    "TAI108,TEST AI Rent,80000,0\n"
)
PRE_MAP = {"TAI101": "share_capital", "TAI102": "trade_payables",
           "TAI103": "cash_and_bank", "TAI106": "revenue_operations"}
TIMEOUT = 240


def _nums(text):
    return {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{BASE}/auth/login", json={"email": "admin@digitrans.partners", "password": "Karthik2030$"})
    if r.status_code != 200:
        pytest.skip("login failed")
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def st(h):
    s = {"tb_ids": [], "map_ids": [], "sessions": [], "engines": [], "proposal_ids": []}
    ls = requests.get(f"{BASE}/epm/ledgers", headers=h).json()
    led = ([l for l in ls if l["name"] == "MHI Ledger"] or ls)[0]
    r = requests.post(f"{BASE}/epbcs/fin-reports/tb-quick-upload", headers=h,
                      files={"file": ("tb.csv", CSV, "text/csv")},
                      data={"ledger_id": led["id"], "period": "2026-11", "currency": ""})
    assert r.status_code == 200, r.text
    s["tb"] = r.json()
    s["tb_ids"].append(r.json()["id"])
    for code, line in PRE_MAP.items():
        m = requests.post(f"{BASE}/epbcs/fin-reports/mapping", headers=h,
                          json={"account_code": code, "account_name": f"TEST {code}", "line_key": line,
                                "format_type": "standard"})
        assert m.status_code == 200, m.text
        s["map_ids"].append(m.json()["id"])
    yield s
    for r in requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json():
        if r["account_code"].startswith("TAI1"):
            requests.delete(f"{BASE}/epbcs/fin-reports/mapping/{r['id']}", headers=h)
    for tid in s["tb_ids"]:
        requests.delete(f"{BASE}/epm/trial-balances/{tid}", headers=h)
    print("ENGINES:", s["engines"], "SESSIONS:", s["sessions"])


def _chat(h, st, msg, sid=""):
    r = requests.post(f"{BASE}/epbcs/ai/chat", headers=h, json={"message": msg, "session_id": sid}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    d = r.json()
    st["sessions"].append(d["session_id"])
    st["engines"].append(d.get("engine"))
    assert "AI model request failed" not in d["reply"], d["reply"]
    assert "tool-call limit" not in d["reply"], d["reply"]
    print(f"\nQ: {msg}\nA[{d.get('engine')!r}]: {d['reply'][:600]}\nP: {d.get('proposals')}")
    return d


def test_list_trial_balances(h, st):
    d = _chat(h, st, "What trial balances are available for Schedule III reporting? Give me their ids and periods.")
    assert "2026-11" in d["reply"] or st["tb"]["id"] in d["reply"]
    assert d["proposals"] == []


def test_propose_mapping_and_confirm(h, st):
    d = _chat(h, st, f"On trial balance {st['tb']['id']}, map account TAI104 and account TAI105 to the Trade "
                     "Receivables line in the standard Schedule III format with sub_category 'TEST AI Group'.")
    props = [p for p in d["proposals"] if p["kind"] == "schedule3_mapping"]
    assert len(props) == 2, d["proposals"]
    # not applied before confirmation
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    assert not any(r["account_code"] in ("TAI104", "TAI105") for r in rows)
    for p in props:
        assert p["status"] == "pending"
        c = requests.post(f"{BASE}/epbcs/ai/confirm", headers=h, json={"proposal_id": p["id"]})
        assert c.status_code == 200, c.text
        assert c.json()["status"] == "applied"
        st["proposal_ids"].append(p["id"])
    # double confirm -> 400
    assert requests.post(f"{BASE}/epbcs/ai/confirm", headers=h,
                         json={"proposal_id": props[0]["id"]}).status_code == 400
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    got = {r["account_code"]: r for r in rows if r["account_code"] in ("TAI104", "TAI105")}
    assert set(got) == {"TAI104", "TAI105"}
    for r in got.values():
        assert r["line_key"] == "trade_receivables"
        assert r["sub_category"] == "TEST AI Group"


def test_trade_receivables_schedule(h, st):
    rest = requests.post(f"{BASE}/epbcs/fin-reports/schedule-detail", headers=h,
                         json={"schedule_key": "trade_receivables", "format_type": "standard",
                               "closing_tb_id": st["tb"]["id"]})
    print("REST schedule:", rest.status_code, rest.text[:400])
    d = _chat(h, st, f"What is the total of the Trade Receivables supporting schedule (closing balance only, "
                     f"standard format) for trial balance {st['tb']['id']}? Break it down by sub-category.")
    assert 80000.0 in _nums(d["reply"]), d["reply"]


def test_unmapped_count(h, st):
    rest = requests.get(f"{BASE}/epbcs/fin-reports/unmapped?tb_id={st['tb']['id']}&format_type=standard",
                        headers=h).json()
    print("REST unmapped:", rest)
    d = _chat(h, st, "How many GL accounts are unmapped on the latest Trial Balance for the standard format? "
                     "List the account codes.")
    assert "TAI107" in d["reply"] and "TAI108" in d["reply"], d["reply"]
    assert "TAI104" not in d["reply"] or "mapped" in d["reply"].lower()


def test_balance_sheet_and_pl(h, st):
    bs = requests.post(f"{BASE}/epbcs/fin-reports/balance-sheet", headers=h,
                       json={"tb_id": st["tb"]["id"], "format_type": "standard"}).json()
    pl = requests.post(f"{BASE}/epbcs/fin-reports/profit-loss", headers=h,
                       json={"tb_ids": [st["tb"]["id"]], "format_type": "standard"}).json()
    print("REST BS totals:", {k: v for k, v in bs.items() if k != "sections"})
    print("REST PL totals:", {k: v for k, v in pl.items() if k != "sections"})
    st["bs"], st["pl"] = bs, pl
    d = _chat(h, st, f"Generate the standard Schedule III Balance Sheet and Profit & Loss for trial balance "
                     f"{st['tb']['id']}. State total assets, total equity+liabilities, total revenue, total "
                     "expenses and profit/loss.")
    n = _nums(d["reply"])
    # Mapped: assets 120000 cash + 80000 TR = 200000 ; revenue 90000
    assert 200000.0 in n, d["reply"]
    assert 90000.0 in n, d["reply"]


def test_dismiss_flow(h, st):
    d = _chat(h, st, "Propose mapping account TAI107 to Employee Benefits Expense in the standard "
                     "Schedule III format.")
    props = [p for p in d["proposals"] if p["kind"] == "schedule3_mapping"]
    assert len(props) >= 1, d["proposals"]
    r = requests.post(f"{BASE}/epbcs/ai/dismiss", headers=h, json={"proposal_id": props[0]["id"]})
    assert r.status_code == 200 and r.json()["status"] == "dismissed"
    rows = requests.get(f"{BASE}/epbcs/fin-reports/mapping?format_type=standard", headers=h).json()
    assert not any(r["account_code"] == "TAI107" for r in rows)
    assert requests.post(f"{BASE}/epbcs/ai/confirm", headers=h,
                         json={"proposal_id": props[0]["id"]}).status_code == 400


def test_regression_get_context(h, st):
    ctx = requests.get(f"{BASE}/epbcs/settings", headers=h)
    print("settings:", ctx.status_code, ctx.text[:300])
    d = _chat(h, st, "What is my current budget cycle and base currency?")
    assert d["proposals"] == []
    if ctx.status_code == 200:
        cur = (ctx.json().get("base_currency") or ctx.json().get("currency") or "")
        if cur:
            assert cur in d["reply"], d["reply"]


def test_regression_master_proposal(h, st):
    d = _chat(h, st, "Create a new Department member with code TESTAIDEPT and name 'TEST AI Dept'. "
                     "Just propose it, I'll confirm.")
    assert len(d["proposals"]) >= 1, d["reply"]
    for p in d["proposals"]:
        requests.post(f"{BASE}/epbcs/ai/dismiss", headers=h, json={"proposal_id": p["id"]})


def test_engine_consistent(st):
    # Qwen key unset -> all turns must run on the Claude path (engine '' per epbcs_ai.run_agent)
    assert st["engines"], "no chat turns ran"
    assert all(e != "qwen" for e in st["engines"]), st["engines"]

# Financial Analyzer module tests (settings, analysis, AI insights, Oracle reconcile/drilldown, TB upload)
import io
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "admin@digitrans.partners", "password": "Karthik2030$"}
LEDGER_NAME = "Mashreq MGN India PRL"


@pytest.fixture(scope="module")
def s():
    sess = requests.Session()
    r = sess.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    sess.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return sess


@pytest.fixture(scope="module")
def ledger(s):
    ls = s.get(f"{BASE_URL}/api/epm/ledgers").json()
    led = next((l for l in ls if l["name"] == LEDGER_NAME), None)
    if not led:
        pytest.skip("ledger missing")
    return led


@pytest.fixture(scope="module")
def tbs(s, ledger):
    all_tbs = s.get(f"{BASE_URL}/api/epm/trial-balances").json()
    return {t["period"]: t for t in all_tbs if t["ledger_id"] == ledger["id"]}


@pytest.fixture(scope="module")
def sep_tb(tbs):
    if "2026-09" not in tbs:
        pytest.skip("no 2026-09 TB")
    return tbs["2026-09"]


@pytest.fixture(scope="module")
def analysis(s, sep_tb):
    r = s.post(f"{BASE_URL}/api/fin-analyzer/analysis", json={"tb_id": sep_tb["id"], "format_type": "ind_as"})
    assert r.status_code == 200, r.text
    return r.json()


# --- Settings
class TestSettings:
    def test_get_save_restore(self, s):
        orig = s.get(f"{BASE_URL}/api/fin-analyzer/settings")
        assert orig.status_code == 200
        o = orig.json()
        assert "_id" not in o
        r = s.post(f"{BASE_URL}/api/fin-analyzer/settings",
                   json={"ledger_name": "Vision Operations USA", "currency": "usd", "coa_segments": 5, "account_segment_position": 3})
        assert r.status_code == 200
        assert r.json()["currency"] == "USD"
        g = s.get(f"{BASE_URL}/api/fin-analyzer/settings").json()
        assert g["ledger_name"] == "Vision Operations USA"
        # restore original (if one existed)
        if o.get("ledger_name"):
            s.post(f"{BASE_URL}/api/fin-analyzer/settings", json=o)

    def test_invalid_segments_not_500(self, s):
        orig = s.get(f"{BASE_URL}/api/fin-analyzer/settings").json()
        r = s.post(f"{BASE_URL}/api/fin-analyzer/settings", json={"ledger_name": "X", "coa_segments": "abc"})
        s.post(f"{BASE_URL}/api/fin-analyzer/settings", json=orig)
        assert r.status_code in (400, 422), f"got {r.status_code}"

    def test_unauth(self):
        r = requests.get(f"{BASE_URL}/api/fin-analyzer/settings")
        assert r.status_code == 401


# --- Analysis
class TestAnalysis:
    def test_grand_totals(self, analysis):
        labels = [g["label"] for g in analysis["balance_sheet"]["grand_totals"]]
        assert "Total Assets" in labels
        assert len(analysis["profit_loss"]["grand_totals"]) > 0

    def test_ratios_ind_as(self, analysis):
        r = {x["key"]: x for x in analysis["ratios"]}
        for k in ["net_margin", "roa", "current_ratio", "working_capital", "debt_to_equity", "equity_ratio", "roe"]:
            assert k in r
            assert r[k]["value"] is not None, k
        print("current_ratio", r["current_ratio"]["value"], "d/e", r["debt_to_equity"]["value"])
        assert abs(r["current_ratio"]["value"] - 7.24) < 0.05
        assert abs(r["debt_to_equity"]["value"] - 0.25) < 0.02

    def test_variance_empty_no_prior_year(self, analysis):
        assert analysis["comparative_tb"] is None
        assert analysis["variance"]["balance_sheet"] == []

    def test_movement_non_empty(self, analysis):
        assert analysis["movement_tb"] is not None
        assert analysis["movement_tb"]["period"] == "2026-08"
        assert len(analysis["movement"]["balance_sheet"]) > 0

    def test_banking_format_unavailable_card(self, s, sep_tb):
        r = s.post(f"{BASE_URL}/api/fin-analyzer/analysis", json={"tb_id": sep_tb["id"], "format_type": "banking"})
        assert r.status_code == 200
        keys = [x["key"] for x in r.json()["ratios"]]
        assert "liquidity_leverage" in keys

    def test_bad_inputs(self, s):
        assert s.post(f"{BASE_URL}/api/fin-analyzer/analysis", json={"format_type": "ind_as"}).status_code == 400
        assert s.post(f"{BASE_URL}/api/fin-analyzer/analysis", json={"tb_id": "nope", "format_type": "ind_as"}).status_code == 404
        assert s.post(f"{BASE_URL}/api/fin-analyzer/analysis", json={"tb_id": "nope", "format_type": "zzz"}).status_code == 400


# --- AI insights
class TestAI:
    def test_ai_narrative(self, s, analysis):
        r = s.post(f"{BASE_URL}/api/fin-analyzer/ai-insights", json={"analysis": analysis}, timeout=90)
        assert r.status_code == 200, r.text
        n = r.json()["narrative"]
        assert isinstance(n, str) and len(n) > 100
        print("NARRATIVE:", n[:400])


# --- Oracle (demo creds 401 -> expect clean 400)
class TestOracle:
    def test_drilldown_clean_400(self, s):
        r = s.post(f"{BASE_URL}/api/fin-analyzer/journal-drilldown", json={"account_code": "201020004", "period": "2026-09"}, timeout=60)
        print(r.status_code, r.text)
        assert r.status_code == 400
        assert "Oracle" in r.json()["detail"]

    def test_drilldown_missing(self, s):
        r = s.post(f"{BASE_URL}/api/fin-analyzer/journal-drilldown", json={})
        assert r.status_code == 400

    def test_drilldown_bad_period_not_500(self, s):
        r = s.post(f"{BASE_URL}/api/fin-analyzer/journal-drilldown", json={"account_code": "1", "period": "Sep"}, timeout=60)
        assert r.status_code != 500, r.text

    def test_reconcile_clean_400(self, s, sep_tb):
        settings = s.get(f"{BASE_URL}/api/fin-analyzer/settings").json()
        if not settings.get("ledger_name"):
            s.post(f"{BASE_URL}/api/fin-analyzer/settings", json={"ledger_name": "Vision Operations USA", "currency": "USD"})
        r = s.post(f"{BASE_URL}/api/fin-analyzer/reconcile", json={"tb_id": sep_tb["id"], "format_type": "ind_as"}, timeout=120)
        print(r.status_code, r.text[:300])
        assert r.status_code == 400
        assert "Oracle" in r.json()["detail"]


# --- Upload external monthly data (TEST TB cleaned up by id)
class TestUpload:
    def _up(self, s, ledger, tb_type):
        csv = "account,account_name,debit,credit\nTEST_9999001,TEST cash,1000,0\nTEST_9999002,TEST equity,0,1000\n"
        return s.post(f"{BASE_URL}/api/epbcs/fin-reports/tb-quick-upload",
                      files={"file": ("TEST_tb.csv", io.BytesIO(csv.encode()), "text/csv")},
                      data={"ledger_id": ledger["id"], "period": "2099-10", "currency": "INR", "tb_type": tb_type})

    def test_upload_monthly_and_cleanup(self, s, ledger):
        r = self._up(s, ledger, "period")
        assert r.status_code == 200, r.text
        tb = r.json()
        try:
            assert tb["balanced"] is True and tb["line_count"] == 2
            ids = [t["id"] for t in s.get(f"{BASE_URL}/api/epm/trial-balances").json()]
            assert tb["id"] in ids
        finally:
            s.delete(f"{BASE_URL}/api/epm/trial-balances/{tb['id']}")

    def test_upload_opening_value_used_by_frontend(self, s, ledger):
        # FinancialAnalyzerPage sends tb_type='opening' for "Opening Balance (one-time)"
        r = self._up(s, ledger, "opening")
        if r.status_code == 200:
            s.delete(f"{BASE_URL}/api/epm/trial-balances/{r.json()['id']}")
        assert r.status_code == 200, f"frontend 'opening' value rejected: {r.text}"

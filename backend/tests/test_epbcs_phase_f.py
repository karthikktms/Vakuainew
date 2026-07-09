"""Phase F tests: EPBCS approval workflow state machine + ownership edit locking + item comments."""
import os
import time
import uuid
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "https://repo-loader-54.preview.emergentagent.com").rstrip("/")
API = f"{BASE}/api"

ADMIN = ("admin@digitrans.partners", "admin123")
PRODUCT = ("product@digitrans.partners", "Karthikk2026$")

POV = {"entity": "E200", "division": "D20", "scenario": "BUD", "version": "V2"}
POV_FULL = {**POV, "cost_centre": "", "currency": ""}
SECTION = "revenue"
TENANT = "co:vakuai"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    return r.json()["token"]


def _hdr(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


def _action(tok, **kwargs):
    body = {"section": SECTION, "pov": POV, **kwargs}
    return requests.post(f"{API}/epbcs/approvals/action", json=body, headers=_hdr(tok), timeout=30)


def _status(tok, section=SECTION, pov=POV):
    r = requests.post(f"{API}/epbcs/approvals/list", json={"pov": pov}, headers=_hdr(tok), timeout=30)
    assert r.status_code == 200
    for a in r.json()["approvals"]:
        if a["section"] == section:
            return a
    return None


# ---- pytest fixtures / cleanup helpers ----
import pytest
from pymongo import MongoClient

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "treasury_db")
_mongo = MongoClient(MONGO_URL)[DB_NAME]

TEST_USER_EMAIL = f"test_preparer_{uuid.uuid4().hex[:6]}@vakuai.example.com"
TEST_USER_PW = "Preparer123!"
THIRD_EMAIL = f"test_third_{uuid.uuid4().hex[:6]}@vakuai.example.com"


@pytest.fixture(scope="module")
def admin_tok():
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def preparer_setup(admin_tok):
    # register non-admin user in same tenant (company=Vakuai)
    for email in (TEST_USER_EMAIL, THIRD_EMAIL):
        r = requests.post(f"{API}/auth/register", json={
            "email": email, "password": TEST_USER_PW, "name": "Test Preparer", "company": "Vakuai"}, timeout=30)
        assert r.status_code in (200, 400), r.text
    # grant epbcs preparer role to TEST_USER_EMAIL only
    _mongo.epbcs_user_roles.update_one(
        {"tenant_id": TENANT, "user_email": TEST_USER_EMAIL},
        {"$set": {"tenant_id": TENANT, "user_email": TEST_USER_EMAIL, "epbcs_role": "preparer"}},
        upsert=True)
    _mongo.epbcs_user_roles.update_one(
        {"tenant_id": TENANT, "user_email": THIRD_EMAIL},
        {"$set": {"tenant_id": TENANT, "user_email": THIRD_EMAIL, "epbcs_role": "preparer"}},
        upsert=True)
    tok = _login(TEST_USER_EMAIL, TEST_USER_PW)
    tok3 = _login(THIRD_EMAIL, TEST_USER_PW)
    yield {"email": TEST_USER_EMAIL, "token": tok, "third_email": THIRD_EMAIL, "third_token": tok3}
    _mongo.epbcs_user_roles.delete_many({"user_email": {"$in": [TEST_USER_EMAIL, THIRD_EMAIL]}})
    _mongo.users.delete_many({"email": {"$in": [TEST_USER_EMAIL, THIRD_EMAIL]}})


@pytest.fixture(autouse=True)
def cleanup_approvals():
    """Reset approvals doc for the isolated POV before/after each test."""
    pk = "|".join(POV.get(k, "") for k in ("entity", "division", "scenario", "version"))
    _mongo.epbcs_approvals.delete_many({"tenant_id": TENANT, "pov_key": pk})
    yield
    _mongo.epbcs_approvals.delete_many({"tenant_id": TENANT, "pov_key": pk})
    _mongo.epbcs_budget_lines.delete_many({"tenant_id": TENANT, "pov.entity": "E200"})


# ---------------- state machine tests ----------------

class TestWorkflowStateMachine:
    def test_01_initial_draft(self, admin_tok):
        s = _status(admin_tok)
        assert s and s["status"] == "draft"

    def test_02_promote_from_draft_400(self, admin_tok):
        r = _action(admin_tok, action="promote")
        assert r.status_code == 400
        assert "take ownership" in r.text.lower() or "promote" in r.text.lower()

    def test_03_take_ownership(self, admin_tok):
        r = _action(admin_tok, action="take_ownership")
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "first_pass"
        s = _status(admin_tok)
        assert s["status"] == "first_pass"
        assert s["owner"].lower() == ADMIN[0]

    def test_04_clarify_with_assignee(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        r = _action(admin_tok, action="clarify", assignee=PRODUCT[0])
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "awaiting_clarification"
        s = _status(admin_tok)
        assert s["status"] == "awaiting_clarification"
        assert s.get("clarification_assignee", "").lower() == PRODUCT[0]

    def test_05_clarify_without_assignee_400(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        r = _action(admin_tok, action="clarify")
        assert r.status_code == 400
        assert "assignee" in r.text.lower()

    def test_06_promote_from_awaiting_clears_clarification(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        _action(admin_tok, action="clarify", assignee=PRODUCT[0])
        r = _action(admin_tok, action="promote")
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "first_pass"
        s = _status(admin_tok)
        assert s["status"] == "first_pass"
        assert not s.get("clarification_assignee")

    def test_07_promote_from_first_pass_to_under_review(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        r = _action(admin_tok, action="promote")
        assert r.status_code == 200
        assert r.json()["status"] == "under_review"

    def test_08_reject_goes_to_first_pass_not_rejected(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        _action(admin_tok, action="promote")
        r = _action(admin_tok, action="reject")
        assert r.status_code == 200
        assert r.json()["status"] == "first_pass"

    def test_09_approve_only_from_under_review(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        # approve from first_pass -> 400
        r = _action(admin_tok, action="approve")
        assert r.status_code == 400
        _action(admin_tok, action="promote")
        r = _action(admin_tok, action="approve")
        assert r.status_code == 200
        assert r.json()["status"] == "approved"

    def test_10_edit_locked_when_approved(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        _action(admin_tok, action="promote")
        _action(admin_tok, action="approve")
        r = requests.post(f"{API}/epbcs/budget-line", headers=_hdr(admin_tok), timeout=30, json={
            "form": "revenue_other", "pov": POV_FULL, "code": "40900", "method": "manual", "values": {}})
        assert r.status_code == 423, f"expected 423 got {r.status_code} {r.text}"

    def test_11_edit_locked_when_under_review(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        _action(admin_tok, action="promote")
        r = requests.post(f"{API}/epbcs/budget-line", headers=_hdr(admin_tok), timeout=30, json={
            "form": "revenue_other", "pov": POV_FULL, "code": "40900", "method": "manual", "values": {}})
        assert r.status_code == 423

    def test_12_reopen_admin_only(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        _action(admin_tok, action="promote")
        _action(admin_tok, action="approve")
        r = _action(admin_tok, action="reopen")
        assert r.status_code == 200
        assert r.json()["status"] == "first_pass"

    def test_13_legacy_alias_assign_and_submit(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        r = _action(admin_tok, action="assign", assignee=PRODUCT[0])
        assert r.status_code == 200
        assert r.json()["status"] == "awaiting_clarification"
        _action(admin_tok, action="promote")  # back to first_pass
        r = _action(admin_tok, action="submit")
        assert r.status_code == 200
        assert r.json()["status"] == "under_review"

    def test_14_reassign_from_first_pass(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        r = _action(admin_tok, action="reassign", assignee=PRODUCT[0])
        assert r.status_code == 200
        s = _status(admin_tok)
        assert s["owner"].lower() == PRODUCT[0]
        assert s["status"] == "first_pass"

    def test_15_reassign_from_approved_400(self, admin_tok):
        _action(admin_tok, action="take_ownership")
        _action(admin_tok, action="promote")
        _action(admin_tok, action="approve")
        r = _action(admin_tok, action="reassign", assignee=PRODUCT[0])
        assert r.status_code == 400
        assert "reopen" in r.text.lower()


# ---------------- ownership edit lock (non-admin) ----------------
class TestOwnershipEditLock:
    def test_20_non_admin_locked_by_admin_ownership(self, admin_tok, preparer_setup):
        # admin takes ownership
        _action(admin_tok, action="take_ownership")
        # non-admin preparer attempts to save budget line -> 423
        r = requests.post(f"{API}/epbcs/budget-line", headers=_hdr(preparer_setup["token"]), timeout=30, json={
            "form": "revenue_other", "pov": POV_FULL, "code": "40900", "method": "manual", "values": {}})
        assert r.status_code == 423, f"expected 423 got {r.status_code} {r.text}"
        assert "ownership" in r.text.lower() or "owner" in r.text.lower()

    def test_21_assigned_clarifier_can_edit(self, admin_tok, preparer_setup):
        _action(admin_tok, action="take_ownership")
        r = _action(admin_tok, action="clarify", assignee=preparer_setup["email"])
        assert r.status_code == 200
        # assigned preparer can save
        r = requests.post(f"{API}/epbcs/budget-line", headers=_hdr(preparer_setup["token"]), timeout=30, json={
            "form": "revenue_other", "pov": POV_FULL, "code": "40900", "method": "manual", "values": {}})
        assert r.status_code == 200, f"expected 200 got {r.status_code} {r.text}"
        # third user still blocked
        r3 = requests.post(f"{API}/epbcs/budget-line", headers=_hdr(preparer_setup["third_token"]), timeout=30, json={
            "form": "revenue_other", "pov": POV_FULL, "code": "40900", "method": "manual", "values": {}})
        assert r3.status_code == 423, f"third user should be locked, got {r3.status_code} {r3.text}"

    def test_22_promote_from_clarification_relocks(self, admin_tok, preparer_setup):
        _action(admin_tok, action="take_ownership")
        _action(admin_tok, action="clarify", assignee=preparer_setup["email"])
        _action(admin_tok, action="promote")  # back to first_pass, admin still owner
        r = requests.post(f"{API}/epbcs/budget-line", headers=_hdr(preparer_setup["token"]), timeout=30, json={
            "form": "revenue_other", "pov": POV_FULL, "code": "40900", "method": "manual", "values": {}})
        assert r.status_code == 423


# ---------------- item comments ----------------
CAPEX_POV = {"entity": "E200", "division": "D20", "scenario": "BUD", "version": "V2"}


class TestItemComments:
    @classmethod
    def teardown_class(cls):
        _mongo.epbcs_item_comments.delete_many({"tenant_id": TENANT, "item_key": {"$in": ["PRJ1", "PRJTEST"]}})

    def test_30_add_and_list_comment(self, admin_tok):
        r = requests.post(f"{API}/epbcs/comments", headers=_hdr(admin_tok), timeout=30, json={
            "section": "capex", "pov": CAPEX_POV, "item_type": "project",
            "item_key": "PRJTEST", "item_label": "Test Project", "text": "Hello world"})
        assert r.status_code == 200, r.text
        doc = r.json()
        assert doc.get("id")
        cid = doc["id"]

        # list
        r2 = requests.post(f"{API}/epbcs/comments/list", headers=_hdr(admin_tok), timeout=30, json={
            "section": "capex", "pov": CAPEX_POV})
        assert r2.status_code == 200
        data = r2.json()
        assert any(c["id"] == cid for c in data["comments"])
        assert data["counts"].get("PRJTEST", 0) >= 1

        # missing text and attachments
        r3 = requests.post(f"{API}/epbcs/comments", headers=_hdr(admin_tok), timeout=30, json={
            "section": "capex", "pov": CAPEX_POV, "item_type": "project", "item_key": "PRJTEST"})
        assert r3.status_code == 400

        # delete
        d = requests.delete(f"{API}/epbcs/comments/{cid}", headers=_hdr(admin_tok), timeout=30)
        assert d.status_code == 200
        # delete again -> 404
        d2 = requests.delete(f"{API}/epbcs/comments/{cid}", headers=_hdr(admin_tok), timeout=30)
        assert d2.status_code == 404

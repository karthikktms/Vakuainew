"""Self-service password features:
- POST /api/auth/change-password (authenticated)
- POST /api/auth/forgot-password (generic response, token creation, email attempt)
- POST /api/auth/reset-password (single-use, expiry validation)
- Regression: /api/auth/login, /api/auth/me, /api/auth/logout
"""
import os
from datetime import datetime, timedelta, timezone

import pymongo
import pytest
import requests
from dotenv import dotenv_values

_fe = dotenv_values("/app/frontend/.env")
_be = dotenv_values("/app/backend/.env")
BASE = (os.environ.get("REACT_APP_BACKEND_URL") or _fe["REACT_APP_BACKEND_URL"]).rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ.get("MONGO_URL") or _be["MONGO_URL"])[
    os.environ.get("DB_NAME") or _be["DB_NAME"]]

USER_EMAIL = "karthikk@digitrans.partners"
ORIGINAL_PW = "Karthik2000$"
TEMP_PW = "TESTpw123$"
TEMP_PW2 = "TESTpw456$"


def _login(email, password):
    return requests.post(f"{BASE}/auth/login", json={"email": email, "password": password}, timeout=30)


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _current_token():
    """Login with whichever password is currently active."""
    for pw in (ORIGINAL_PW, TEMP_PW, TEMP_PW2):
        r = _login(USER_EMAIL, pw)
        if r.status_code == 200:
            return r.json()["token"], pw
    pytest.fail("Could not log in as karthikk with any known password")


@pytest.fixture(scope="module", autouse=True)
def restore_password():
    yield
    token, pw = _current_token()
    if pw != ORIGINAL_PW:
        r = requests.post(f"{BASE}/auth/change-password",
                          json={"current_password": pw, "new_password": ORIGINAL_PW},
                          headers=_h(token), timeout=30)
        assert r.status_code == 200, f"failed to restore password: {r.text}"
    MONGO.password_reset_tokens.delete_many({"email": USER_EMAIL})


# ---------- Regression: login / me / logout ----------
class TestAuthRegression:
    def test_login_success_and_cookie(self):
        token, pw = _current_token()
        r = _login(USER_EMAIL, pw)
        assert r.status_code == 200
        data = r.json()
        assert data["user"]["email"] == USER_EMAIL
        assert "password_hash" not in data["user"]
        assert "_id" not in data["user"]
        cookie = r.cookies.get("access_token")
        assert cookie, "access_token cookie not set on login"
        raw = r.headers.get("set-cookie", "")
        assert "HttpOnly" in raw, f"cookie not httpOnly: {raw}"

    def test_login_invalid_credentials(self):
        r = _login(USER_EMAIL, "definitely-wrong-pw")
        assert r.status_code == 401

    def test_me_endpoint(self):
        token, _ = _current_token()
        r = requests.get(f"{BASE}/auth/me", headers=_h(token), timeout=30)
        assert r.status_code == 200
        assert r.json()["email"] == USER_EMAIL
        assert "password_hash" not in r.json()

    def test_me_unauthenticated(self):
        r = requests.get(f"{BASE}/auth/me", timeout=30)
        assert r.status_code == 401

    def test_logout(self):
        s = requests.Session()
        r = s.post(f"{BASE}/auth/login", json={"email": USER_EMAIL, "password": _current_token()[1]}, timeout=30)
        assert r.status_code == 200
        r2 = s.post(f"{BASE}/auth/logout", timeout=30)
        assert r2.status_code == 200
        assert r2.json().get("ok") is True

    def test_bcrypt_hash_format(self):
        doc = MONGO.users.find_one({"email": USER_EMAIL})
        assert doc and doc["password_hash"].startswith("$2b$"), doc.get("password_hash", "")[:10]


# ---------- change-password ----------
class TestChangePassword:
    def test_requires_auth(self):
        r = requests.post(f"{BASE}/auth/change-password",
                          json={"current_password": "x", "new_password": "abcdef"}, timeout=30)
        assert r.status_code == 401

    def test_wrong_current_password_rejected_and_no_change(self):
        token, pw = _current_token()
        before = MONGO.users.find_one({"email": USER_EMAIL})["password_hash"]
        r = requests.post(f"{BASE}/auth/change-password",
                          json={"current_password": "wrong-current", "new_password": TEMP_PW},
                          headers=_h(token), timeout=30)
        assert r.status_code == 401, r.text
        after = MONGO.users.find_one({"email": USER_EMAIL})["password_hash"]
        assert before == after, "password hash changed despite wrong current password"
        assert _login(USER_EMAIL, pw).status_code == 200

    def test_short_new_password_rejected(self):
        token, pw = _current_token()
        r = requests.post(f"{BASE}/auth/change-password",
                          json={"current_password": pw, "new_password": "abc"},
                          headers=_h(token), timeout=30)
        assert r.status_code == 400, r.text
        assert _login(USER_EMAIL, pw).status_code == 200

    def test_change_password_success_and_old_password_invalid(self):
        token, pw = _current_token()
        r = requests.post(f"{BASE}/auth/change-password",
                          json={"current_password": pw, "new_password": TEMP_PW},
                          headers=_h(token), timeout=30)
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is True
        assert _login(USER_EMAIL, TEMP_PW).status_code == 200
        assert _login(USER_EMAIL, pw).status_code == 401, "old password still works"
        # restore
        t2 = _login(USER_EMAIL, TEMP_PW).json()["token"]
        r3 = requests.post(f"{BASE}/auth/change-password",
                           json={"current_password": TEMP_PW, "new_password": ORIGINAL_PW},
                           headers=_h(t2), timeout=30)
        assert r3.status_code == 200


# ---------- forgot-password ----------
class TestForgotPassword:
    def test_existing_email_creates_token(self):
        MONGO.password_reset_tokens.delete_many({"email": USER_EMAIL})
        r = requests.post(f"{BASE}/auth/forgot-password", json={"email": USER_EMAIL}, timeout=60)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("ok") is True
        rec = MONGO.password_reset_tokens.find_one({"email": USER_EMAIL})
        assert rec, "no reset token record created"
        assert rec["used"] is False
        exp = datetime.fromisoformat(rec["expires_at"])
        delta = exp - datetime.now(timezone.utc)
        assert timedelta(minutes=50) < delta <= timedelta(hours=1, minutes=1), str(delta)

    def test_nonexistent_email_same_generic_response(self):
        r1 = requests.post(f"{BASE}/auth/forgot-password", json={"email": USER_EMAIL}, timeout=60)
        r2 = requests.post(f"{BASE}/auth/forgot-password",
                           json={"email": "no-such-user-qa@digitrans.partners"}, timeout=60)
        assert r2.status_code == r1.status_code == 200
        assert r2.json() == r1.json(), (r1.json(), r2.json())
        assert MONGO.password_reset_tokens.count_documents(
            {"email": "no-such-user-qa@digitrans.partners"}) == 0

    def test_case_insensitive_email(self):
        MONGO.password_reset_tokens.delete_many({"email": USER_EMAIL})
        r = requests.post(f"{BASE}/auth/forgot-password", json={"email": USER_EMAIL.upper()}, timeout=60)
        assert r.status_code == 200
        assert MONGO.password_reset_tokens.count_documents({"email": USER_EMAIL}) == 1

    def test_invalid_email_format_422(self):
        r = requests.post(f"{BASE}/auth/forgot-password", json={"email": "not-an-email"}, timeout=30)
        assert r.status_code == 422


# ---------- reset-password ----------
class TestResetPassword:
    def _fresh_token(self):
        MONGO.password_reset_tokens.delete_many({"email": USER_EMAIL})
        r = requests.post(f"{BASE}/auth/forgot-password", json={"email": USER_EMAIL}, timeout=60)
        assert r.status_code == 200
        return MONGO.password_reset_tokens.find_one({"email": USER_EMAIL})["token"]

    def test_valid_token_resets_and_is_single_use(self):
        tok = self._fresh_token()
        r = requests.post(f"{BASE}/auth/reset-password",
                          json={"token": tok, "new_password": TEMP_PW2}, timeout=30)
        assert r.status_code == 200, r.text
        assert _login(USER_EMAIL, TEMP_PW2).status_code == 200
        rec = MONGO.password_reset_tokens.find_one({"token": tok})
        assert rec["used"] is True
        # reuse must fail
        r2 = requests.post(f"{BASE}/auth/reset-password",
                           json={"token": tok, "new_password": "AnotherPw123$"}, timeout=30)
        assert r2.status_code == 400, r2.text
        assert "invalid" in r2.json().get("detail", "").lower()
        assert _login(USER_EMAIL, TEMP_PW2).status_code == 200, "password changed by reused token"
        # restore
        t = _login(USER_EMAIL, TEMP_PW2).json()["token"]
        rr = requests.post(f"{BASE}/auth/change-password",
                           json={"current_password": TEMP_PW2, "new_password": ORIGINAL_PW},
                           headers=_h(t), timeout=30)
        assert rr.status_code == 200

    def test_bogus_token_400(self):
        r = requests.post(f"{BASE}/auth/reset-password",
                          json={"token": "bogus-token-xyz", "new_password": "AnotherPw123$"}, timeout=30)
        assert r.status_code == 400

    def test_expired_token_400(self):
        tok = self._fresh_token()
        MONGO.password_reset_tokens.update_one(
            {"token": tok},
            {"$set": {"expires_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()}})
        r = requests.post(f"{BASE}/auth/reset-password",
                          json={"token": tok, "new_password": "AnotherPw123$"}, timeout=30)
        assert r.status_code == 400, r.text
        assert _login(USER_EMAIL, ORIGINAL_PW).status_code == 200

    def test_short_password_400(self):
        tok = self._fresh_token()
        r = requests.post(f"{BASE}/auth/reset-password",
                          json={"token": tok, "new_password": "abc"}, timeout=30)
        assert r.status_code == 400
        rec = MONGO.password_reset_tokens.find_one({"token": tok})
        assert rec["used"] is False, "token consumed on failed short-password attempt"


# ---------- other seeded accounts still work ----------
def test_other_accounts_login():
    for email in ("admin@digitrans.partners", "product@digitrans.partners"):
        r = _login(email, "Karthik2030$")
        assert r.status_code == 200, f"{email}: {r.status_code} {r.text[:200]}"

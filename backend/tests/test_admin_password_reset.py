"""End-to-end backend tests for product_admin password reset.

Covers:
- PUT /api/erp-agents/admin/users/{user_id}/password
- Requires product_admin role (403 for admin / other roles)
- 404 for unknown user
- 400 for password < 6 chars
- Successful update → login with new password works, old password rejected
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
# Fallback to the URL configured in frontend/.env for self-contained runs.
if not BASE_URL:
    from pathlib import Path
    for line in Path("/app/frontend/.env").read_text().splitlines():
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
            break

PRODUCT_ADMIN = ("product@digitrans.partners", "Karthikk2026$")
ADMIN = ("admin@digitrans.partners", "admin123")


def _login(email: str, password: str) -> requests.Response:
    return requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": email, "password": password},
        timeout=20,
    )


def _client_with_token(token: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    })
    return s


@pytest.fixture(scope="module")
def product_admin_client():
    r = _login(*PRODUCT_ADMIN)
    if r.status_code != 200:
        pytest.fail(f"product_admin login failed: {r.status_code} {r.text}")
    return _client_with_token(r.json()["token"])


@pytest.fixture(scope="module")
def admin_client():
    r = _login(*ADMIN)
    if r.status_code != 200:
        pytest.skip(f"admin login failed (cannot test 403): {r.status_code}")
    return _client_with_token(r.json()["token"])


@pytest.fixture(scope="module")
def disposable_user(product_admin_client):
    """Create a throwaway user via the invite endpoint; clean up after."""
    suffix = uuid.uuid4().hex[:8]
    email = f"TEST_reset_{suffix}@example.com".lower()
    initial_pw = "Initial#123"
    payload = {
        "email": email,
        "name": f"Test Reset {suffix}",
        "password": initial_pw,
        "role": "user",
        "company": "TestCo",
    }
    r = product_admin_client.post(
        f"{BASE_URL}/api/erp-agents/admin/users", json=payload, timeout=20
    )
    assert r.status_code in (200, 201), f"invite failed: {r.status_code} {r.text}"
    created = r.json()
    # Invite endpoint returns {"ok": True, "user": {...}}; older variants returned the user directly.
    created_user = created.get("user") or created
    user_id = created_user["id"]
    yield {"id": user_id, "email": email, "initial_pw": initial_pw, "name": payload["name"]}
    # Teardown
    try:
        product_admin_client.delete(
            f"{BASE_URL}/api/erp-agents/admin/users/{user_id}", timeout=15
        )
    except Exception:
        pass


# --- Validation -------------------------------------------------------------

class TestPasswordResetValidation:
    def test_short_password_rejected(self, product_admin_client, disposable_user):
        r = product_admin_client.put(
            f"{BASE_URL}/api/erp-agents/admin/users/{disposable_user['id']}/password",
            json={"password": "abc"}, timeout=15,
        )
        assert r.status_code == 400, r.text
        assert "6 characters" in (r.json().get("detail") or "")

    def test_unknown_user_returns_404(self, product_admin_client):
        r = product_admin_client.put(
            f"{BASE_URL}/api/erp-agents/admin/users/does-not-exist-xyz/password",
            json={"password": "ValidPass123"}, timeout=15,
        )
        assert r.status_code == 404, r.text


# --- Authorization ----------------------------------------------------------

class TestPasswordResetAuthorization:
    def test_admin_role_forbidden(self, admin_client, disposable_user):
        r = admin_client.put(
            f"{BASE_URL}/api/erp-agents/admin/users/{disposable_user['id']}/password",
            json={"password": "ValidPass123"}, timeout=15,
        )
        assert r.status_code == 403, r.text

    def test_unauthenticated_rejected(self, disposable_user):
        r = requests.put(
            f"{BASE_URL}/api/erp-agents/admin/users/{disposable_user['id']}/password",
            json={"password": "ValidPass123"}, timeout=15,
        )
        assert r.status_code in (401, 403), r.text


# --- Success flow -----------------------------------------------------------

class TestPasswordResetSuccess:
    def test_reset_updates_password_and_old_password_rejected(
        self, product_admin_client, disposable_user
    ):
        new_pw = "NewSecret#999"

        # 1. Reset
        r = product_admin_client.put(
            f"{BASE_URL}/api/erp-agents/admin/users/{disposable_user['id']}/password",
            json={"password": new_pw}, timeout=20,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("ok") is True
        assert data.get("email") == disposable_user["email"]

        # 2. Old password rejected
        r_old = _login(disposable_user["email"], disposable_user["initial_pw"])
        assert r_old.status_code == 401, (
            f"old password should be rejected, got {r_old.status_code}"
        )

        # 3. New password accepted
        r_new = _login(disposable_user["email"], new_pw)
        assert r_new.status_code == 200, r_new.text
        body = r_new.json()
        assert body.get("user", {}).get("email") == disposable_user["email"]
        assert isinstance(body.get("token"), str) and body["token"]

    def test_can_reset_again(self, product_admin_client, disposable_user):
        """Second reset on the same user also works (idempotency / repeat use)."""
        second_pw = "AnotherPw#2024"
        r = product_admin_client.put(
            f"{BASE_URL}/api/erp-agents/admin/users/{disposable_user['id']}/password",
            json={"password": second_pw}, timeout=20,
        )
        assert r.status_code == 200, r.text
        # New password works
        r_login = _login(disposable_user["email"], second_pw)
        assert r_login.status_code == 200, r_login.text

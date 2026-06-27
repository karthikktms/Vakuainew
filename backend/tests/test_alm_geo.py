"""Tests for ALM geo extensions (point + linear assets, GPS update, map list)."""
import os
from urllib.parse import urljoin

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners", "password": "admin123"})
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def product_id(admin_token):
    # Ensure idempotent across runs: drop any leftover then recreate.
    MONGO.alm_products.delete_many({"code": "FIBER-12C-T"})
    r = requests.post(f"{BASE}/alm/products",
                      json={"code": "FIBER-12C-T", "name": "Test 12-core fiber"},
                      headers=_h(admin_token))
    return r.json()["id"]


@pytest.fixture(autouse=True)
def cleanup():
    yield
    MONGO.alm_assets.delete_many({"asset_tag": {"$regex": "^TEST-GEO-"}})
    MONGO.alm_geo_history.delete_many({})


def test_point_asset_with_coords(admin_token, product_id):
    r = requests.post(f"{BASE}/alm/assets",
                      json={"asset_tag": "TEST-GEO-PT-1", "product_id": product_id,
                            "asset_form": "point",
                            "coords": {"latitude": 25.2048, "longitude": 55.2708,
                                       "source": "device_gps", "accuracy_m": 4.5}},
                      headers=_h(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["asset_form"] == "point"
    assert body["coords"]["latitude"] == 25.2048


def test_linear_asset_with_start_end(admin_token, product_id):
    r = requests.post(f"{BASE}/alm/assets",
                      json={"asset_tag": "TEST-GEO-LIN-1", "product_id": product_id,
                            "asset_form": "linear",
                            "span_label": "A → B",
                            "start_coords": {"latitude": 25.1, "longitude": 55.1},
                            "end_coords":   {"latitude": 25.3, "longitude": 55.3},
                            "length_m": 4200},
                      headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["asset_form"] == "linear"
    assert body["length_m"] == 4200
    assert body["span_label"] == "A → B"


def test_put_geo_writes_audit_history(admin_token, product_id):
    # Create the asset
    a = requests.post(f"{BASE}/alm/assets",
                      json={"asset_tag": "TEST-GEO-PT-2", "product_id": product_id,
                            "asset_form": "point"},
                      headers=_h(admin_token)).json()
    # PUT a fresh fix
    r = requests.put(f"{BASE}/alm/assets/{a['id']}/geo",
                     json={"coords": {"latitude": 24.5, "longitude": 54.5,
                                       "source": "device_gps", "accuracy_m": 2.0}},
                     headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json()["coords"]["latitude"] == 24.5
    # History row exists
    h = requests.get(f"{BASE}/alm/assets/{a['id']}/geo-history",
                     headers=_h(admin_token)).json()
    assert len(h) == 1
    assert h[0]["snapshot"]["coords"]["latitude"] == 24.5


def test_put_geo_empty_body_returns_400(admin_token, product_id):
    a = requests.post(f"{BASE}/alm/assets",
                      json={"asset_tag": "TEST-GEO-PT-3", "product_id": product_id},
                      headers=_h(admin_token)).json()
    r = requests.put(f"{BASE}/alm/assets/{a['id']}/geo",
                     json={}, headers=_h(admin_token))
    assert r.status_code == 400


def test_put_geo_unknown_asset_404(admin_token):
    r = requests.put(f"{BASE}/alm/assets/not-real/geo",
                     json={"coords": {"latitude": 1, "longitude": 2}},
                     headers=_h(admin_token))
    assert r.status_code == 404


def test_assets_map_includes_only_geo_tagged(admin_token, product_id):
    # One with coords, one without
    requests.post(f"{BASE}/alm/assets",
                  json={"asset_tag": "TEST-GEO-PT-4", "product_id": product_id,
                        "asset_form": "point",
                        "coords": {"latitude": 25.0, "longitude": 55.0}},
                  headers=_h(admin_token))
    requests.post(f"{BASE}/alm/assets",
                  json={"asset_tag": "TEST-GEO-NOCOORDS", "product_id": product_id},
                  headers=_h(admin_token))
    r = requests.get(f"{BASE}/alm/assets-map", headers=_h(admin_token))
    assert r.status_code == 200
    tags = [a["asset_tag"] for a in r.json()]
    assert "TEST-GEO-PT-4" in tags
    assert "TEST-GEO-NOCOORDS" not in tags

"""End-to-end API tests using a zipped synthetic bag upload."""

from __future__ import annotations

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from bag_api.main import create_app
from tests.conftest import CHATTER_TOPIC, CMD_TOPIC, SENSOR_TOPIC


@pytest.fixture(scope="module")
def client(synthetic_bag, tmp_path_factory):
    app = create_app(data_dir=tmp_path_factory.mktemp("api-data"))
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def bag_id(client, synthetic_bag):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for file in synthetic_bag.iterdir():
            zf.write(file, arcname=f"synthetic/{file.name}")
    buf.seek(0)
    resp = client.post(
        "/api/bags", files={"file": ("synthetic.zip", buf, "application/zip")}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_upload_summary(client, bag_id):
    bags = client.get("/api/bags").json()
    entry = next(b for b in bags if b["id"] == bag_id)
    assert entry["message_count"] == 210
    assert entry["topic_count"] == 4
    assert entry["anomaly_count"] >= 3


def test_bag_detail(client, bag_id):
    detail = client.get(f"/api/bags/{bag_id}").json()
    assert SENSOR_TOPIC in detail["topics"]
    assert detail["topics"][CMD_TOPIC]["stats"]["frequency_hz"] == pytest.approx(20, rel=0.02)


def test_anomaly_filters(client, bag_id):
    all_anomalies = client.get(f"/api/bags/{bag_id}/anomalies").json()
    assert {a["kind"] for a in all_anomalies} >= {"gap", "nan_value", "stale_topic"}

    gaps = client.get(
        f"/api/bags/{bag_id}/anomalies", params={"kind": "gap"}
    ).json()
    assert all(a["kind"] == "gap" for a in gaps) and gaps

    errors = client.get(
        f"/api/bags/{bag_id}/anomalies", params={"severity": "error"}
    ).json()
    assert all(a["severity"] == "error" for a in errors)

    scoped = client.get(
        f"/api/bags/{bag_id}/anomalies", params={"topic": SENSOR_TOPIC}
    ).json()
    assert {a["topic"] for a in scoped} == {SENSOR_TOPIC}


def test_fields_endpoint(client, bag_id):
    fields = client.get(
        f"/api/bags/{bag_id}/fields", params={"topic": CMD_TOPIC}
    ).json()
    assert {"path": "linear.x", "kind": "numeric"} in fields


def test_timeseries_endpoint(client, bag_id):
    series = client.get(
        f"/api/bags/{bag_id}/timeseries",
        params={"topic": CMD_TOPIC, "field": "linear.x", "max_points": 50},
    ).json()
    assert series["total_samples"] == 100
    assert len(series["v"]) <= 50


def test_messages_endpoint(client, bag_id):
    page = client.get(
        f"/api/bags/{bag_id}/messages",
        params={"topic": CHATTER_TOPIC, "limit": 3},
    ).json()
    assert len(page["messages"]) == 3
    assert page["has_more"] is True
    assert page["messages"][0]["data"]["data"] == "hello world 0"


def test_404s(client, bag_id):
    assert client.get("/api/bags/nope").status_code == 404
    assert client.get(
        f"/api/bags/{bag_id}/timeseries", params={"topic": "/nope", "field": "x"}
    ).status_code == 404


def test_upload_rejects_garbage(client):
    resp = client.post(
        "/api/bags", files={"file": ("junk.txt", io.BytesIO(b"junk"), "text/plain")}
    )
    assert resp.status_code == 422


def test_test_reports_roundtrip(client):
    report = {"name": "smoke", "passed": False,
              "results": [{"topic": "/chatter", "ok": False}]}
    created = client.post("/api/test-reports", json=report).json()
    fetched = client.get(f"/api/test-reports/{created['id']}").json()
    assert fetched["name"] == "smoke"
    assert client.get("/api/test-reports").json()


def test_delete_bag(client, synthetic_bag):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for file in synthetic_bag.iterdir():
            zf.write(file, arcname=f"synthetic/{file.name}")
    buf.seek(0)
    bag = client.post(
        "/api/bags", files={"file": ("temp.zip", buf, "application/zip")}
    ).json()
    assert client.delete(f"/api/bags/{bag['id']}").status_code == 204
    assert client.get(f"/api/bags/{bag['id']}").status_code == 404

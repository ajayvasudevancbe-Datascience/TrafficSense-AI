"""Upload, validation, sample dataset and mapping tests."""
from __future__ import annotations

import pandas as pd

from tests.conftest import make_csv


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_sample_dataset_is_loaded_and_labelled(client, sample_id):
    listing = client.get("/api/datasets").json()["datasets"]
    sample = next(d for d in listing if d["id"] == sample_id)
    assert sample["source"] == "sample"
    assert "sample" in sample["name"].lower()
    assert sample["rows"] > 1000
    assert sample["mapping"]["timestamp"] == "timestamp"
    assert sample["mapping"]["target"] == "traffic_volume"


def test_upload_csv_valid(client, hourly_csv_factory):
    r = client.post("/api/datasets/upload", files={"file": ("my_traffic.csv", hourly_csv_factory(days=5), "text/csv")})
    assert r.status_code == 200, r.text
    d = r.json()["dataset"]
    assert d["rows"] == 120
    assert d["mapping"]["target"] == "traffic_volume"
    assert d["mapping"]["timestamp"] == "timestamp"
    assert d["source"] == "upload"
    # preview works
    prev = client.get(f"/api/datasets/{d['id']}/preview").json()
    assert len(prev["rows"]) <= 15
    assert "traffic_volume" in prev["columns"]
    client.delete(f"/api/datasets/{d['id']}")


def test_upload_excel(client, xlsx_bytes_factory):
    r = client.post("/api/datasets/upload", files={"file": ("excel_traffic.xlsx", xlsx_bytes_factory(60), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200, r.text
    d = r.json()["dataset"]
    assert d["rows"] == 60
    client.delete(f"/api/datasets/{d['id']}")


def test_upload_json(client):
    payload = '{"data": [' + ",".join(f'{{"timestamp": "2025-01-01 {h%24:02d}:00:00", "traffic_volume": {500 + h * 3}}}' for h in range(30)) + "]}"
    r = client.post("/api/datasets/upload", files={"file": ("traffic.json", payload.encode(), "application/json")})
    assert r.status_code == 200, r.text
    d = r.json()["dataset"]
    assert d["rows"] == 30
    assert d["mapping"]["target"] == "traffic_volume"
    client.delete(f"/api/datasets/{d['id']}")


def test_invalid_dataset_is_rejected(client):
    bad = b"name,city\nalice,paris\nbob,rome\n"
    r = client.post("/api/datasets/upload", files={"file": ("bad.csv", bad, "text/csv")})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "invalid_dataset"
    assert "numeric" in r.json()["detail"]["message"].lower()


def test_unsupported_extension_is_rejected(client):
    r = client.post("/api/datasets/upload", files={"file": ("notes.txt", b"just some text", "text/plain")})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "invalid_dataset"


def test_missing_values_and_duplicates_are_detected(client):
    rows = [
        {"timestamp": "2025-01-01 00:00:00", "traffic_volume": 100},
        {"timestamp": "2025-01-01 00:00:00", "traffic_volume": 100},  # duplicate
        {"timestamp": "2025-01-01 02:00:00", "traffic_volume": ""},   # missing
        {"timestamp": "2025-01-01 03:00:00", "traffic_volume": 130},
        {"timestamp": "2025-01-01 04:00:00", "traffic_volume": 140},
        {"timestamp": "2025-01-01 05:00:00", "traffic_volume": 150},
    ]
    r = client.post("/api/datasets/upload", files={"file": ("dirty.csv", make_csv(rows), "text/csv")})
    assert r.status_code == 200, r.text
    d = r.json()["dataset"]
    assert d["profile"]["duplicates"] == 1
    assert d["profile"]["missing"]["traffic_volume"]["count"] == 1
    eda = client.get(f"/api/eda/{d['id']}").json()
    assert eda["missing"]["traffic_volume"]["count"] == 1
    client.delete(f"/api/datasets/{d['id']}")


def test_mapping_update(client, hourly_csv_factory):
    rows = []
    for i in range(60):
        rows.append({"when": pd.Timestamp("2025-01-01") + pd.Timedelta(hours=i), "a_volume": 100 + i, "b_count": 900 - i})
    csv = pd.DataFrame(rows).to_csv(index=False).encode()
    r = client.post("/api/datasets/upload", files={"file": ("two_measures.csv", csv, "text/csv")})
    assert r.status_code == 200
    d = r.json()["dataset"]
    original_target = d["mapping"]["target"]
    other = "b_count" if original_target == "a_volume" else "a_volume"
    p = client.patch(f"/api/datasets/{d['id']}/mapping", json={"target": other})
    assert p.status_code == 200
    assert p.json()["dataset"]["mapping"]["target"] == other
    bad = client.patch(f"/api/datasets/{d['id']}/mapping", json={"target": "does_not_exist"})
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "unknown_column"
    client.delete(f"/api/datasets/{d['id']}")


def test_delete_dataset(client, hourly_csv_factory):
    r = client.post("/api/datasets/upload", files={"file": ("to_delete.csv", hourly_csv_factory(days=2), "text/csv")})
    did = r.json()["dataset"]["id"]
    d = client.delete(f"/api/datasets/{did}")
    assert d.status_code == 200
    assert client.get(f"/api/datasets/{did}").status_code == 404

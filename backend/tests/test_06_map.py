"""Map data: coordinates used when present, honest statuses when absent."""
from __future__ import annotations

import pandas as pd


def test_sample_map_has_points(client, sample_id):
    out = client.get(f"/api/map/{sample_id}").json()
    assert out["status"] == "ok"
    assert len(out["points"]) == 3
    for p in out["points"]:
        assert 9 < p["lat"] < 11 and 75 < p["lon"] < 77
        assert p["records"] > 0 and p["mean_volume"] > 0
        assert p["congestion"] in {"Low", "Medium", "High"}
    assert out["points"][0]["location"] == "North Junction"


def test_dataset_without_coordinates_has_no_map(client):
    stamps = pd.date_range("2025-01-01", periods=48, freq="h")
    df = pd.DataFrame({"date_time": stamps, "traffic_volume": [(i + 1) * 100 for i in range(48)]})
    d = client.post("/api/datasets/upload", files={"file": ("nocoords.csv", df.to_csv(index=False).encode(), "text/csv")}).json()["dataset"]
    out = client.get(f"/api/map/{d['id']}").json()
    assert out["status"] == "no_location"
    assert out["points"] == []
    assert "no" in out["reason"].lower()
    client.delete(f"/api/datasets/{d['id']}")


def test_location_only_dataset_returns_table_without_points(client):
    stamps = pd.date_range("2025-01-01", periods=48, freq="h")
    df = pd.DataFrame({"date_time": stamps, "traffic_volume": [(i + 1) * 100 for i in range(48)], "location": ["Zone A"] * 24 + ["Zone B"] * 24})
    d = client.post("/api/datasets/upload", files={"file": ("loconly.csv", df.to_csv(index=False).encode(), "text/csv")}).json()["dataset"]
    out = client.get(f"/api/map/{d['id']}").json()
    assert out["status"] == "no_coordinates"
    assert out["points"] == []
    assert len(out["locations"]) == 2
    client.delete(f"/api/datasets/{d['id']}")

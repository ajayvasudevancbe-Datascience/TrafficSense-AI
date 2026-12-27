"""Settings and dashboard endpoints."""
from __future__ import annotations


def test_settings_round_trip(client):
    s = client.get("/api/settings").json()
    assert s["congestion_low_pct"] == 50
    assert s["congestion_high_pct"] == 85
    assert s["gemini"]["configured"] is False
    r = client.put("/api/settings", json={"congestion_low_pct": 45, "congestion_high_pct": 80})
    assert r.status_code == 200
    assert r.json()["congestion_low_pct"] == 45
    client.put("/api/settings", json={"congestion_low_pct": 50, "congestion_high_pct": 85})


def test_dashboard_summary_comes_from_the_dataset(client, sample_id):
    d = client.get(f"/api/dashboard/{sample_id}").json()
    assert d["dataset"]["is_sample"] is True
    s = d["summary"]
    assert s["total_records"] == 5040
    assert 0 < s["avg_volume"] < 100000
    assert s["top_location"]["location"] == "North Junction"
    assert len(s["congestion"]["distribution"]) == 3
    assert len(d["trend"]) > 10
    assert d["map_available"] is True
    assert d["accident_label_available"] is False
    assert isinstance(d["models"], list)


def test_dashboard_latest_endpoint(client):
    r = client.get("/api/dashboard")
    assert r.status_code == 200
    assert "summary" in r.json()


def test_dashboard_unknown_dataset(client):
    assert client.get("/api/dashboard/999999").status_code == 404


def test_dashboard_supports_daily_weekly_and_monthly_aggregation(client, sample_id):
    for period in ("daily", "weekly", "monthly"):
        response = client.get(f"/api/dashboard/{sample_id}?period={period}")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["trend_period"] == period
        assert body["trend"]
        assert all(point["records"] > 0 for point in body["trend"])


def test_dashboard_explains_missing_time_and_coordinate_columns_and_detects_roles(client):
    rows = [
        {"traffic_volume": 100 + i, "road_name": "Main Road", "speed_mph": 25 + i % 20, "vehicle_type": "car", "congestion_level": "medium", "incident_label": "incident" if i % 5 == 0 else "clear"}
        for i in range(60)
    ]
    import pandas as pd

    response = client.post("/api/datasets/upload", files={"file": ("road_observations.csv", pd.DataFrame(rows).to_csv(index=False).encode(), "text/csv")})
    assert response.status_code == 200, response.text
    dataset = response.json()["dataset"]
    mapping = dataset["mapping"]
    assert mapping["location"] == "road_name"
    assert mapping["speed"] == "speed_mph"
    assert mapping["vehicle_type"] == "vehicle_type"
    assert mapping["congestion_level"] == "congestion_level"
    assert mapping["accident_label"] == "incident_label"

    dashboard = client.get(f"/api/dashboard/{dataset['id']}").json()
    assert dashboard["trend_message"] == "No timestamp column is available in this dataset. Upload a dataset containing a valid date/time column to analyze traffic trends over time."
    assert dashboard["map_message"] == "This dataset does not contain latitude and longitude columns, so a traffic map cannot be generated. Upload location-based traffic data to use this feature."
    assert dashboard["map_available"] is False
    assert dashboard["column_intelligence"]["accident_label"] == "incident_label"

    risk = client.get(f"/api/accident-risk/{dataset['id']}").json()
    assert risk["status"] == "available"
    assert "accuracy" in risk["metrics"]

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

"""Congestion classification tests."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SAMPLE = Path(__file__).resolve().parents[1] / "datasets" / "sample_traffic.csv"


def test_congestion_thresholds_come_from_the_dataset(client, sample_id):
    out = client.get(f"/api/congestion/{sample_id}").json()
    df = pd.read_csv(SAMPLE)
    p50, p85 = np.percentile(df["traffic_volume"], [50, 85])
    assert abs(out["thresholds"]["low"] - p50) < 0.01
    assert abs(out["thresholds"]["high"] - p85) < 0.01
    dist = {d["band"]: d for d in out["distribution"]}
    assert abs(dist["Low"]["pct"] - 50.0) < 1.0
    assert abs(dist["High"]["pct"] - 15.0) < 1.0
    assert dist["Low"]["count"] + dist["Medium"]["count"] + dist["High"]["count"] == out["records"]
    # by location sorted by mean volume
    locs = out["by_location"]
    assert locs[0]["location"] == "North Junction"
    assert all(locs[i]["mean_volume"] >= locs[i + 1]["mean_volume"] for i in range(len(locs) - 1))
    assert len(out["by_hour"]) == 24
    assert len(out["by_day"]) == 7


def test_threshold_settings_change_classification(client, sample_id):
    before = client.get(f"/api/congestion/{sample_id}").json()
    put = client.put("/api/settings", json={"congestion_low_pct": 40, "congestion_high_pct": 70})
    assert put.status_code == 200
    after = client.get(f"/api/congestion/{sample_id}").json()
    assert after["thresholds"]["low"] != before["thresholds"]["low"]
    high_before = next(d["pct"] for d in before["distribution"] if d["band"] == "High")
    high_after = next(d["pct"] for d in after["distribution"] if d["band"] == "High")
    assert high_after > high_before
    # restore defaults
    client.put("/api/settings", json={"congestion_low_pct": 50, "congestion_high_pct": 85})


def test_invalid_thresholds_rejected(client):
    r = client.put("/api/settings", json={"congestion_low_pct": 90, "congestion_high_pct": 20})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "settings_error"

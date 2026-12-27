"""EDA arithmetic, missing values, duplicates and correlations."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SAMPLE = Path(__file__).resolve().parents[1] / "datasets" / "sample_traffic.csv"


def test_eda_matches_pandas(client, sample_id):
    eda = client.get(f"/api/eda/{sample_id}").json()
    df = pd.read_csv(SAMPLE)
    assert eda["rows"] == len(df)
    vol = df["traffic_volume"]
    assert abs(eda["target"]["mean"] - vol.mean()) < 0.01
    assert abs(eda["target"]["median"] - vol.median()) < 0.01
    assert abs(eda["target"]["std"] - vol.std()) < 0.01
    assert abs(eda["describe"]["traffic_volume"]["mean"] - vol.mean()) < 0.01
    assert eda["duplicates"] == int(df.duplicated().sum())
    assert eda["missing"]["traffic_volume"]["count"] == 0


def test_eda_outliers_follow_iqr(client, sample_id):
    eda = client.get(f"/api/eda/{sample_id}").json()
    df = pd.read_csv(SAMPLE)
    vol = df["traffic_volume"]
    q1, q3 = vol.quantile(0.25), vol.quantile(0.75)
    iqr = q3 - q1
    expected = int(((vol < q1 - 1.5 * iqr) | (vol > q3 + 1.5 * iqr)).sum())
    assert eda["outliers"]["traffic_volume"]["count"] == expected
    assert abs(eda["outliers"]["traffic_volume"]["lower"] - (q1 - 1.5 * iqr)) < 0.01


def test_correlations_and_time_profiles(client, sample_id):
    eda = client.get(f"/api/eda/{sample_id}").json()
    assert "traffic_volume" in eda["correlations"]["matrix"]
    assert len(eda["correlations"]["top_pairs"]) > 0
    assert eda["time"]["has_time"] is True
    assert len(eda["time"]["hourly_profile"]) == 24
    assert len(eda["time"]["weekday_profile"]) == 7
    # traffic_volume and vehicle_count are strongly correlated in the sample data
    pairs = {(p["a"], p["b"]): p["correlation"] for p in eda["correlations"]["top_pairs"]}
    key = ("traffic_volume", "vehicle_count") if ("traffic_volume", "vehicle_count") in pairs else ("vehicle_count", "traffic_volume")
    assert pairs[key] > 0.9

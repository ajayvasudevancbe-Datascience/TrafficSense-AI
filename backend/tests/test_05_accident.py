"""Accident risk: unavailable without labels; trained when labels exist."""
from __future__ import annotations

import numpy as np
import pandas as pd


def test_sample_dataset_has_no_accident_model(client, sample_id):
    out = client.get(f"/api/accident-risk/{sample_id}").json()
    assert out["status"] == "unavailable"
    assert "accident" in out["reason"].lower() or "label" in out["reason"].lower()
    assert "estimates" in out["statement"].lower() or "no accident" in out["statement"].lower()


def test_one_class_label_is_unavailable(client):
    rows = []
    for i in range(60):
        rows.append({"timestamp": pd.Timestamp("2025-01-01") + pd.Timedelta(hours=i), "traffic_volume": 500 + i * 5, "accident": 0})
    csv = pd.DataFrame(rows).to_csv(index=False).encode()
    d = client.post("/api/datasets/upload", files={"file": ("oneclass.csv", csv, "text/csv")}).json()["dataset"]
    out = client.get(f"/api/accident-risk/{d['id']}").json()
    assert out["status"] == "unavailable"
    client.delete(f"/api/datasets/{d['id']}")


def test_labelled_dataset_trains_a_classifier(client):
    rng = np.random.default_rng(7)
    n = 300
    vol = rng.integers(300, 5000, n)
    weather = rng.integers(0, 3, n)
    prob = 1 / (1 + np.exp(-((vol - 2600) / 700 + (weather == 2) * 0.8)))
    label = (rng.random(n) < prob).astype(int)
    rows = []
    for i in range(n):
        rows.append(
            {
                "timestamp": pd.Timestamp("2025-01-01") + pd.Timedelta(hours=int(i)),
                "traffic_volume": int(vol[i]),
                "weather_code": int(weather[i]),
                "accident": int(label[i]),
            }
        )
    csv = pd.DataFrame(rows).to_csv(index=False).encode()
    d = client.post("/api/datasets/upload", files={"file": ("labelled_accidents.csv", csv, "text/csv")}).json()["dataset"]
    assert d["mapping"]["accident_label"] == "accident"
    out = client.get(f"/api/accident-risk/{d['id']}").json()
    assert out["status"] == "available", out
    m = out["metrics"]
    assert 0 <= m["accuracy"] <= 1
    assert 0 <= m["f1"] <= 1
    assert m["roc_auc"] is not None and m["roc_auc"] > 0.6
    assert len(out["confusion_matrix"]) == 2
    assert out["calibrated"] is False
    assert "estimate" in out["statement"].lower()
    client.delete(f"/api/datasets/{d['id']}")

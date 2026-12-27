"""Model training, metric correctness, horizon support, saved models and forecasting."""
from __future__ import annotations

import numpy as np
import pandas as pd


def test_supported_horizons_for_sample(client, sample_id):
    h = client.get(f"/api/predict/horizons/{sample_id}").json()
    assert set(h["supported"]) == {"hourly", "daily", "weekly"}
    assert h["detail"]["hourly"]["points"] > 100


def test_train_hourly_compares_models_and_beats_baseline(client, sample_id):
    r = client.post("/api/predict/train", json={"dataset_id": sample_id, "horizon": "hourly"})
    assert r.status_code == 200, r.text
    out = r.json()
    names = {m["model"] for m in out["results"]}
    assert names == {"LinearRegression", "RandomForest", "GradientBoosting", "XGBoost"}
    for m in out["results"]:
        assert set(m) >= {"mae", "mse", "rmse", "r2"}
        assert m["rmse"] == round(float(np.sqrt(m["mse"])), 4)
    assert out["baseline"]["model"] == "Naive lag baseline"
    assert out["best_model"] in names
    best = next(m for m in out["results"] if m["is_best"])
    assert best["model"] == out["best_model"]
    assert best["rmse"] <= min(m["rmse"] for m in out["results"])
    assert out["beats_baseline"] is True
    assert len(out["actual"]) == len(out["predicted"]) == out["test_rows"]
    assert out["test_rows"] > 10
    # test rows are the most recent slice of the series (chronological split)
    idx = pd.to_datetime(out["test_index"])
    assert idx.is_monotonic_increasing
    assert idx.max() == pd.Timestamp("2026-12-09 20:00:00") or idx.max() > pd.Timestamp("2026-12-01")
    # no target leakage: the target is not a feature
    assert "traffic_volume" not in out["features"]
    assert any(f.startswith("lag_") for f in out["features"])


def test_metrics_match_manual_computation(client, sample_id):
    out = client.post("/api/predict/train", json={"dataset_id": sample_id, "horizon": "hourly"}).json()
    preds = [m for m in out["results"] if m["is_best"]][0]
    actual = np.array(out["actual"], dtype=float)
    pred = np.array(out["predicted"], dtype=float)
    mae = float(np.mean(np.abs(actual - pred)))
    rmse = float(np.sqrt(np.mean((actual - pred) ** 2)))
    assert abs(preds["mae"] - mae) < 0.01
    assert abs(preds["rmse"] - rmse) < 0.01


def test_models_are_saved_with_metadata(client, sample_id):
    r = client.post("/api/predict/train", json={"dataset_id": sample_id, "horizon": "daily"})
    assert r.status_code == 200, r.text
    runs = client.get(f"/api/predict/models/{sample_id}").json()["models"]
    assert any(m["is_baseline"] for m in runs)
    assert any(m["is_best"] and m["has_artifact"] for m in runs)
    assert any(m["horizon"] == "daily" for m in runs)
    # history lists the model metrics
    hist = client.get("/api/history").json()["datasets"]
    entry = next(d for d in hist if d["id"] == sample_id)
    assert len(entry["models"]) > 0


def test_forecast_returns_future_points_and_is_saved(client, sample_id):
    out = client.post("/api/predict/train", json={"dataset_id": sample_id, "horizon": "hourly"}).json()
    run_id = out["best_model_run_id"]
    f = client.post("/api/predict/forecast", json={"model_run_id": run_id, "periods": 12})
    assert f.status_code == 200, f.text
    pts = f.json()["points"]
    assert len(pts) == 12
    stamps = pd.to_datetime([p["timestamp"] for p in pts])
    assert stamps.is_monotonic_increasing
    assert all(v["predicted_volume"] > 0 for v in pts)
    saved = client.get(f"/api/predict/forecasts/{sample_id}").json()["forecasts"]
    assert any(s["id"] == f.json()["prediction_id"] for s in saved)


def test_weekly_forecast_works_on_sample(client, sample_id):
    r = client.post("/api/predict/train", json={"dataset_id": sample_id, "horizon": "weekly"})
    assert r.status_code == 200, r.text
    assert r.json()["best_model"] in {"LinearRegression", "RandomForest", "GradientBoosting", "XGBoost"}


def test_short_dataset_does_not_support_weekly(client, hourly_csv_factory):
    up = client.post("/api/datasets/upload", files={"file": ("short.csv", hourly_csv_factory(rows=48), "text/csv")}).json()["dataset"]
    h = client.get(f"/api/predict/horizons/{up['id']}").json()
    assert "weekly" not in h["supported"]
    r = client.post("/api/predict/train", json={"dataset_id": up["id"], "horizon": "weekly"})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "prediction_error"
    client.delete(f"/api/datasets/{up['id']}")

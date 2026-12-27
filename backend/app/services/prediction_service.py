"""Traffic volume forecasting: feature building, model comparison and saved models."""
from __future__ import annotations

import math
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor

from app.utils.jsonable import jsonable

HORIZONS = ["hourly", "daily", "weekly"]
MIN_ROWS = {"hourly": 72, "daily": 14, "weekly": 8}
LAGS = {"hourly": [1, 24], "daily": [1, 7], "weekly": [1, 2]}

MODEL_BUILDERS = {
    "LinearRegression": lambda: LinearRegression(),
    "RandomForest": lambda: RandomForestRegressor(n_estimators=120, random_state=42, n_jobs=-1),
    "GradientBoosting": lambda: GradientBoostingRegressor(random_state=42),
    "XGBoost": lambda: XGBRegressor(n_estimators=150, max_depth=4, learning_rate=0.05, random_state=42, n_jobs=2, verbosity=0),
}


class PredictionError(ValueError):
    """Raised when a forecast cannot be produced from the given data."""


def _target_series(df: pd.DataFrame, horizon: str) -> pd.Series:
    if "timestamp" not in df.columns or "traffic_volume" not in df.columns:
        raise PredictionError("Forecasting needs a timestamp column and a numeric traffic volume column mapped to this dataset.")
    ts = pd.to_datetime(df["timestamp"], errors="coerce")
    out = pd.DataFrame({"timestamp": ts, "volume": pd.to_numeric(df["traffic_volume"], errors="coerce")}).dropna()
    if out.empty:
        raise PredictionError("No rows with both a valid timestamp and a traffic volume value.")
    out = out.sort_values("timestamp").set_index("timestamp")
    if out.index.duplicated().any():
        out = out.groupby(level=0).mean()
    freq = {"hourly": "h", "daily": "D", "weekly": "W"}[horizon]
    if horizon != "hourly" or not out.index.is_monotonic_increasing:
        out = out.resample(freq).mean()
    out = out.dropna()
    return out["volume"]


def horizon_support(df: pd.DataFrame) -> dict[str, Any]:
    """Which forecast horizons this dataset supports."""
    info: dict[str, Any] = {"supported": [], "detail": {}}
    for horizon in HORIZONS:
        try:
            series = _target_series(df, horizon)
            ok = len(series) >= MIN_ROWS[horizon]
            info["detail"][horizon] = {
                "supported": ok,
                "points": int(len(series)),
                "min_required": MIN_ROWS[horizon],
                "reason": None if ok else f"needs at least {MIN_ROWS[horizon]} {horizon} points in the series (found {len(series)}).",
            }
            if ok:
                info["supported"].append(horizon)
        except PredictionError as exc:
            info["detail"][horizon] = {"supported": False, "points": 0, "min_required": MIN_ROWS[horizon], "reason": str(exc)}
    return info


def _calendar_features(index: pd.DatetimeIndex, horizon: str) -> pd.DataFrame:
    X = pd.DataFrame(index=index)
    if horizon == "hourly":
        X["hour"] = index.hour
    X["dayofweek"] = index.day_of_week
    X["month"] = index.month
    X["dayofyear"] = index.day_of_year
    return X


def _features(series: pd.Series, horizon: str) -> pd.DataFrame:
    X = _calendar_features(series.index, horizon)
    for lag in LAGS[horizon]:
        X[f"lag_{lag}"] = series.shift(lag)
    return X


def prepare_training_data(df: pd.DataFrame, horizon: str) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    if horizon not in HORIZONS:
        raise PredictionError(f"Unknown horizon '{horizon}'. Use one of: {', '.join(HORIZONS)}.")
    series = _target_series(df, horizon)
    if len(series) < MIN_ROWS[horizon]:
        raise PredictionError(
            f"The dataset supports no {horizon} forecast: it needs at least {MIN_ROWS[horizon]} {horizon} points, found {len(series)}."
        )
    X = _features(series, horizon)
    combined = X.copy()
    combined["__y"] = series.values
    combined = combined.dropna()
    if len(combined) < 8:
        raise PredictionError("Not enough rows remain after building lag features to train and test a model.")
    features = [c for c in combined.columns if c != "__y"]
    return combined[features], combined["__y"], features


def _metrics(y_true: pd.Series, y_pred: np.ndarray) -> dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mse = float(mean_squared_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) > 1 else float("nan")
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "mse": round(mse, 4),
        "rmse": round(math.sqrt(mse), 4),
        "r2": round(r2, 4) if not math.isnan(r2) else None,
    }


def train_models(df: pd.DataFrame, horizon: str) -> dict[str, Any]:
    """Train LinearRegression, RandomForest, GradientBoosting and XGBoost on a chronological split."""
    X, y, features = prepare_training_data(df, horizon)
    n = len(X)
    n_train = max(int(n * 0.8), min(6, n - 2))
    if n_train < 6 or n - n_train < 2:
        raise PredictionError("Not enough rows for a time-ordered train/test split.")
    X_train, X_test = X.iloc[:n_train], X.iloc[n_train:]
    y_train, y_test = y.iloc[:n_train], y.iloc[n_train:]

    baseline_pred = X_test["lag_1"].fillna(float(y_train.mean())).to_numpy()
    baseline = _metrics(y_test, baseline_pred)

    results: list[dict[str, Any]] = []
    fitted: dict[str, Any] = {}
    for name, builder in MODEL_BUILDERS.items():
        model = builder()
        model.fit(X_train, y_train)
        pred = np.asarray(model.predict(X_test), dtype=float)
        m = _metrics(y_test, pred)
        results.append({"model": name, **m, "is_baseline": False, "beats_baseline": bool(m["rmse"] < baseline["rmse"])})
        fitted[name] = (model, pred)

    best = min(results, key=lambda r: r["rmse"])
    best_model, best_pred = fitted[best["model"]]

    for r in results:
        r["is_best"] = r["model"] == best["model"]

    index = [jsonable(t) for t in X_test.index]
    return {
        "horizon": horizon,
        "rows": int(n),
        "train_rows": int(n_train),
        "test_rows": int(n - n_train),
        "features": features,
        "baseline": {**baseline, "model": "Naive lag baseline"},
        "results": results,
        "best_model": best["model"],
        "best_metrics": {k: best[k] for k in ("mae", "mse", "rmse", "r2")},
        "beats_baseline": bool(best["rmse"] < baseline["rmse"]),
        "actual": [jsonable(v) for v in y_test.to_numpy()],
        "predicted": [jsonable(v) for v in best_pred],
        "test_index": index,
        "_artifacts": {"model": best_model, "features": features, "horizon": horizon, "series_tail": y.iloc[-60:].tolist(), "last_timestamp": jsonable(X.index[-1])},
    }


def forecast_from_artifact(artifact: dict[str, Any], periods: int) -> list[dict[str, Any]]:
    """Iteratively forecast future points using the saved model and its own lag history."""
    model = artifact["model"]
    features: list[str] = artifact["features"]
    horizon: str = artifact["horizon"]
    last_ts = pd.Timestamp(artifact["last_timestamp"])
    hist = list(artifact.get("series_tail") or [])
    if len(hist) < max(LAGS[horizon]):
        raise PredictionError("The saved model has too little history to build lag features.")
    freq = {"hourly": "h", "daily": "D", "weekly": "7D"}[horizon]
    future_index = pd.date_range(last_ts + pd.tseries.frequencies.to_offset(freq), periods=periods, freq=freq)
    out: list[dict[str, Any]] = []
    for ts in future_index:
        cal = _calendar_features(pd.DatetimeIndex([ts]), horizon).iloc[0]
        row = {"index": 0}
        row = {**cal.to_dict()}
        for lag in LAGS[horizon]:
            row[f"lag_{lag}"] = hist[-lag]
        Xf = pd.DataFrame([row])[features]
        pred = float(model.predict(Xf)[0])
        hist.append(pred)
        out.append({"timestamp": jsonable(ts), "predicted_volume": round(pred, 2), "horizon": horizon})
    return out

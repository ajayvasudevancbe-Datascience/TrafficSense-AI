"""Congestion detection: Low / Medium / High bands from the dataset's own volume distribution."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.utils.jsonable import jsonable

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def compute_thresholds(values: pd.Series, low_pct: float, high_pct: float) -> dict[str, float]:
    s = pd.to_numeric(values, errors="coerce").dropna()
    if s.empty:
        raise ValueError("No traffic volume values to build congestion thresholds from.")
    low, high = np.percentile(s.to_numpy(), [low_pct, high_pct])
    return {"low_pct": float(low_pct), "high_pct": float(high_pct), "low": round(float(low), 2), "high": round(float(high), 2)}


def classify_volume(values: pd.Series, thresholds: dict[str, float]) -> pd.Series:
    def band(v: float) -> str:
        if pd.isna(v):
            return "Unknown"
        if v <= thresholds["low"]:
            return "Low"
        if v <= thresholds["high"]:
            return "Medium"
        return "High"

    return values.map(band)


def congestion_summary(df: pd.DataFrame, mapping: dict[str, Any], low_pct: float = 50.0, high_pct: float = 85.0) -> dict[str, Any]:
    if "traffic_volume" not in df.columns:
        raise ValueError("This dataset has no mapped traffic volume column to classify congestion.")
    df = df.copy()
    df["traffic_volume"] = pd.to_numeric(df["traffic_volume"], errors="coerce")
    valid = df.dropna(subset=["traffic_volume"])
    if valid.empty:
        raise ValueError("No numeric traffic volume values to classify.")
    thr = compute_thresholds(valid["traffic_volume"], low_pct, high_pct)
    valid["band"] = classify_volume(valid["traffic_volume"], thr)

    counts = valid["band"].value_counts()
    total = int(len(valid))
    distribution = [
        {"band": b, "count": int(counts.get(b, 0)), "pct": round(100.0 * int(counts.get(b, 0)) / total, 2)} for b in ("Low", "Medium", "High")
    ]

    by_location = []
    if "location" in valid.columns:
        grp = valid.dropna(subset=["location"]).groupby("location")
        for loc, g in grp:
            by_location.append(
                {
                    "location": str(loc),
                    "records": int(len(g)),
                    "mean_volume": round(float(g["traffic_volume"].mean()), 2),
                    "high_share_pct": round(100.0 * float((g["band"] == "High").mean()), 2),
                    "congestion": "High" if (g["band"] == "High").mean() >= 0.5 else ("Medium" if (g["band"] == "Medium").mean() >= 0.4 or (g["band"] == "High").mean() >= 0.2 else "Low"),
                }
            )
        by_location.sort(key=lambda r: r["mean_volume"], reverse=True)

    by_hour, by_day, by_month = [], [], []
    if "timestamp" in valid.columns and pd.api.types.is_datetime64_any_dtype(valid["timestamp"]):
        v = valid.dropna(subset=["timestamp"])
        hourly = v.groupby(v["timestamp"].dt.hour)["traffic_volume"].agg(["mean", "count"])
        by_hour = [{"hour": int(h), "mean_volume": round(float(r["mean"]), 2), "records": int(r["count"])} for h, r in hourly.iterrows()]
        wk = v.groupby(v["timestamp"].dt.day_of_week)["traffic_volume"].agg(["mean", "count"])
        by_day = [{"day": WEEKDAYS[int(d)], "mean_volume": round(float(r["mean"]), 2), "records": int(r["count"])} for d, r in wk.iterrows()]
        mo = v.groupby(v["timestamp"].dt.month)["traffic_volume"].agg(["mean", "count"])
        by_month = [{"month": int(m), "mean_volume": round(float(r["mean"]), 2), "records": int(r["count"])} for m, r in mo.iterrows()]

    latest = None
    if "timestamp" in valid.columns and pd.api.types.is_datetime64_any_dtype(valid["timestamp"]):
        v = valid.dropna(subset=["timestamp"]).sort_values("timestamp")
        if len(v):
            last_band = v.iloc[-1]["band"]
            latest = {"timestamp": jsonable(v.iloc[-1]["timestamp"]), "band": str(last_band), "volume": round(float(v.iloc[-1]["traffic_volume"]), 2)}

    return jsonable(
        {
            "thresholds": thr,
            "records": total,
            "distribution": distribution,
            "latest": latest,
            "by_location": by_location,
            "by_hour": by_hour,
            "by_day": by_day,
            "by_month": by_month,
            "note": "Congestion bands are derived from this dataset's own volume percentiles, not from a universal traffic standard.",
        }
    )

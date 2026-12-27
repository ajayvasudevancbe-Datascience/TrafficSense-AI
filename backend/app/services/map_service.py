"""Location-aware traffic aggregation for the map page (never invents geography)."""
from __future__ import annotations

from typing import Any

import pandas as pd

from app.services.congestion_service import classify_volume, compute_thresholds
from app.utils.jsonable import jsonable


def map_summary(df: pd.DataFrame, mapping: dict[str, Any], low_pct: float = 50.0, high_pct: float = 85.0) -> dict[str, Any]:
    if "traffic_volume" not in df.columns:
        return {"status": "no_volume", "points": [], "locations": [], "reason": "This dataset has no mapped traffic volume column."}
    frame = df.copy()
    frame["traffic_volume"] = pd.to_numeric(frame["traffic_volume"], errors="coerce")
    frame = frame.dropna(subset=["traffic_volume"])
    if frame.empty:
        return {"status": "no_volume", "points": [], "locations": [], "reason": "No numeric traffic volume values in this dataset."}

    thr = compute_thresholds(frame["traffic_volume"], low_pct, high_pct)
    frame["band"] = classify_volume(frame["traffic_volume"], thr)

    has_coords = "latitude" in frame.columns and "longitude" in frame.columns
    if has_coords:
        frame["latitude"] = pd.to_numeric(frame["latitude"], errors="coerce")
        frame["longitude"] = pd.to_numeric(frame["longitude"], errors="coerce")
        frame = frame.dropna(subset=["latitude", "longitude"])
        if len(frame) and ((frame["latitude"].between(-90, 90)) & (frame["longitude"].between(-180, 180))).mean() > 0.8:
            group_col = "location" if "location" in frame.columns else None
            points: list[dict[str, Any]] = []
            if group_col:
                for loc, g in frame.groupby(group_col):
                    mean_vol = float(g["traffic_volume"].mean())
                    band = str(classify_volume(pd.Series([mean_vol]), thr).iloc[0])
                    points.append(
                        {
                            "location": str(loc),
                            "lat": round(float(g["latitude"].mean()), 5),
                            "lon": round(float(g["longitude"].mean()), 5),
                            "records": int(len(g)),
                            "mean_volume": round(mean_vol, 2),
                            "max_volume": round(float(g["traffic_volume"].max()), 2),
                            "congestion": band,
                            "details": {
                                col: g[col].dropna().iloc[-1]
                                for col in ("speed", "vehicle_type", "weather", "road_condition")
                                if col in g.columns and not g[col].dropna().empty
                            },
                        }
                    )
            else:
                for i, row in frame.iterrows():
                    points.append(
                        {
                            "location": f"Point {i}",
                            "lat": round(float(row["latitude"]), 5),
                            "lon": round(float(row["longitude"]), 5),
                            "records": 1,
                            "mean_volume": round(float(row["traffic_volume"]), 2),
                            "max_volume": round(float(row["traffic_volume"]), 2),
                            "congestion": str(row["band"]),
                            "details": {col: row[col] for col in ("speed", "vehicle_type", "weather", "road_condition") if col in frame.columns and pd.notna(row[col])},
                        }
                    )
            points.sort(key=lambda p: p["mean_volume"], reverse=True)
            return jsonable({"status": "ok", "thresholds": thr, "points": points[:500], "locations": [], "reason": None})

    locations: list[dict[str, Any]] = []
    if "location" in frame.columns:
        for loc, g in frame.dropna(subset=["location"]).groupby("location"):
            mean_vol = float(g["traffic_volume"].mean())
            band = str(classify_volume(pd.Series([mean_vol]), thr).iloc[0])
            locations.append(
                {
                    "location": str(loc),
                    "records": int(len(g)),
                    "mean_volume": round(mean_vol, 2),
                    "max_volume": round(float(g["traffic_volume"].max()), 2),
                    "congestion": band,
                }
            )
        locations.sort(key=lambda r: r["mean_volume"], reverse=True)
    return jsonable(
        {
            "status": "no_coordinates" if locations else "no_location",
            "thresholds": thr,
            "points": [],
            "locations": locations,
            "reason": "This dataset has no latitude/longitude columns, so no map can be drawn — only the location table is shown."
            if locations
            else "This dataset has neither coordinates nor a location column, so there is nothing to map.",
        }
    )

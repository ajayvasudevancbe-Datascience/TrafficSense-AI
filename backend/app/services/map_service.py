"""Dataset coordinate summaries used by the map views."""
from __future__ import annotations

from typing import Any

import pandas as pd


def map_view_summary(df: pd.DataFrame) -> dict[str, Any]:
    result: dict[str, Any] = {
        "available": False,
        "reason": "Map view needs mapped latitude and longitude columns in this dataset.",
        "coordinate_records": 0,
        "points": [],
    }
    if "latitude" not in df.columns or "longitude" not in df.columns:
        return result

    coordinates = pd.DataFrame({
        "latitude": pd.to_numeric(df["latitude"], errors="coerce"),
        "longitude": pd.to_numeric(df["longitude"], errors="coerce"),
    })
    coordinates["location"] = df["location"].fillna("Dataset location").astype(str) if "location" in df.columns else "Dataset location"
    if "traffic_volume" in df.columns:
        coordinates["mean_volume"] = pd.to_numeric(df["traffic_volume"], errors="coerce")
    coordinates = coordinates.dropna(subset=["latitude", "longitude"])
    coordinates = coordinates[coordinates["latitude"].between(-90, 90) & coordinates["longitude"].between(-180, 180)]
    if coordinates.empty:
        result["reason"] = "Latitude and longitude columns are mapped, but they contain no valid coordinate pairs."
        return result

    aggregations = {"location": ("location", "first"), "records": ("location", "size")}
    if "mean_volume" in coordinates:
        aggregations["mean_volume"] = ("mean_volume", "mean")
    grouped = coordinates.groupby(["latitude", "longitude"], as_index=False).agg(**aggregations)
    if "mean_volume" not in grouped:
        grouped["mean_volume"] = None
    if len(grouped) > 1000:
        stride = max(1, (len(grouped) + 999) // 1000)
        grouped = grouped.iloc[::stride].head(1000)
    return {
        "available": True,
        "reason": None,
        "coordinate_records": int(len(coordinates)),
        "center": {"latitude": float(coordinates["latitude"].mean()), "longitude": float(coordinates["longitude"].mean())},
        "points": grouped.to_dict(orient="records"),
    }

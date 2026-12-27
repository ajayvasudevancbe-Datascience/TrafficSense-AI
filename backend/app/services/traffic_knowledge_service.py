"""Read the prepared traffic reference datasets without fabricating answers."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.core.config import BASE_DIR


FILES = {
    "traffic": "traffic_data.csv",
    "roads": "road_details.csv",
    "vehicles": "vehicle_data.csv",
    "accidents": "accident_data.csv",
    "weather": "weather_data.csv",
    "signals": "traffic_signals.csv",
    "knowledge": "traffic_knowledge.csv",
}


def dataset_path(name: str) -> Path:
    return BASE_DIR / "datasets" / FILES[name]


def load_reference(name: str) -> pd.DataFrame:
    path = dataset_path(name)
    if not path.is_file():
        raise FileNotFoundError(f"Prepared dataset {FILES[name]} is missing.")
    return pd.read_csv(path)


def knowledge_evidence(question: str = "") -> dict:
    try:
        frames = {name: load_reference(name) for name in FILES}
        out = {
            "available": True,
            "datasets": {name: {"file": FILES[name], "rows": int(len(frame)), "synthetic_rows": int(frame.get("record_source", pd.Series(dtype=str)).astype(str).str.startswith("synthetic").sum())} for name, frame in frames.items()},
        }
        knowledge = frames["knowledge"].fillna("").to_dict(orient="records")
        out["knowledge_entries"] = knowledge[:100]
        summaries = {}
        for name, frame in frames.items():
            source = frame.get("record_source", pd.Series(["unlabelled"] * len(frame))).astype(str)
            numeric = {}
            for column in frame.select_dtypes(include="number").columns:
                values = pd.to_numeric(frame[column], errors="coerce").dropna()
                if len(values):
                    numeric[column] = {"count": int(len(values)), "mean": round(float(values.mean()), 3), "min": round(float(values.min()), 3), "max": round(float(values.max()), 3), "sum": round(float(values.sum()), 3)}
            summaries[name] = {"rows": int(len(frame)), "record_sources": {str(k): int(v) for k, v in source.value_counts().items()}, "numeric": numeric}
            if "road_id" in frame:
                grouped = frame.groupby("road_id", dropna=False)
                summaries[name]["by_road"] = [{"road_id": str(road), "records": int(len(group)), **{column: round(float(pd.to_numeric(group[column], errors="coerce").mean()), 3) for column in frame.select_dtypes(include="number").columns if pd.to_numeric(group[column], errors="coerce").notna().any()}} for road, group in grouped]
        out["summaries"] = summaries
        tokens = {token.lower() for token in question.replace("/", " ").replace("-", " ").split() if len(token) > 2}
        if tokens:
            matches = {}
            for name, frame in frames.items():
                searchable = frame.fillna("").astype(str)
                scores = searchable.apply(lambda row: sum(token in " ".join(row).lower() for token in tokens), axis=1)
                selected = frame.loc[scores[scores > 0].sort_values(ascending=False).head(6).index]
                if not selected.empty:
                    matches[name] = selected.to_dict(orient="records")
            out["matching_records"] = matches
        for name in ("roads", "signals"):
            frame = frames[name]
            out[name] = frame.head(100).to_dict(orient="records")
        return out
    except (OSError, pd.errors.ParserError) as exc:
        return {"available": False, "reason": str(exc)}

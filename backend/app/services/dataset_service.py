"""Dataset ingestion: uploads, column detection, mapping, validation and profiling."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import settings
from app.models import Dataset
from app.utils.jsonable import jsonable, records_to_jsonable

ROLE_TIMESTAMP = ("timestamp", "date_time", "datetime", "date", "time", "recorded_at", "collected_at")
ROLE_TARGET = ("traffic_volume", "traffic", "volume", "vehicle_count", "vehicle", "vehicles", "flow", "count", "demand")
ROLE_LOCATION = ("location", "place", "junction", "road_name", "road", "street", "site", "corridor", "segment", "route", "station", "area", "zone", "city")
ROLE_LAT = ("latitude", "lat")
ROLE_LON = ("longitude", "lng", "lon")
ROLE_ROAD = ("road_condition", "roadcondition", "road_condition_desc", "surface", "pavement", "condition")
ROLE_ACCIDENT = ("accident", "crash", "incident", "collision", "accident_label", "crash_label")
ROLE_WEATHER = ("weather", "temp", "temperature", "rain", "snow", "clouds", "humidity", "wind", "visibility")
ROLE_VEHICLE = ("vehicle_type", "vehicle_class", "vehicle_category", "vehicle_kind", "vehicle")
ROLE_SPEED = ("speed", "velocity", "avg_speed", "average_speed")
ROLE_CONGESTION = ("congestion_level", "congestion_status", "traffic_level", "congestion")

CANONICAL = {
    "timestamp": "timestamp",
    "target": "traffic_volume",
    "location": "location",
    "latitude": "latitude",
    "longitude": "longitude",
    "road_condition": "road_condition",
    "accident_label": "accident_label",
    "vehicle_type": "vehicle_type",
    "speed": "speed",
    "congestion_level": "congestion_level",
}

MAX_PREVIEW = 15


class DatasetError(ValueError):
    """Raised when a file cannot be used as a traffic dataset."""


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    seen: dict[str, int] = {}
    new_cols = []
    for col in df.columns:
        name = str(col).strip().lower()
        name = re.sub(r"[^0-9a-z]+", "_", name).strip("_") or "col"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        new_cols.append(name)
    df = df.copy()
    df.columns = new_cols
    return df


def _looks_datetime(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        return False
    sample = series.dropna().astype(str).head(200)
    if len(sample) == 0:
        return False
    parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    return bool(parsed.notna().mean() >= 0.85)


def _match(col: str, hints: tuple[str, ...]) -> bool:
    return any(h == col or h in col for h in hints)


def detect_roles(df: pd.DataFrame) -> dict[str, Any]:
    """Identify numeric / categorical / datetime columns and a suggested column mapping."""
    numeric, categorical, datetimes = [], [], []
    for col in df.columns:
        s = df[col]
        if _looks_datetime(s):
            datetimes.append(col)
        elif pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            numeric.append(col)
        else:
            categorical.append(col)

    def first(cols: list[str], hints: tuple[str, ...], exclude: set[str] | None = None) -> str | None:
        exclude = exclude or set()
        scored = []
        for c in cols:
            if c in exclude:
                continue
            for rank, h in enumerate(hints):
                if h == c or h in c:
                    scored.append((rank, c))
                    break
        scored.sort()
        return scored[0][1] if scored else None

    used: set[str] = set()
    timestamp = first(datetimes, ROLE_TIMESTAMP) or (datetimes[0] if datetimes and not _match(datetimes[0], ROLE_WEATHER) else None)
    if timestamp:
        used.add(timestamp)
    target = first(numeric, ROLE_TARGET, used)
    if target is None and numeric:
        # fall back to the numeric column with the largest variance
        variances = {c: float(df[c].dropna().var() or 0) for c in numeric if c not in used}
        if variances:
            target = max(variances, key=variances.get)
    if target:
        used.add(target)
    latitude = first(numeric, ROLE_LAT)
    longitude = first(numeric, ROLE_LON)
    location = first(categorical, ROLE_LOCATION) or first(numeric, ROLE_LOCATION)
    road_condition = first(categorical, ROLE_ROAD)
    accident_label = first(categorical, ROLE_ACCIDENT) or first(numeric, ROLE_ACCIDENT)
    vehicle_type = first(categorical, ROLE_VEHICLE)
    speed = first(numeric, ROLE_SPEED)
    congestion_level = first(categorical, ROLE_CONGESTION) or first(numeric, ROLE_CONGESTION)
    weather = [c for c in (numeric + categorical) if _match(c, ROLE_WEATHER) and c not in used]
    return {
        "numeric": numeric,
        "categorical": categorical,
        "datetime": datetimes,
        "suggested": {
            "timestamp": timestamp,
            "target": target,
            "location": location,
            "latitude": latitude,
            "longitude": longitude,
            "weather": weather,
            "road_condition": road_condition,
            "accident_label": accident_label,
            "vehicle_type": vehicle_type,
            "speed": speed,
            "congestion_level": congestion_level,
        },
    }


def read_dataframe(filename: str, content: bytes) -> pd.DataFrame:
    """Read CSV / XLSX / JSON bytes into a DataFrame."""
    name = (filename or "").lower()
    if name.endswith(".csv"):
        try:
            return pd.read_csv(io.BytesIO(content))
        except Exception as exc:  # noqa: BLE001
            raise DatasetError(f"Could not parse the CSV file: {exc}") from exc
    if name.endswith((".xlsx", ".xls")):
        try:
            return pd.read_excel(io.BytesIO(content))
        except Exception as exc:  # noqa: BLE001
            raise DatasetError(f"Could not parse the Excel file: {exc}") from exc
    if name.endswith(".json"):
        try:
            raw = json.loads(content.decode("utf-8"))
        except Exception:
            try:
                return pd.read_json(io.BytesIO(content))
            except Exception as exc:  # noqa: BLE001
                raise DatasetError(f"Could not parse the JSON file: {exc}") from exc
        try:
            if isinstance(raw, dict):
                for key in ("data", "records", "items", "results"):
                    if isinstance(raw.get(key), list):
                        raw = raw[key]
                        break
                else:
                    raise DatasetError("JSON object has no list of records (expected a list or {'data': [...]}).")
            if not isinstance(raw, list) or not raw:
                raise DatasetError("JSON file is not a non-empty list of records.")
            return pd.json_normalize(raw)
        except DatasetError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise DatasetError(f"Could not parse the JSON file: {exc}") from exc
    raise DatasetError("Unsupported file type. Upload a .csv, .xlsx or .json file.")


def validate_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Check the dataframe is usable; returns a validation note. Raises DatasetError when not."""
    if df is None or df.empty:
        raise DatasetError("The file has no rows.")
    if len(df.columns) < 2:
        raise DatasetError("The file needs at least two columns (a timestamp or a measure plus another field).")
    roles = detect_roles(df)
    if not roles["numeric"]:
        raise DatasetError(
            "No numeric column found — a traffic dataset needs at least one numeric measure such as traffic_volume or vehicle_count."
        )
    if roles["suggested"]["target"] is None:
        raise DatasetError("Could not find a numeric column to use as the traffic volume target.")
    return {
        "rows": int(len(df)),
        "columns": len(df.columns),
        "numeric_columns": len(roles["numeric"]),
        "has_timestamp": bool(roles["suggested"]["timestamp"]),
    }


def build_profile(df: pd.DataFrame, mapping: dict[str, Any]) -> dict[str, Any]:
    roles = detect_roles(df)
    missing = {}
    for col in df.columns:
        n = int(df[col].isna().sum())
        missing[col] = {"count": n, "pct": round(100.0 * n / max(len(df), 1), 2)}
    dtypes = {}
    for col in df.columns:
        if col in roles["datetime"]:
            dtypes[col] = "datetime"
        elif col in roles["numeric"]:
            dtypes[col] = "numeric"
        else:
            dtypes[col] = "categorical"
    return jsonable(
        {
            "rows": int(len(df)),
            "columns": list(map(str, df.columns)),
            "dtypes": dtypes,
            "numeric_columns": roles["numeric"],
            "categorical_columns": roles["categorical"],
            "datetime_columns": roles["datetime"],
            "missing": missing,
            "duplicates": int(df.duplicated().sum()),
            "mapping": mapping,
        }
    )


def apply_mapping(df: pd.DataFrame, mapping: dict[str, Any]) -> pd.DataFrame:
    """Rename the mapped columns to canonical names and parse the timestamp."""
    out = df.copy()
    rename: dict[str, str] = {}
    for role, canonical in CANONICAL.items():
        col = mapping.get(role)
        if col and col in out.columns and col != canonical and canonical not in out.columns:
            rename[col] = canonical
    if rename:
        out = out.rename(columns=rename)
    if "timestamp" in out.columns:
        parsed = pd.to_datetime(out["timestamp"], errors="coerce", format="mixed")
        if parsed.notna().mean() > 0.7:
            out["timestamp"] = parsed
        else:
            out = out.drop(columns=["timestamp"])
    for num_col in ("traffic_volume", "latitude", "longitude"):
        if num_col in out.columns:
            out[num_col] = pd.to_numeric(out[num_col], errors="coerce")
    return out


def merge_mapping(suggested: dict[str, Any], updates: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(suggested)
    if updates:
        for key, value in updates.items():
            if value is not None:
                out[key] = value
    return out


# ------------------------------------------------------------------ persistence helpers
def _dataset_dict(row: Dataset) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "original_filename": row.original_filename,
        "source": row.source,
        "rows": row.rows,
        "columns": json.loads(row.columns_json or "[]"),
        "mapping": json.loads(row.mapping_json or "{}"),
        "profile": json.loads(row.profile_json or "{}"),
        "uploaded_at": jsonable(row.uploaded_at),
    }


def dataset_to_dict(row: Dataset) -> dict[str, Any]:
    return _dataset_dict(row)


def get_dataset(db, dataset_id: int) -> Dataset | None:
    return db.get(Dataset, dataset_id)


def load_dataset_frame(row: Dataset) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read the stored file and return (canonical dataframe, mapping)."""
    path = Path(row.stored_path)
    if not path.exists():
        raise DatasetError("The stored file for this dataset is missing from disk.")
    df = read_dataframe(path.name, path.read_bytes())
    df = normalize_columns(df)
    mapping = json.loads(row.mapping_json or "{}")
    return apply_mapping(df, mapping), mapping


def save_dataset(db, df: pd.DataFrame, *, name: str, filename: str, content: bytes, source: str) -> Dataset:
    """Validate, profile and persist a dataset (file on disk + SQLite row)."""
    df = normalize_columns(df)
    validate_dataframe(df)
    roles = detect_roles(df)
    mapping = merge_mapping(roles["suggested"], None)
    profile = build_profile(df, mapping)
    settings.ensure_dirs()
    stored = settings.upload_dir / f"{int(pd.Timestamp.now().timestamp() * 1000)}_{re.sub(r'[^A-Za-z0-9_.-]+', '_', filename)}"
    stored.write_bytes(content)
    row = Dataset(
        name=name or filename,
        original_filename=filename,
        stored_path=str(stored),
        source=source,
        rows=int(len(df)),
        columns_json=json.dumps(list(map(str, df.columns))),
        mapping_json=json.dumps(mapping),
        profile_json=json.dumps(profile),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def ingest_upload(db, filename: str, content: bytes) -> Dataset:
    if not content:
        raise DatasetError("The uploaded file is empty.")
    df = read_dataframe(filename, content)
    return save_dataset(db, df, name=Path(filename).stem or filename, filename=filename, content=content, source="upload")


def ingest_sample(db) -> Dataset:
    """Register the bundled synthetic sample dataset (labelled sample data, never live traffic)."""
    existing = db.query(Dataset).filter(Dataset.source == "sample").first()
    if existing:
        return existing
    path = settings.sample_path
    if not path.exists():
        raise DatasetError("The bundled sample dataset is missing from the backend/datasets folder.")
    content = path.read_bytes()
    df = pd.read_csv(io.BytesIO(content))
    df = normalize_columns(df)
    roles = detect_roles(df)
    mapping = merge_mapping(roles["suggested"], None)
    profile = build_profile(df, mapping)
    settings.ensure_dirs()
    stored = settings.upload_dir / "sample_traffic.csv"
    stored.write_bytes(content)
    row = Dataset(
        name="Sample traffic data (synthetic)",
        original_filename="sample_traffic.csv",
        stored_path=str(stored),
        source="sample",
        rows=int(len(df)),
        columns_json=json.dumps(list(map(str, df.columns))),
        mapping_json=json.dumps(mapping),
        profile_json=json.dumps(profile),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def preview(frame: pd.DataFrame, limit: int = MAX_PREVIEW) -> dict[str, Any]:
    head = frame.head(limit)
    return {"columns": list(map(str, head.columns)), "rows": records_to_jsonable(head.to_dict(orient="records"))}


def dataset_frame_and_mapping(db, dataset_id: int) -> tuple[Dataset, pd.DataFrame, dict[str, Any]]:
    row = get_dataset(db, dataset_id)
    if row is None:
        raise DatasetError(f"Dataset {dataset_id} was not found.")
    df, mapping = load_dataset_frame(row)
    return row, df, mapping

"""Auditable Random Forest training, inference, and observation alert pipeline."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.core.config import BASE_DIR, settings

LABELS = ["Low", "Medium", "High"]
MODEL_TYPES = ("congestion", "road_risk")


class RiskTrainingError(ValueError):
    """Raised when required source data cannot support an honest model run."""


def _clean_csv(name: str) -> pd.DataFrame:
    path = BASE_DIR / "datasets" / name
    if not path.is_file():
        raise RiskTrainingError(f"Required training dataset {name} is missing. Run datasets/prepare_training_datasets.py first.")
    frame = pd.read_csv(path)
    frame.columns = [str(col).strip().lower() for col in frame.columns]
    frame = frame.drop_duplicates().reset_index(drop=True)
    if "timestamp" in frame:
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce", format="mixed")
    return frame


def training_catalog() -> list[dict[str, Any]]:
    catalog = []
    for name in ("traffic_data.csv", "road_details.csv", "vehicle_data.csv", "accident_data.csv", "weather_data.csv", "traffic_signals.csv", "traffic_knowledge.csv"):
        path = BASE_DIR / "datasets" / name
        if not path.is_file():
            catalog.append({"name": name, "status": "missing", "rows": 0, "observed_rows": 0, "synthetic_rows": 0})
            continue
        frame = pd.read_csv(path)
        source = frame.get("record_source", pd.Series(["unlabelled"] * len(frame))).astype(str)
        catalog.append({
            "name": name,
            "status": "available",
            "rows": int(len(frame)),
            "observed_rows": int(source.str.startswith("observed").sum()),
            "synthetic_rows": int(source.eq("synthetic").sum()),
            "record_sources": {str(key): int(value) for key, value in source.value_counts().items()},
        })
    return catalog


def _time_split(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    ordered = frame.sort_values("timestamp", kind="stable").reset_index(drop=True)
    unique_times = pd.Series(ordered["timestamp"].dropna().unique()).sort_values(ignore_index=True)
    split_time_index = int(len(unique_times) * 0.8)
    if split_time_index < 1 or split_time_index >= len(unique_times):
        raise RiskTrainingError("At least two distinct timestamps are required for a time-ordered train/test split.")
    split_time = unique_times.iloc[split_time_index]
    train = ordered[ordered["timestamp"] < split_time].copy()
    test = ordered[ordered["timestamp"] >= split_time].copy()
    if len(train) < 30 or len(test) < 10:
        raise RiskTrainingError("At least 40 cleaned records are required for a time-ordered training and test split.")
    return train, test


def _pipeline(features: pd.DataFrame) -> Pipeline:
    numeric = [col for col in features.columns if pd.api.types.is_numeric_dtype(features[col]) and not pd.api.types.is_bool_dtype(features[col])]
    categorical = [col for col in features.columns if col not in numeric]
    steps = []
    if numeric:
        steps.append(("numeric", SimpleImputer(strategy="median", add_indicator=True), numeric))
    if categorical:
        categorical_pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ])
        steps.append(("categorical", categorical_pipe, categorical))
    if not steps:
        raise RiskTrainingError("No usable features remain after data cleaning.")
    preprocess = ColumnTransformer(steps, remainder="drop")
    classifier = RandomForestClassifier(
        n_estimators=180,
        min_samples_leaf=3,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=1,
    )
    return Pipeline([("preprocess", preprocess), ("classifier", classifier)])


def _score(model: Pipeline, x_train: pd.DataFrame, y_train: pd.Series, x_test: pd.DataFrame, y_test: pd.Series) -> dict[str, Any]:
    model.fit(x_train, y_train)
    predicted = model.predict(x_test)
    labels = [label for label in LABELS if label in set(y_train.astype(str)) | set(y_test.astype(str))]
    metrics = {
        "accuracy": round(float(accuracy_score(y_test, predicted)), 4),
        "precision": round(float(precision_score(y_test, predicted, labels=labels, average="macro", zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, predicted, labels=labels, average="macro", zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, predicted, labels=labels, average="macro", zero_division=0)), 4),
    }
    return {"metrics": metrics, "confusion_matrix": confusion_matrix(y_test, predicted, labels=LABELS).tolist(), "class_labels": LABELS}


def _calendar(frame: pd.DataFrame) -> pd.DataFrame:
    result = pd.DataFrame(index=frame.index)
    stamp = pd.to_datetime(frame["timestamp"], errors="coerce", format="mixed")
    result["hour"] = stamp.dt.hour
    result["day_of_week"] = stamp.dt.day_of_week
    result["month"] = stamp.dt.month
    result["is_weekend"] = stamp.dt.day_of_week.ge(5).astype(float)
    return result


def _congestion_training_data() -> tuple[pd.DataFrame, pd.Series, str, dict[str, Any]]:
    traffic = _clean_csv("traffic_data.csv")
    weather = _clean_csv("weather_data.csv")
    traffic = traffic[traffic["record_source"].astype(str).str.startswith("observed")].copy()
    weather = weather[weather["record_source"].astype(str).str.startswith("observed")].copy()
    frame = traffic.merge(weather.drop(columns=["road_id", "timestamp", "record_source"], errors="ignore"), on="observation_id", how="left", validate="one_to_one")
    frame["traffic_volume"] = pd.to_numeric(frame["traffic_volume"], errors="coerce")
    frame = frame.dropna(subset=["timestamp", "traffic_volume"]).sort_values("timestamp", kind="stable")
    if frame["timestamp"].duplicated().any():
        numeric_cols = frame.select_dtypes(include=[np.number]).columns.tolist()
        aggregations = {col: "mean" for col in numeric_cols if col != "observation_id"}
        for col in frame.select_dtypes(exclude=[np.number, "datetime"]).columns:
            if col not in {"observation_id", "record_source"}:
                aggregations[col] = "first"
        aggregations["timestamp"] = "first"
        frame = frame.groupby("timestamp", as_index=False).agg(aggregations).sort_values("timestamp", kind="stable")
    train_frame, test_frame = _time_split(frame)
    lower, upper = np.quantile(train_frame["traffic_volume"].to_numpy(dtype=float), [0.50, 0.85])
    boundaries = [-np.inf, float(lower), float(upper), np.inf]
    train_y = pd.cut(train_frame["traffic_volume"], bins=boundaries, labels=LABELS, include_lowest=True).astype(str)
    test_y = pd.cut(test_frame["traffic_volume"], bins=boundaries, labels=LABELS, include_lowest=True).astype(str)
    use_cols = [col for col in ("weather", "temperature_c", "rain_mm", "snow_mm", "cloud_pct", "holiday") if col in frame]
    train_x = pd.concat([_calendar(train_frame), train_frame[use_cols]], axis=1).reset_index(drop=True)
    test_x = pd.concat([_calendar(test_frame), test_frame[use_cols]], axis=1).reset_index(drop=True)
    source = "Observed UCI Metro Interstate traffic and weather; congestion labels are derived from training-only P50/P85 traffic-volume thresholds."
    return train_x, train_y.reset_index(drop=True), source, {"low": float(lower), "high": float(upper), "test_rows": len(test_x), "test_y": test_y, "test_x": test_x}


def _road_risk_training_data() -> tuple[pd.DataFrame, pd.Series, str, dict[str, pd.DataFrame]]:
    vehicles = _clean_csv("vehicle_data.csv")
    weather = _clean_csv("weather_data.csv")
    roads = _clean_csv("road_details.csv")
    signals = _clean_csv("traffic_signals.csv")
    accidents = _clean_csv("accident_data.csv")
    vehicles = vehicles[vehicles["record_source"].eq("synthetic")]
    weather = weather[weather["record_source"].eq("synthetic")]
    roads = roads[roads["record_source"].eq("synthetic")]
    signals = signals[signals["record_source"].eq("synthetic")]
    accidents = accidents[accidents["record_source"].eq("synthetic")]
    frame = vehicles.merge(weather.drop(columns=["road_id", "timestamp", "record_source"], errors="ignore"), on="observation_id", how="inner", validate="one_to_one")
    frame = frame.merge(accidents.drop(columns=["road_id", "timestamp", "record_source"], errors="ignore"), on="observation_id", how="inner", validate="one_to_one")
    roads = roads.rename(columns={"road_condition": "base_road_condition"})
    frame = frame.merge(roads.drop(columns=["road_name", "record_source"], errors="ignore"), on="road_id", how="left", validate="many_to_one")
    frame = frame.merge(signals.drop(columns=["record_source"], errors="ignore"), on="road_id", how="left", validate="many_to_one")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce", format="mixed")
    frame = frame.dropna(subset=["timestamp", "road_risk_label"])
    features = _calendar(frame)
    for col in (
        "road_class", "lanes", "speed_limit_kmph", "road_capacity_veh_hr", "urban", "road_condition", "base_road_condition",
        "traffic_volume", "vehicle_count", "average_speed_kmph", "weather", "temperature_c", "rain_mm",
        "snow_mm", "cloud_pct", "visibility_km", "signal_count", "avg_cycle_sec", "signal_coordination",
        "historical_accidents_30d",
    ):
        if col in frame:
            features[col] = frame[col].to_numpy()
    features["timestamp"] = frame["timestamp"].to_numpy()
    features["road_risk_label"] = frame["road_risk_label"].astype(str).to_numpy()
    train_frame, test_frame = _time_split(features)
    drop = {"timestamp", "road_risk_label"}
    x_train = train_frame.drop(columns=list(drop)).reset_index(drop=True)
    x_test = test_frame.drop(columns=list(drop)).reset_index(drop=True)
    y_train = train_frame["road_risk_label"].reset_index(drop=True)
    y_test = test_frame["road_risk_label"].reset_index(drop=True)
    source = "Synthetic, labeled road/vehicle/weather/signal/incident records. Metrics measure this synthetic holdout only; validate against real local incident labels before operational use."
    return x_train, y_train, source, {"test_x": x_test, "test_y": y_test}


def train_all_models() -> list[dict[str, Any]]:
    """Train both required Random Forest classifiers and return metrics plus in-memory artifacts."""
    congestion_x, congestion_y, congestion_source, congestion_extra = _congestion_training_data()
    x_test = congestion_extra["test_x"]
    y_test = congestion_extra["test_y"].reset_index(drop=True)
    congestion_pipeline = _pipeline(congestion_x)
    congestion_scored = _score(congestion_pipeline, congestion_x, congestion_y, x_test, y_test)
    congestion_artifact = {
        "model": congestion_pipeline,
        "features": list(congestion_x.columns),
        "classes": LABELS,
        "type": "congestion",
        "thresholds": {"low": congestion_extra["low"], "high": congestion_extra["high"]},
        "training_source": congestion_source,
    }
    congestion_result = {
        "model_type": "congestion", "model_name": "RandomForestClassifier", "algorithm": "Random Forest Classifier",
        "metrics": congestion_scored["metrics"], "confusion_matrix": congestion_scored["confusion_matrix"],
        "class_labels": congestion_scored["class_labels"], "features": list(congestion_x.columns),
        "train_samples": int(len(congestion_x)), "test_samples": int(len(x_test)), "training_source": congestion_source,
        "_artifact": congestion_artifact,
    }

    risk_x, risk_y, risk_source, risk_extra = _road_risk_training_data()
    risk_pipeline = _pipeline(risk_x)
    risk_scored = _score(risk_pipeline, risk_x, risk_y, risk_extra["test_x"], risk_extra["test_y"])
    risk_artifact = {
        "model": risk_pipeline, "features": list(risk_x.columns), "classes": LABELS,
        "type": "road_risk", "training_source": risk_source,
    }
    risk_result = {
        "model_type": "road_risk", "model_name": "RandomForestClassifier", "algorithm": "Random Forest Classifier",
        "metrics": risk_scored["metrics"], "confusion_matrix": risk_scored["confusion_matrix"],
        "class_labels": risk_scored["class_labels"], "features": list(risk_x.columns),
        "train_samples": int(len(risk_x)), "test_samples": int(len(risk_extra["test_x"])), "training_source": risk_source,
        "_artifact": risk_artifact,
    }
    return [congestion_result, risk_result]


def save_artifact(artifact: dict[str, Any], model_type: str) -> str:
    if model_type not in MODEL_TYPES:
        raise RiskTrainingError("Unknown risk model type.")
    settings.ensure_dirs()
    path = settings.risk_models_dir / f"{model_type}_random_forest.joblib"
    joblib.dump(artifact, path, compress=3)
    return str(path)


def load_artifact(path: str) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_file():
        raise RiskTrainingError("A saved risk model artifact is missing. Train the risk models again.")
    return joblib.load(file_path)


def dataset_features(df: pd.DataFrame, mapping: dict[str, Any], features: list[str]) -> pd.DataFrame:
    """Build prediction-time fields from only values present in the selected dataset."""
    frame = df.copy()
    result = pd.DataFrame(index=frame.index)
    if "timestamp" in frame:
        result = pd.concat([result, _calendar(frame)], axis=1)
    aliases = {
        "temperature_c": ("temperature_c", "temp", "temperature"),
        "rain_mm": ("rain_mm", "rain_1h", "rain"),
        "snow_mm": ("snow_mm", "snow_1h", "snow"),
        "cloud_pct": ("cloud_pct", "clouds_all", "clouds"),
        "average_speed_kmph": ("average_speed_kmph", "speed", "avg_speed"),
        "lanes": ("lanes", "lane_count"),
        "speed_limit_kmph": ("speed_limit_kmph", "speed_limit"),
        "road_capacity_veh_hr": ("road_capacity_veh_hr", "road_capacity", "capacity"),
        "signal_count": ("signal_count", "traffic_signals", "signals_count"),
        "avg_cycle_sec": ("avg_cycle_sec", "signal_cycle_seconds"),
    }
    direct = (
        "weather", "road_condition", "traffic_volume", "vehicle_count", "visibility_km", "urban",
        "holiday", "road_class", "signal_coordination", "historical_accidents_30d",
    )
    for col in direct:
        if col in frame:
            result[col] = frame[col]
    if "base_road_condition" not in result and "road_condition" in frame:
        result["base_road_condition"] = frame["road_condition"]
    for target, candidates in aliases.items():
        col = next((name for name in candidates if name in frame), None)
        if col:
            result[target] = frame[col]
    if "weather" not in result and isinstance(mapping.get("weather"), list):
        source_cols = [c for c in mapping["weather"] if c in frame and not pd.api.types.is_numeric_dtype(frame[c])]
        if source_cols:
            result["weather"] = frame[source_cols[0]]
    for feature in features:
        if feature not in result:
            result[feature] = np.nan
    return result[features].replace([np.inf, -np.inf], np.nan)


def infer_rows(df: pd.DataFrame, mapping: dict[str, Any], congestion_artifact: dict[str, Any], risk_artifact: dict[str, Any]) -> list[dict[str, Any]]:
    if df.empty:
        raise RiskTrainingError("The selected dataset has no rows to predict.")
    cx = dataset_features(df, mapping, congestion_artifact["features"])
    rx = dataset_features(df, mapping, risk_artifact["features"])
    congestion_model = congestion_artifact["model"]
    risk_model = risk_artifact["model"]
    congestion_labels = congestion_model.predict(cx).astype(str)
    congestion_probabilities = congestion_model.predict_proba(cx)
    risk_labels = risk_model.predict(rx).astype(str)
    risk_probabilities = risk_model.predict_proba(rx)
    volume = pd.to_numeric(df["traffic_volume"], errors="coerce") if "traffic_volume" in df else pd.Series(np.nan, index=df.index)
    valid_volume = volume.dropna()
    observed_band = pd.Series(None, index=df.index, dtype=object)
    volume_alerts = pd.Series(False, index=df.index)
    anomaly = pd.Series(0.0, index=df.index)
    if len(valid_volume):
        low, high = np.quantile(valid_volume.to_numpy(dtype=float), [0.5, 0.85])
        observed_band = pd.cut(volume, [-np.inf, low, high, np.inf], labels=LABELS, include_lowest=True).astype(object)
        cutoff = float(valid_volume.quantile(0.95))
        volume_alerts = volume.ge(cutoff).fillna(False)
        median = float(valid_volume.median())
        mad = float((valid_volume - median).abs().median())
        if mad > 0:
            anomaly = ((0.6745 * (volume - median) / mad).replace([np.inf, -np.inf], np.nan).fillna(0)).round(3)
    road_col = next((col for col in ("location", "road_name", "road", "road_id", "junction") if col in df), None)
    time_col = df["timestamp"] if "timestamp" in df else pd.Series(None, index=df.index)
    c_classes = [str(x) for x in congestion_model.classes_]
    r_classes = [str(x) for x in risk_model.classes_]
    output=[]
    for pos, idx in enumerate(df.index):
        c_probs = {label: float(congestion_probabilities[pos, c_classes.index(label)]) for label in LABELS if label in c_classes}
        r_probs = {label: float(risk_probabilities[pos, r_classes.index(label)]) for label in LABELS if label in r_classes}
        risk_score = 15 * r_probs.get("Low", 0) + 50 * r_probs.get("Medium", 0) + 90 * r_probs.get("High", 0)
        raw_time = time_col.loc[idx]
        timestamp = None if pd.isna(raw_time) else pd.Timestamp(raw_time).isoformat()
        road_value = df.loc[idx, road_col] if road_col else None
        output.append({
            "source_row": int(pos),
            "road_name": str(road_value).strip() if pd.notna(road_value) and str(road_value).strip() else "Unspecified road",
            "timestamp": timestamp,
            "actual_volume": float(volume.loc[idx]) if pd.notna(volume.loc[idx]) else None,
            "actual_congestion": str(observed_band.loc[idx]) if pd.notna(observed_band.loc[idx]) else None,
            "predicted_congestion": str(congestion_labels[pos]),
            "congestion_confidence": round(max(c_probs.values(), default=0.0), 4),
            "predicted_risk": str(risk_labels[pos]),
            "road_risk_score": round(float(np.clip(risk_score, 0, 100)), 2),
            "volume_alert": bool(volume_alerts.loc[idx]),
            "abnormal_traffic": bool(abs(float(anomaly.loc[idx])) >= 3.5),
            "anomaly_score": float(anomaly.loc[idx]) if pd.notna(anomaly.loc[idx]) else None,
        })
    return output


def model_run_payload(row) -> dict[str, Any]:
    return {
        "id": row.id, "model_type": row.model_type, "model_name": row.model_name, "algorithm": row.algorithm,
        "metrics": json.loads(row.metrics_json or "{}"), "confusion_matrix": json.loads(row.confusion_json or "[]"),
        "class_labels": json.loads(row.class_labels_json or "[]"), "features": json.loads(row.features_json or "[]"),
        "training_source": row.training_source, "train_samples": row.train_samples, "test_samples": row.test_samples,
        "created_at": row.created_at.isoformat() if row.created_at else None, "has_artifact": Path(row.artifact_path).is_file() if row.artifact_path else False,
    }

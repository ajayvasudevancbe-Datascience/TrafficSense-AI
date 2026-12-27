"""Accident risk classification — only when the dataset carries real accident labels."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

from app.services.congestion_service import classify_volume, compute_thresholds
from app.utils.jsonable import jsonable


def _unavailable(reason: str, detail: str) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "reason": reason,
        "detail": detail,
        "statement": "No accident-risk model is shown because this dataset cannot support one. Upload a dataset with a real accident/crash label column to enable it.",
    }


def accident_risk_analysis(df: pd.DataFrame, mapping: dict[str, Any]) -> dict[str, Any]:
    label_col = "accident_label" if "accident_label" in df.columns else mapping.get("accident_label")
    if not label_col or label_col not in df.columns:
        return _unavailable(
            "No accident or crash label column was found in this dataset.",
            "The dataset has no column mapped as an accident label, so a supervised accident-risk classifier cannot be trained.",
        )

    labels = df[label_col]
    frame = df.copy()
    frame[label_col] = labels
    frame = frame.dropna(subset=[label_col])
    if frame.empty:
        return _unavailable("The accident label column is empty.", "Every value in the accident label column is missing.")

    y_raw = frame[label_col]
    if pd.api.types.is_numeric_dtype(y_raw):
        classes = sorted(set(y_raw.dropna().astype(float).unique()))
        if len(classes) < 2:
            return _unavailable("The accident label has only one class.", "A classifier needs at least two classes in the label column.")
        if len(classes) > 10:
            return _unavailable("The mapped accident label is not a categorical target.", "The mapped numeric label has more than 10 distinct values; choose a binary or categorical incident label instead.")
        y = (y_raw.astype(float) != classes[0]).astype(int)
    else:
        cats = y_raw.astype(str).str.strip()
        counts = cats.value_counts()
        if len(counts) < 2:
            return _unavailable("The accident label has only one class.", "A classifier needs at least two classes in the label column.")
        if len(counts) > 10:
            return _unavailable("The mapped accident label has too many categories.", "The label has more than 10 distinct categories; map a focused incident/accident label instead.")
        pos_label = str(counts.index[0])
        y = (cats == pos_label).astype(int) if len(counts) == 2 else (cats != str(counts.index[-1])).astype(int)

    if len(y) < 40 or int(y.sum()) < 5 or int((1 - y).sum()) < 5:
        return _unavailable(
            "Too few labelled examples to train a trustworthy classifier.",
            f"The label column has {int(y.sum())} positive and {int((1 - y).sum())} negative examples; at least 5 of each and 40 rows are required.",
        )

    numeric_cols = [c for c in frame.columns if c != label_col and pd.api.types.is_numeric_dtype(frame[c]) and not pd.api.types.is_bool_dtype(frame[c])]
    feature_frame = frame[numeric_cols].copy()
    if "timestamp" in frame.columns and pd.api.types.is_datetime64_any_dtype(frame["timestamp"]):
        feature_frame["hour"] = frame["timestamp"].dt.hour
        feature_frame["dayofweek"] = frame["timestamp"].dt.day_of_week
    for c in ("location", "weather_main", "weather", "road_condition"):
        if c in frame.columns and c != label_col:
            codes = frame[c].astype(str).astype("category").cat.codes
            feature_frame[c] = codes
    feature_frame = feature_frame.apply(pd.to_numeric, errors="coerce").fillna(feature_frame.median(numeric_only=True)).fillna(0)
    if feature_frame.shape[1] == 0:
        return _unavailable("No usable feature columns.", "No numeric or categorical features were available to train an accident-risk model.")

    X_train, X_test, y_train, y_test = train_test_split(feature_frame, y, test_size=0.25, random_state=42, stratify=y)
    model = GradientBoostingClassifier(random_state=42, n_estimators=80, max_depth=2)
    model.fit(X_train, y_train)
    proba = model.predict_proba(X_test)[:, 1]
    pred = (proba >= 0.5).astype(int)

    try:
        auc = round(float(roc_auc_score(y_test, proba)), 4)
    except Exception:  # noqa: BLE001
        auc = None
    metrics = {
        "accuracy": round(float(accuracy_score(y_test, pred)), 4),
        "precision": round(float(precision_score(y_test, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, pred, zero_division=0)), 4),
        "roc_auc": auc,
        "brier_score": round(float(brier_score_loss(y_test, proba)), 4),
    }
    cm = confusion_matrix(y_test, pred).tolist()
    categories = np.where(proba < 0.33, "Low", np.where(proba < 0.66, "Medium", "High"))
    cat_counts = pd.Series(categories).value_counts()
    risk_categories = [{"risk": r, "records": int(cat_counts.get(r, 0))} for r in ("Low", "Medium", "High")]

    return jsonable(
        {
            "status": "available",
            "label_column": label_col,
            "positive_class": "accident present" if y.sum() <= (1 - y).sum() else "majority class",
            "rows": int(len(frame)),
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "features": list(map(str, feature_frame.columns)),
            "metrics": metrics,
            "confusion_matrix": cm,
            "risk_categories": risk_categories,
            "calibrated": False,
            "statement": "These are model risk scores — estimates based on the labelled data, not calibrated accident probabilities. Use them for ranking and exploration only.",
        }
    )

"""Exploratory data analysis: statistics, missing values, duplicates, outliers, correlations and charts."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402

from app.utils.jsonable import jsonable  # noqa: E402

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _numeric_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]


def _categorical_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_datetime64_any_dtype(df[c])]


def _safe_num(v: Any) -> float | None:
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, 4)
    except Exception:
        return None


def run_eda(df: pd.DataFrame, mapping: dict[str, Any]) -> dict[str, Any]:
    """Descriptive statistics, missing values, duplicates, outliers and correlations."""
    numeric = _numeric_cols(df)
    categorical = _categorical_cols(df)

    describe = {}
    if numeric:
        desc = df[numeric].describe().T
        for col, row in desc.iterrows():
            describe[col] = {k: _safe_num(v) for k, v in row.items()}

    missing = {}
    for col in df.columns:
        n = int(df[col].isna().sum())
        missing[col] = {"count": n, "pct": round(100.0 * n / max(len(df), 1), 2)}

    duplicates = int(df.duplicated().sum())

    outliers = {}
    for col in numeric:
        series = df[col].dropna()
        if len(series) < 4:
            continue
        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        if iqr == 0:
            outliers[col] = {"count": 0, "pct": 0.0, "lower": _safe_num(q1), "upper": _safe_num(q3)}
            continue
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        count = int(((series < lower) | (series > upper)).sum())
        outliers[col] = {"count": count, "pct": round(100.0 * count / len(series), 2), "lower": _safe_num(lower), "upper": _safe_num(upper)}

    correlations: dict[str, Any] = {"matrix": {}, "top_pairs": []}
    if len(numeric) >= 2:
        corr = df[numeric].corr(numeric_only=True)
        correlations["matrix"] = {c: {c2: _safe_num(corr.loc[c, c2]) for c2 in numeric} for c in numeric}
        pairs = []
        for i, a in enumerate(numeric):
            for b in numeric[i + 1 :]:
                v = corr.loc[a, b]
                if pd.notna(v):
                    pairs.append({"a": a, "b": b, "correlation": _safe_num(v)})
        pairs.sort(key=lambda p: abs(p["correlation"] or 0), reverse=True)
        correlations["top_pairs"] = pairs[:8]

    categorical_summary = {}
    for col in categorical[:6]:
        vc = df[col].astype(str).value_counts().head(10)
        categorical_summary[col] = [{"value": str(k), "count": int(v)} for k, v in vc.items()]

    target_info: dict[str, Any] = {}
    target = "traffic_volume" if "traffic_volume" in df.columns else None
    if target and pd.api.types.is_numeric_dtype(df[target]):
        s = df[target].dropna()
        target_info = {
            "column": target,
            "count": int(len(s)),
            "mean": _safe_num(s.mean()),
            "median": _safe_num(s.median()),
            "min": _safe_num(s.min()),
            "max": _safe_num(s.max()),
            "std": _safe_num(s.std()),
            "q25": _safe_num(s.quantile(0.25)),
            "q75": _safe_num(s.quantile(0.75)),
        }

    time_info: dict[str, Any] = {"has_time": False}
    if "timestamp" in df.columns and pd.api.types.is_datetime64_any_dtype(df["timestamp"]) and target:
        ts = df["timestamp"].dropna()
        if len(ts) > 0:
            valid = df[["timestamp", target]].dropna().sort_values("timestamp")
            hourly = valid.groupby(valid["timestamp"].dt.hour)[target].mean()
            weekday = valid.groupby(valid["timestamp"].dt.day_of_week)[target].mean()
            daily = valid.groupby(valid["timestamp"].dt.date)[target].mean()
            time_info = {
                "has_time": True,
                "start": jsonable(ts.min()),
                "end": jsonable(ts.max()),
                "hourly_profile": [{"hour": int(h), "mean_volume": _safe_num(v)} for h, v in hourly.items()],
                "weekday_profile": [{"day": WEEKDAYS[int(d)], "mean_volume": _safe_num(v)} for d, v in weekday.items()],
                "daily_series": [{"date": str(d), "mean_volume": _safe_num(v)} for d, v in daily.items()][-120:],
            }

    return jsonable(
        {
            "rows": int(len(df)),
            "columns": list(map(str, df.columns)),
            "numeric_columns": numeric,
            "categorical_columns": categorical,
            "describe": describe,
            "missing": missing,
            "duplicates": duplicates,
            "outliers": outliers,
            "correlations": correlations,
            "categorical_summary": categorical_summary,
            "target": target_info,
            "time": time_info,
        }
    )


def build_charts(df: pd.DataFrame, mapping: dict[str, Any], out_dir: Path | None = None, prefix: str = "chart") -> list[str]:
    """Save PNG charts (distribution, correlation heatmap, time pattern) and return their paths."""
    from app.core.config import settings

    out_dir = Path(out_dir or settings.charts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    target = "traffic_volume" if "traffic_volume" in df.columns else None
    numeric = _numeric_cols(df)

    if target and pd.api.types.is_numeric_dtype(df[target]):
        s = df[target].dropna()
        if len(s) > 1:
            fig, ax = plt.subplots(figsize=(7, 3.4), dpi=110)
            ax.hist(s, bins=40, color="#3b82f6", edgecolor="#0b1b33")
            ax.set_title("Traffic volume distribution")
            ax.set_xlabel("Volume")
            ax.set_ylabel("Records")
            fig.tight_layout()
            p = out_dir / f"{prefix}_distribution.png"
            fig.savefig(p)
            plt.close(fig)
            paths.append(str(p))

    corr_cols = [c for c in numeric if df[c].nunique(dropna=True) > 1][:8]
    if len(corr_cols) >= 2:
        corr = df[corr_cols].corr(numeric_only=True)
        fig, ax = plt.subplots(figsize=(6.6, 4.6), dpi=110)
        sns.heatmap(corr, annot=True, fmt=".2f", cmap="Blues", ax=ax, cbar=False)
        ax.set_title("Correlation between numeric columns")
        fig.tight_layout()
        p = out_dir / f"{prefix}_correlation.png"
        fig.savefig(p)
        plt.close(fig)
        paths.append(str(p))

    if "timestamp" in df.columns and pd.api.types.is_datetime64_any_dtype(df["timestamp"]) and target:
        valid = df[["timestamp", target]].dropna().sort_values("timestamp")
        if len(valid) > 24:
            hourly = valid.groupby(valid["timestamp"].dt.hour)[target].mean()
            fig, ax = plt.subplots(figsize=(7, 3.2), dpi=110)
            ax.plot(hourly.index.astype(int), hourly.values, marker="o", color="#3b82f6")
            ax.set_title("Average traffic volume by hour of day")
            ax.set_xlabel("Hour")
            ax.set_ylabel("Mean volume")
            ax.set_xticks(range(0, 24, 2))
            fig.tight_layout()
            p = out_dir / f"{prefix}_hourly.png"
            fig.savefig(p)
            plt.close(fig)
            paths.append(str(p))
    return paths

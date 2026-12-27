"""Prepare the seven auditable training/reference CSVs used by risk intelligence.

Observed traffic and weather come from the bundled 2017 UCI Metro Interstate extract.
Supporting road, vehicle, incident, and signal rows are deterministic synthetic data;
every such row is marked ``record_source=synthetic``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
SEED = 42027


def _weather_name(rng: np.random.Generator, rain: float) -> str:
    if rain > 0.15:
        return "Rain"
    return str(rng.choice(["Clear", "Clouds", "Fog"], p=[0.58, 0.34, 0.08]))


def prepare() -> dict[str, int]:
    rng = np.random.default_rng(SEED)
    uci_path = OUT / "uci_interstate_traffic_2017_extract.csv"
    sample_path = OUT / "sample_traffic.csv"
    if uci_path.exists():
        observed = pd.read_csv(uci_path)
        source = "observed_uci"
    else:
        observed = pd.read_csv(sample_path)
        source = "synthetic_sample"

    time_col = "date_time" if "date_time" in observed else "timestamp"
    volume_col = "traffic_volume" if "traffic_volume" in observed else "traffic_volume"
    observed["timestamp"] = pd.to_datetime(observed[time_col], errors="coerce", format="mixed")
    observed["traffic_volume"] = pd.to_numeric(observed[volume_col], errors="coerce")
    observed = observed.dropna(subset=["timestamp", "traffic_volume"])
    if source == "observed_uci":
        numeric = [col for col in ("traffic_volume", "temp", "rain_1h", "snow_1h", "clouds_all") if col in observed]
        categorical = [col for col in ("holiday", "weather_main", "weather_description") if col in observed]
        aggregate = {col: "mean" for col in numeric}
        aggregate.update({col: "first" for col in categorical})
        observed = observed.groupby("timestamp", as_index=False, sort=True).agg(aggregate)
    else:
        observed = observed.drop_duplicates().sort_values("timestamp")
    observed["observation_id"] = [f"uci-{i:06d}" for i in range(len(observed))]
    observed["road_id"] = "I94_WB"
    observed["road_name"] = "I-94 Westbound (Minneapolis–St Paul)"
    observed["record_source"] = source
    traffic = observed[["observation_id", "road_id", "road_name", "timestamp", "traffic_volume", "record_source"]].copy()
    traffic.to_csv(OUT / "traffic_data.csv", index=False)

    def uci_col(*names: str) -> pd.Series:
        name = next((c for c in names if c in observed.columns), None)
        return pd.to_numeric(observed[name], errors="coerce") if name else pd.Series(np.nan, index=observed.index)

    weather_actual = pd.DataFrame({
        "observation_id": observed["observation_id"],
        "road_id": observed["road_id"],
        "timestamp": observed["timestamp"],
        "weather": observed.get("weather_main", observed.get("weather", pd.Series("Unknown", index=observed.index))).fillna("Unknown").astype(str),
        "temperature_c": uci_col("temp", "temperature_c"),
        "rain_mm": uci_col("rain_1h", "rain_mm"),
        "snow_mm": uci_col("snow_1h", "snow_mm"),
        "cloud_pct": uci_col("clouds_all", "cloud_pct"),
        "visibility_km": pd.Series(np.nan, index=observed.index),
        "record_source": source,
    })

    roads = [{"road_id": "I94_WB", "road_name": "I-94 Westbound (Minneapolis–St Paul)", "road_class": "interstate", "lanes": np.nan, "speed_limit_kmph": np.nan, "road_capacity_veh_hr": np.nan, "urban": True, "record_source": "observed_uci_metadata"}]
    synthetic_roads = []
    classes = ["arterial", "local", "expressway", "collector"]
    conditions = ["Good", "Fair", "Poor"]
    for i in range(12):
        road_id = f"SYN_R{i + 1:03d}"
        road_class = classes[i % len(classes)]
        lanes = int(rng.integers(2, 7))
        speed_limit = int(rng.choice([30, 40, 50, 60, 70, 80, 100]))
        capacity = int(lanes * rng.integers(650, 1050))
        condition = str(rng.choice(conditions, p=[0.55, 0.32, 0.13]))
        urban = road_class != "expressway" or bool(i % 2)
        row = {"road_id": road_id, "road_name": f"Synthetic {road_class.title()} {i + 1:02d}", "road_class": road_class, "lanes": lanes, "speed_limit_kmph": speed_limit, "road_capacity_veh_hr": capacity, "urban": urban, "road_condition": condition, "record_source": "synthetic"}
        roads.append(row)
        synthetic_roads.append(row)
    pd.DataFrame(roads).to_csv(OUT / "road_details.csv", index=False)

    signal_rows = []
    for road in synthetic_roads:
        signal_rows.append({
            "road_id": road["road_id"],
            "signal_count": int(rng.integers(0, 9)),
            "avg_cycle_sec": int(rng.integers(55, 150)),
            "signal_coordination": bool(rng.random() < 0.48),
            "record_source": "synthetic",
        })
    signals = pd.DataFrame(signal_rows)
    signals.to_csv(OUT / "traffic_signals.csv", index=False)

    vehicle_rows, weather_rows, accident_rows = [], [], []
    timestamps = pd.date_range("2025-01-01", periods=240, freq="4h")
    for road, signal in zip(synthetic_roads, signal_rows):
        historical = int(rng.poisson(1.2))
        for step, timestamp in enumerate(timestamps):
            hour = timestamp.hour
            rush = (0.32 if 6 <= hour <= 9 else 0.38 if 15 <= hour <= 19 else 0.08)
            weekend_adjust = -0.12 if timestamp.day_of_week >= 5 else 0.0
            ratio = float(np.clip(0.23 + rush + weekend_adjust + rng.normal(0, 0.16), 0.06, 1.42))
            volume = int(max(25, road["road_capacity_veh_hr"] * ratio))
            rain = float(max(0, rng.gamma(1.2, 0.5) - 0.25)) if rng.random() < 0.24 else 0.0
            weather = _weather_name(rng, rain)
            visibility = float(np.clip(rng.normal(7.5 if weather != "Fog" else 2.2, 1.6), 0.5, 10.0))
            speed_drop = max(0.0, ratio - 0.32) * 0.64 + (0.12 if rain > 0.15 else 0.0)
            speed = float(np.clip(road["speed_limit_kmph"] * (1 - speed_drop) + rng.normal(0, 5), 5, road["speed_limit_kmph"] * 1.1))
            road_condition = road["road_condition"]
            if rain > 0.15 and road_condition == "Good":
                road_condition = "Wet"
            observation_id = f"syn-{road['road_id']}-{step:04d}"
            vehicle_rows.append({
                "observation_id": observation_id,
                "road_id": road["road_id"],
                "timestamp": timestamp,
                "traffic_volume": volume,
                "vehicle_count": int(max(1, volume * rng.uniform(0.91, 1.08))),
                "average_speed_kmph": round(speed, 2),
                "record_source": "synthetic",
            })
            weather_rows.append({
                "observation_id": observation_id,
                "road_id": road["road_id"],
                "timestamp": timestamp,
                "weather": weather,
                "temperature_c": round(float(rng.normal(22, 7)), 2),
                "rain_mm": round(rain, 3),
                "snow_mm": 0.0,
                "cloud_pct": int(rng.integers(0, 101)),
                "visibility_km": round(visibility, 2),
                "road_condition": road_condition,
                "record_source": "synthetic",
            })
            bad_surface = road_condition == "Poor"
            risk_score = 17 + min(ratio, 1.4) * 28 + (12 if rain > 0.15 else 0) + (11 if weather == "Fog" else 0) + (14 if bad_surface else 0) + min(historical, 5) * 2.5 + signal["signal_count"] * 0.7 + rng.normal(0, 7)
            risk_score = float(np.clip(risk_score, 0, 100))
            risk_level = "Low" if risk_score < 38 else "Medium" if risk_score < 65 else "High"
            accident_probability = float(np.clip(0.015 + risk_score / 330, 0.015, 0.32))
            incident = int(rng.random() < accident_probability)
            severity = "None" if not incident else str(rng.choice(["Minor", "Serious", "Major"], p=[0.65, 0.28, 0.07]))
            accident_rows.append({
                "observation_id": observation_id,
                "road_id": road["road_id"],
                "timestamp": timestamp,
                "incident_occurred": incident,
                "incident_severity": severity,
                "road_risk_label": risk_level,
                "synthetic_risk_score": round(risk_score, 2),
                "historical_accidents_30d": historical,
                "record_source": "synthetic",
            })

    vehicles = pd.DataFrame(vehicle_rows)
    weather_synthetic = pd.DataFrame(weather_rows)
    accidents = pd.DataFrame(accident_rows)
    vehicles.to_csv(OUT / "vehicle_data.csv", index=False)
    pd.concat([weather_actual, weather_synthetic], ignore_index=True).to_csv(OUT / "weather_data.csv", index=False)
    accidents.to_csv(OUT / "accident_data.csv", index=False)

    knowledge = [
        ("congestion", "What is traffic congestion?", "Traffic congestion occurs when traffic demand approaches or exceeds the usable capacity of a road, reducing speed and increasing travel time.", "TrafficSense curated general knowledge"),
        ("traffic volume", "What is traffic volume?", "Traffic volume is the number of vehicles passing a point or road segment during a stated time interval. Compare values only when intervals and counting methods match.", "TrafficSense curated general knowledge"),
        ("flow", "What is traffic flow?", "Traffic flow describes vehicles moving through a road segment over time; common measures include volume, speed, and density.", "TrafficSense curated general knowledge"),
        ("density", "What is traffic density?", "Traffic density is the number of vehicles occupying a unit length of road at a given time. It is distinct from hourly traffic volume.", "TrafficSense curated general knowledge"),
        ("road risk score", "How should a road risk score be interpreted?", "A model risk score ranks records according to learned patterns. It is not a calibrated probability of a crash unless the model has been separately calibrated and validated for that use.", "TrafficSense modeling guidance"),
        ("accident labels", "Why are accident labels important?", "Supervised accident analysis needs labeled incident outcomes tied to the feature records. Traffic volume or congestion alone is not an accident label.", "TrafficSense modeling guidance"),
        ("weather", "How can rain affect traffic?", "Rain can reduce visibility and available tire-road friction, and may lead drivers to reduce speed or increase following distance. The size of the effect depends on local conditions and measured data.", "TrafficSense curated general knowledge"),
        ("signals", "How do traffic signals work?", "Signal phases assign right of way to conflicting movements. Cycle length, green splits, offsets, and detector calls can be coordinated to manage queues and safety.", "TrafficSense curated general knowledge"),
        ("signal timing", "What is signal coordination?", "Signal coordination offsets nearby signal cycles so groups of vehicles can progress through successive intersections when timing and traffic conditions support it.", "TrafficSense curated general knowledge"),
        ("roundabout", "What is a roundabout?", "A roundabout is a circular intersection where entering traffic yields to circulating traffic. Designs and priority rules can vary by country.", "TrafficSense curated general knowledge"),
        ("highway", "What is a highway?", "Highway is a broad term for a major public road; its access control, design, and legal meaning vary by country and jurisdiction.", "TrafficSense curated general knowledge"),
        ("expressway", "What is an expressway?", "An expressway is generally a higher-capacity road with controlled or limited access, though exact definitions vary by jurisdiction.", "TrafficSense curated general knowledge"),
        ("flyover", "What is a flyover?", "A flyover carries a road over another road or obstacle to separate traffic movements vertically.", "TrafficSense curated general knowledge"),
        ("underpass", "What is an underpass?", "An underpass carries a road or path beneath another transport route or obstacle.", "TrafficSense curated general knowledge"),
        ("historical versus live", "What is the difference between historical and live traffic?", "Historical traffic summarizes past observations. Live traffic requires a current connected source with a retrieval time; historical averages must not be described as current conditions.", "TrafficSense data guidance"),
        ("data leakage", "What is target leakage?", "Target leakage occurs when a training feature contains information unavailable at prediction time or directly encodes the target, making holdout metrics misleading.", "TrafficSense modeling guidance"),
        ("train test split", "Why use a time-ordered train/test split?", "A time-ordered split trains on earlier records and evaluates on later records, reducing the chance that future information leaks into a historical prediction evaluation.", "TrafficSense modeling guidance"),
        ("abnormal traffic", "How is abnormal traffic detected?", "Anomaly rules compare observations with a baseline distribution. The threshold and baseline window should be stated; an outlier is a review signal, not proof of an incident.", "TrafficSense modeling guidance"),
        ("road distance", "How should road distance be calculated?", "Road distance follows a routable road network and can differ from straight-line distance. Use a routing provider for road distance and label provider and retrieval time.", "TrafficSense routing guidance"),
        ("safety", "What should a driver do when traffic slows suddenly?", "Slow smoothly, increase following distance, scan ahead for queues and hazards, and follow local road rules and official instructions.", "TrafficSense curated general knowledge"),
    ]
    pd.DataFrame(knowledge, columns=["topic", "question", "answer", "source"]).assign(record_source="curated").to_csv(OUT / "traffic_knowledge.csv", index=False)

    return {
        "traffic_data": len(traffic),
        "road_details": len(roads),
        "vehicle_data": len(vehicles),
        "accident_data": len(accidents),
        "weather_data": len(weather_actual) + len(weather_synthetic),
        "traffic_signals": len(signal_rows),
        "traffic_knowledge": len(knowledge),
    }


if __name__ == "__main__":
    counts = prepare()
    for dataset, rows in counts.items():
        print(f"{dataset}: {rows} rows")

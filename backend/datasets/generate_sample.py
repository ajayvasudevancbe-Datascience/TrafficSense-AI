"""Generate the bundled SYNTHETIC sample dataset (sample data — not live traffic).

Run from backend/:  python datasets/generate_sample.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)

LOCATIONS = [
    ("North Junction", 10.0152, 76.3054, 4200),
    ("Central Avenue", 10.0011, 76.2801, 3600),
    ("East Ring Road", 10.0203, 76.3312, 3000),
]
WEATHER = ["Clear", "Clouds", "Rain", "Mist"]


def daily_profile(hour: int) -> float:
    # quiet at night, morning and evening peaks
    base = 0.25 + 0.55 * np.exp(-((hour - 8.5) ** 2) / 6) + 0.95 * np.exp(-((hour - 17.5) ** 2) / 7) + 0.25 * np.exp(-((hour - 12.5) ** 2) / 10)
    return float(base)


def main() -> None:
    out = Path(__file__).resolve().parent / "sample_traffic.csv"
    start = pd.Timestamp("2026-10-01 00:00:00")
    hours = 70 * 24  # 10 weeks
    stamps = pd.date_range(start, periods=hours, freq="h")
    rows = []
    for ts in stamps:
        weekday_factor = 1.0 if ts.day_of_week < 5 else 0.72
        for name, lat, lon, base in LOCATIONS:
            hour = ts.hour
            season = 1.0 + 0.06 * np.sin(2 * np.pi * (ts.day_of_year - 80) / 365.0)
            noise = float(RNG.normal(1.0, 0.07))
            volume = base * daily_profile(hour) * weekday_factor * season * noise
            volume = max(120.0, volume)
            weather = str(RNG.choice(WEATHER, p=[0.5, 0.28, 0.15, 0.07]))
            temp = round(float(26 + 4.5 * np.sin(2 * np.pi * (hour - 9) / 24) + RNG.normal(0, 0.8)), 1)
            road = "Wet" if weather == "Rain" else "Dry"
            rows.append(
                {
                    "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "location": name,
                    "latitude": lat,
                    "longitude": lon,
                    "traffic_volume": int(round(volume)),
                    "vehicle_count": int(round(volume * 0.42)),
                    "weather": weather,
                    "temperature_c": temp,
                    "road_condition": road,
                }
            )
    pd.DataFrame(rows).to_csv(out, index=False)
    print(f"wrote {out} ({len(rows)} rows)")


if __name__ == "__main__":
    main()

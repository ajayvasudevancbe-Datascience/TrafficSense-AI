"""Download the full UCI Metro Interstate Traffic Volume dataset (optional).

Source: UCI Machine Learning Repository, dataset 492
https://archive.ics.uci.edu/ml/datasets/metro+interstate+traffic+volume
Hourly traffic volume for westbound I-94, Minneapolis-St Paul, 2012-2018, with weather and holiday fields.
The file has NO accident/crash label — accident risk stays unavailable unless labelled data is uploaded.

Usage: python datasets/fetch_uci.py [out_path]
"""
from __future__ import annotations

import gzip
import sys
import urllib.request
from pathlib import Path

URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/00492/Metro_Interstate_Traffic_Volume.csv.gz"


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "uci_metro_interstate_traffic_volume.csv"
    with urllib.request.urlopen(URL, timeout=120) as resp:
        raw = resp.read()
    text = gzip.decompress(raw)
    out.write_bytes(text)
    print(f"saved {out} ({len(text)} bytes)")


if __name__ == "__main__":
    main()

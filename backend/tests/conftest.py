"""Shared pytest fixtures: a temporary data root and a TestClient with the FastAPI app."""
from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

# isolate the database / artefacts from the developer's real backend folder, and never use a real Gemini key
os.environ["ROOT_DIR"] = tempfile.mkdtemp(prefix="traffic_sense_test_")
os.environ["GEMINI_API_KEY"] = ""
os.environ["GEMINI_MODEL"] = "test-model"


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def sample_id(client) -> int:
    datasets = client.get("/api/datasets").json()["datasets"]
    sample = next(d for d in datasets if d["source"] == "sample")
    return sample["id"]


def make_csv(rows: list[dict], columns: list[str] | None = None) -> bytes:
    import pandas as pd

    df = pd.DataFrame(rows, columns=columns)
    return df.to_csv(index=False).encode("utf-8")


@pytest.fixture()
def hourly_csv_factory():
    def _make(days: int = 10, rows: int | None = None) -> bytes:
        import numpy as np
        import pandas as pd

        n = rows or days * 24
        rng = np.random.default_rng(1)
        stamps = pd.date_range("2025-01-01", periods=n, freq="h")
        vols = 1000 + 400 * np.sin(np.arange(n) / 24 * 2 * np.pi) + rng.normal(0, 30, n)
        df = pd.DataFrame({"timestamp": stamps, "traffic_volume": np.round(vols).astype(int)})
        return df.to_csv(index=False).encode("utf-8")

    return _make


@pytest.fixture()
def xlsx_bytes_factory():
    def _make(rows: int = 48) -> bytes:
        import numpy as np
        import pandas as pd

        stamps = pd.date_range("2025-01-01", periods=rows, freq="h")
        df = pd.DataFrame({"date_time": stamps, "traffic_volume": (np.arange(rows) + 100) * 5})
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        return buf.getvalue()

    return _make

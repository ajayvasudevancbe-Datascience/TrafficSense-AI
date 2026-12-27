"""Pydantic request / response schemas for the TrafficSense AI API."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------- datasets ----------
class MappingUpdate(BaseModel):
    timestamp: str | None = None
    target: str | None = None
    location: str | None = None
    latitude: str | None = None
    longitude: str | None = None
    weather: list[str] | None = None
    road_condition: str | None = None
    accident_label: str | None = None


class DatasetOut(BaseModel):
    id: int
    name: str
    original_filename: str = ""
    source: str = "upload"
    rows: int = 0
    columns: list[str] = []
    mapping: dict[str, Any] = {}
    profile: dict[str, Any] = {}
    uploaded_at: str | None = None


# ---------- prediction ----------
class TrainRequest(BaseModel):
    dataset_id: int
    horizon: Literal["hourly", "daily", "weekly"] = "hourly"


class ForecastRequest(BaseModel):
    model_run_id: int
    periods: int = Field(default=24, ge=1, le=720)


class ModelRunOut(BaseModel):
    id: int
    dataset_id: int
    horizon: str
    model_name: str
    is_baseline: bool
    is_best: bool
    metrics: dict[str, Any] = {}
    created_at: str | None = None


# ---------- chat ----------
class ChatRequest(BaseModel):
    dataset_id: int
    message: str = Field(min_length=1, max_length=4000)
    session_id: int | None = None


class ChatResponse(BaseModel):
    session_id: int
    answer: str


# ---------- agent ----------
class AgentRequest(BaseModel):
    dataset_id: int
    request: str = Field(min_length=1, max_length=2000)


# ---------- reports ----------
class ReportRequest(BaseModel):
    dataset_id: int
    kind: Literal["pdf", "xlsx", "csv"] = "pdf"


# ---------- settings ----------
class SettingsUpdate(BaseModel):
    congestion_low_pct: float | None = Field(default=None, ge=1, le=90)
    congestion_high_pct: float | None = Field(default=None, ge=10, le=99)

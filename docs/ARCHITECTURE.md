# Architecture

## Overview

TrafficSense AI is a FastAPI backend that owns every calculation and a React single-page app that only draws what the backend returns.

```
Browser (React + Vite + TS + Tailwind)
   │  fetch /api/*  (JSON)
   ▼
FastAPI routers (api/)  →  Pydantic schemas (schemas/)
   │
   ▼
Services (services/)  — the only place computation happens
   ├─ dataset_service      uploads, column detection, mapping, validation, profiling
   ├─ eda_service          statistics, missing, duplicates, outliers, correlations, charts
   ├─ prediction_service   chronological split, 4 models + baseline, metrics, artifacts, forecasts
   ├─ congestion_service   percentile thresholds → Low / Medium / High
   ├─ accident_risk_service  classifier only when real labels exist
   ├─ map_service          location aggregates / coordinates
   ├─ gemini_service       evidence bundle + grounded chatbot (google-genai)
   ├─ agent_service + agents/tools.py   LangGraph tool-calling loop over 6 Python tools
   ├─ report_service       PDF (ReportLab), Excel (openpyxl), CSV
   ├─ history_service      list / delete everything
   ├─ dashboard_service    dashboard KPIs from the loaded dataset
   └─ settings_service     congestion thresholds in SQLite
   │
   ▼
SQLite (app.db)   +   files: datasets/uploads, trained_models, reports, reports/charts
   │
   └──► Gemini API (only gemini_service and agent_service; key from backend/.env)
```

## Request flow (example: train a model)

1. `POST /api/predict/train {dataset_id, horizon}` → `prediction_service.train_models(df, horizon)`
2. `prepare_training_data` resamples the target (hourly / daily / weekly) and builds features: calendar fields plus lags from the past only (`lag_1`, `lag_24` for hourly; `lag_1`, `lag_7` for daily; `lag_1`, `lag_2` for weekly). Rows with missing lags are dropped; there is no target leakage.
3. A chronological split keeps the newest 20% as the holdout. A naive lag baseline is scored first; then LinearRegression, RandomForestRegressor, GradientBoostingRegressor and XGBRegressor are fitted on the same split.
4. The best model (lowest holdout RMSE) is saved with `joblib` to `trained_models/model_<dataset>_<horizon>_<ts>.joblib` (model + features + recent history + last timestamp). Every model's metrics are stored in `model_runs`, the best one flagged `is_best` and carrying the artefact path.
5. `POST /api/predict/forecast {model_run_id, periods}` loads the artefact and forecasts recursively: each future point's lag features come from the history plus earlier forecasts.

## Database schema (SQLAlchemy models in `app/models`)

| Table | What it stores |
|-------|----------------|
| `datasets` | name, original filename, stored path, source (`sample` / `upload`), rows, columns, mapping JSON, profile JSON, uploaded_at |
| `model_runs` | dataset, horizon, model name, baseline/best flags, metrics JSON, features JSON, artefact path, created_at |
| `prediction_runs` | dataset, model run, horizon, periods, result JSON (timestamps + predicted values), created_at |
| `reports` | dataset, kind (pdf/xlsx/csv), filename, path, created_at |
| `chat_sessions`, `chat_messages` | Gemini chatbot conversations (user / assistant messages) |
| `agent_runs` | request, steps JSON (tool calls and tool results), final answer, created_at |
| `app_settings` | congestion threshold percentiles |

## Honesty rules built into the backend

- **Accident risk** returns `{"status": "unavailable", "reason": ..., "detail": ..., "statement": ...}` whenever there is no label column, a single-class label, or too few examples per class. It never fabricates predictions.
- **Forecasts** carry point estimates only. No confidence figure is produced unless a method justifies one.
- **Congestion** thresholds are computed from the loaded dataset's own volume percentiles (default P50 / P85), so the bands always describe that dataset; they are not a universal traffic standard.
- **Maps** return `no_coordinates` / `no_location` statuses with a reason when the dataset cannot be placed on a map.
- **Sample data** is labelled as sample (synthetic) on every screen; the API returns `is_sample: true`.
- **Gemini** answers are grounded in a backend evidence bundle; the agent's numeric guard rejects figures that no tool produced.

## Error shape

All API errors are HTTP 4xx/5xx with `{"detail": {"code": "...", "message": "..."}}` (for example `invalid_dataset`, `dataset_not_found`, `prediction_error`, `not_configured`, `invalid_key`, `quota`, `network`, `report_not_found`, `unknown_column`, `settings_error`). The frontend shows `message` verbatim.

## Frontend structure

- `src/lib/dataset.tsx` — fetches `/api/datasets` once and shares the selected dataset id (persisted in localStorage) with every page.
- `src/components/Layout.tsx` — sidebar navigation (11 pages), dataset selector, sample-data badge; collapses to a horizontal nav on small screens.
- One page component per feature in `src/pages/`. Charts use Recharts; the map uses `react-leaflet` with OpenStreetMap tiles.
- In production the FastAPI app serves `frontend/dist` (static assets + SPA fallback) at the same origin, so one URL runs everything.

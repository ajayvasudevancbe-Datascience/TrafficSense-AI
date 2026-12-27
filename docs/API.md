# API reference

Base URL: `http://127.0.0.1:8000` — interactive OpenAPI docs at `/docs`.
Error shape: `{"detail": {"code": "...", "message": "..."}}`.

## Health & datasets

| Method | Path | Body / params | Returns |
|--------|------|---------------|---------|
| GET | `/api/health` | — | `{status, service, version}` |
| GET | `/api/datasets` | — | `{datasets: [...]}` |
| POST | `/api/datasets/upload` | multipart `file` (csv, xlsx, json) | `{dataset}` or 400 `invalid_dataset` |
| POST | `/api/datasets/sample` | — | `{dataset}` (bundled synthetic sample) |
| GET | `/api/datasets/{id}` | — | `{dataset, preview, validation}` |
| GET | `/api/datasets/{id}/preview` | — | `{columns, rows}` |
| PATCH | `/api/datasets/{id}/mapping` | `{timestamp?, target?, location?, latitude?, longitude?, weather?, road_condition?, accident_label?}` | `{dataset}` (send `null` to clear a mapping; 400 `unknown_column`) |
| DELETE | `/api/datasets/{id}` | — | `{deleted}` (cascades models, predictions, reports, chats, agent runs) |

## Analysis

| Method | Path | Returns |
|--------|------|---------|
| GET | `/api/eda/{id}` | rows, columns, describe, missing, duplicates, outliers (IQR), correlations (matrix + top pairs), categorical summaries, target stats, time profiles |
| GET | `/api/dashboard` · `/api/dashboard/{id}?period=daily\|weekly\|monthly` | dataset info, KPI summary, selected-period trend, congestion distribution, latest four-model comparison + baseline, latest forecast with selected model/congestion band, recent activity, column availability |
| GET | `/api/congestion/{id}` | thresholds, distribution, latest band, by_location, by_hour, by_day, by_month, note |
| GET | `/api/accident-risk/{id}` | `status: available` + metrics/confusion matrix/risk categories, or `status: unavailable` + reason |
| GET | `/api/map/{id}` | `status: ok` + points, or `no_coordinates` / `no_location` + locations table + reason |
| GET | `/api/settings` | `{congestion_low_pct, congestion_high_pct, gemini: {configured, model}}` |
| PUT | `/api/settings` | `{congestion_low_pct?, congestion_high_pct?}` → updated settings (400 `settings_error` if low ≥ high) |

## Prediction

| Method | Path | Body | Returns |
|--------|------|------|---------|
| GET | `/api/predict/horizons/{id}` | — | `{supported: [...], detail: {hourly|daily|weekly: {supported, points, min_required, reason}}}` |
| POST | `/api/predict/train` | `{dataset_id, horizon: hourly\|daily\|weekly}` | baseline, per-model metrics (`model`, `mae`, `mse`, `rmse`, `r2`, `is_best`, `beats_baseline`), `best_model`, `actual`, `predicted`, `test_index`, `features`, `best_model_run_id`, `model_runs` |
| GET | `/api/predict/models/{id}` | — | saved model runs with metrics and `has_artifact` |
| POST | `/api/predict/forecast` | `{model_run_id, periods (1-720)}` | `{prediction_id, points: [{timestamp, predicted_volume, horizon}]}` |
| GET | `/api/predict/forecasts/{id}` | — | saved forecasts with points |

## AI

| Method | Path | Body | Returns |
|--------|------|------|---------|
| GET | `/api/ai/status` | — | `{configured, provider, model}` (no credentials) |
| GET | `/api/ai/monitoring` | `X-Admin-Token` header | provider counts, errors, last success and switch history; 404 when disabled, 403 for a bad token |
| POST | `/api/chat` | `{dataset_id?, message, session_id?, history?, image_base64?, image_mime_type?, document_base64?, document_filename?}` | `{session_id?, answer}` — no dataset is needed for general questions; image types are JPEG/PNG/WebP/GIF, documents are PDF/DOCX/TXT |
| GET | `/api/chat/sessions/{dataset_id}` | — | sessions with message counts |
| GET | `/api/chat/sessions/{session_id}/messages` | — | messages of one session |
| DELETE | `/api/chat/sessions/{session_id}` | — | clears the saved conversation |
| POST | `/api/agent/run` | `{dataset_id, request}` | `{id, answer, steps: [{type, tool?, args?, content?}], verified, unverified_numbers, model}` |
| GET | `/api/agent/runs/{dataset_id}` | — | past agent runs |

`steps` types: `request`, `tool_call` (`tool`, `args`), `tool_result` (`tool`, `content`), `answer` (`content`).
`verified: false` means the numeric guard found numbers in the answer that no tool output contained (they are listed in `unverified_numbers`).

## Reports

| Method | Path | Body | Returns |
|--------|------|------|---------|
| POST | `/api/reports` | `{dataset_id, kind: pdf\|xlsx\|csv}` | `{report: {id, kind, filename, created_at}}` |
| GET | `/api/reports/list/{dataset_id}` | — | `{reports: [...]}` |
| GET | `/api/reports/download/{report_id}` | — | the file (PDF / XLSX / CSV media type) |

Report contents: dataset summary, EDA findings and charts, congestion analysis, model comparison table, prediction results, accident-risk status, and the latest agent explanation when one exists.

## History

| Method | Path | Returns |
|--------|------|---------|
| GET | `/api/history` | datasets with nested models, predictions, reports, chats, agent_runs, and timestamped activities |
| DELETE | `/api/history/datasets/{dataset_id}` | deletes the dataset and everything that belongs to it |
| DELETE | `/api/history/items/{kind}/{item_id}` | `kind` ∈ `report`, `prediction`, `chat`, `agent_run`, `model` |

## Quick examples (curl)

```bash
# load the bundled sample and read the dashboard
curl -X POST http://127.0.0.1:8000/api/datasets/sample
curl http://127.0.0.1:8000/api/dashboard/1

# upload a CSV with the column "date_time" and "traffic_volume"
curl -F "file=@my_traffic.csv" http://127.0.0.1:8000/api/datasets/upload

# train the hourly models and forecast the next 24 hours
curl -X POST http://127.0.0.1:8000/api/predict/train -H "Content-Type: application/json" \
     -d '{"dataset_id": 1, "horizon": "hourly"}'
curl -X POST http://127.0.0.1:8000/api/predict/forecast -H "Content-Type: application/json" \
     -d '{"model_run_id": 5, "periods": 24}'

# generate a PDF report
curl -X POST http://127.0.0.1:8000/api/reports -H "Content-Type: application/json" \
     -d '{"dataset_id": 1, "kind": "pdf"}'
```

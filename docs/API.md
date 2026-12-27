# API reference

Base URL: `http://127.0.0.1:8000` (OpenAPI at `/docs`). Errors use `{"detail":{"code":"...","message":"..."}}`.

| Method | Path | Purpose |
|---|---|---|
| GET / POST | `/api/datasets`, `/api/datasets/upload`, `/api/datasets/sample` | List, upload, and load data |
| GET / PATCH / DELETE | `/api/datasets/{id}`, `/api/datasets/{id}/mapping` | Inspect, map columns, and delete |
| GET | `/api/eda/{id}` | EDA summary |
| GET | `/api/dashboard/{id}` | Dashboard, forecast and risk summary |
| GET / POST | `/api/risk/{id}`, `/api/risk/train`, `/api/risk/{id}/predict` | Model metrics, train classifiers, persist dataset predictions |
| GET / POST | `/api/predict/horizons/{id}`, `/api/predict/train`, `/api/predict/forecast` | Traffic-volume forecast models and forecasts |
| GET | `/api/congestion/{id}`, `/api/accident-risk/{id}` | Existing congestion and observed-label accident analysis |
| GET / POST | `/api/ai/status`, `/api/chat` | Provider status and grounded traffic chat |
| POST | `/api/agent/run` | Existing LangGraph traffic agent |
| POST / GET | `/api/reports`, `/api/reports/list/{id}`, `/api/reports/download/{report_id}` | Generate and download PDF, XLSX, CSV |
| GET / DELETE | `/api/history`, `/api/history/datasets/{id}`, `/api/history/items/{kind}/{id}` | History and cleanup |
| GET / PUT | `/api/settings` | Congestion thresholds and provider status |

`POST /api/risk/train` evaluates both Random Forest classifiers using a chronological 80/20 split, saves model artifacts, and stores actual computed metrics and confusion matrices. `POST /api/risk/{id}/predict` persists predictions in SQLite. Predicted categories are separate from observed traffic values and observed accident labels.

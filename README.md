# TrafficSense AI

**Intelligent Traffic Prediction & Smart City Analytics Platform**

TrafficSense AI takes a traffic dataset — uploaded by you or the bundled public sample — and runs the full analytics pipeline on it: profiling and EDA, traffic volume forecasting with four ML models, congestion classification, accident-risk modelling when real labels exist, Traffic Risk Intelligence, a Gemini chatbot and a LangGraph tool-calling agent, plus PDF / Excel / CSV reports. Every number shown comes from the backend computing on the loaded dataset; where the data cannot support a claim, the app says so instead of guessing.

![Dashboard](docs/screenshots/dashboard.png)

## Feature map

| # | Feature | Page | Backend service |
|---|---------|------|-----------------|
| 1 | Traffic data analysis (CSV / XLSX / JSON upload, column mapping, preview, missing values, duplicates, outliers, descriptive stats, correlations, EDA) | Traffic Data Analysis | `dataset_service`, `eda_service` |
| 2 | Traffic volume prediction (hourly / daily / weekly where the data supports it; Linear Regression, Random Forest, Gradient Boosting, XGBoost vs a naive baseline; MAE, MSE, RMSE, R²; saved models) | Traffic Prediction | `prediction_service` |
| 3 | Congestion detection (Low / Medium / High from the dataset's own volume percentiles) | Congestion Detection | `congestion_service` |
| 4 | Accident risk (classifier only when a real accident label exists; otherwise an "unavailable" status with the reason) | Accident Risk Analysis | `accident_risk_service` |
| 5 | Random Forest congestion and road-risk classifiers, holdout metrics, confusion matrices, saved predictions, volume alerts and anomaly flags | Traffic Risk Intelligence | `risk_service` |
| 6 | Traffic-only AI chatbot with all seven reference CSVs, selected-dataset SQL evidence, saved model results, curated road knowledge, and optional provider-backed route summaries | AI Chatbot | `gemini_service`, `traffic_knowledge_service`, `route_service` |
| 7 | LangGraph AI agent with six Python tools and a numeric guard | AI Agent | `agent_service` |
| 8 | PDF, Excel and CSV reports | Reports | `report_service` |
| 9 | Smart-city dashboard (all values from the loaded dataset) | Dashboard | `dashboard_service` |
| 10 | SQLite history for datasets, models, predictions, reports, chats, agent runs | History | `history_service` |

## Tech stack

- **Frontend:** React 18, Vite 5, TypeScript, Tailwind CSS, Recharts
- **Backend:** Python 3.10+, FastAPI, Pydantic, SQLAlchemy, SQLite
- **Data science:** pandas, NumPy, SciPy, Matplotlib, Seaborn
- **Machine learning:** scikit-learn (Linear Regression, Random Forest, Gradient Boosting, classifiers), XGBoost, joblib
- **Generative AI:** Gemini via the unified Google Gen AI SDK (`google-genai`), LangChain (`langchain-google-genai`) + LangGraph for the agent

## Project structure

```
TrafficSense_AI/
├── frontend/                 React + Vite + TypeScript + Tailwind app (11 pages)
│   ├── src/pages/            Dashboard, DataAnalysis, Prediction, Congestion, AccidentRisk,
│   │                         RiskIntelligence, Chatbot, Agent, Reports, History, Settings
│   ├── src/components/       Layout (sidebar + dataset selector), shared UI
│   └── src/lib/              API client, dataset context, chart theme
├── backend/
│   ├── app/
│   │   ├── api/              FastAPI routers (datasets, eda, prediction, congestion, accident, risk, ai, reports, history, settings)
│   │   ├── core/             settings (.env), database engine/session
│   │   ├── models/           SQLAlchemy tables
│   │   ├── schemas/          Pydantic request / response models
│   │   ├── services/         dataset, eda, prediction, congestion, accident_risk, risk, knowledge, gemini, report, history, dashboard, settings
│   │   ├── agents/           the six agent tools (LangGraph uses them)
│   │   └── utils/            JSON-safe serialisation
│   ├── datasets/             seven prepared traffic/risk CSVs, UCI 2017 extract, generator, uploads/
│   ├── models/               saved traffic-risk classifiers (joblib)
    |-- trained_models/       saved traffic-volume forecasting artefacts
│   ├── reports/              generated PDF / XLSX / CSV and charts
    |-- tests/                pytest suite
│   ├── main.py               FastAPI entry point (also serves the built frontend)
│   ├── requirements.txt
│   └── .env.example
├── docs/                     ARCHITECTURE.md, API.md, DATASETS.md, screenshots/
├── README.md
└── .gitignore
```

## Running the application

Prerequisites: **Python 3.10+** and **Node.js 18+**.

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # optional: add GEMINI_API_KEY here
uvicorn main:app --reload          # http://127.0.0.1:8000  (API docs at /docs)
```

On first start the backend creates `app.db`, loads the bundled synthetic sample dataset, and is ready. It does **not** need a Gemini key to run — the chatbot and agent pages simply show "Gemini is not configured".

### 2. Frontend

Option A — production build served by FastAPI (single URL):

```bash
cd frontend
npm install
npm run build                      # writes frontend/dist
# restart/refresh the backend, then open http://127.0.0.1:8000
```

Option B — Vite dev server with API proxy (hot reload):

```bash
cd frontend
npm install
npm run dev                        # http://localhost:5173, /api proxied to 127.0.0.1:8000
```

### Free OSM/OSRM route service

Chatbot driving routes use Nominatim to resolve places and OSRM to calculate routes. No provider key, credit card, or billing account is needed. For a route prompt, include both places and their country when names may be ambiguous, for example: `Find a driving route from Coimbatore, India to Chennai, India.` The chatbot displays estimated road distance, driving time, route geometry, and turn instructions. These are not live-traffic estimates.

The app calls public Nominatim only after a submitted user question, caches geocoding answers, and serializes uncached queries to at most one request per second. It does not use autocomplete. Set `OSM_USER_AGENT` to an app name and a maintainer contact before public deployment. Public OSRM is a best-effort demo endpoint for reasonable, non-commercial use; for higher load or commercial service, set `OSRM_BASE_URL` to an OSRM instance you operate. Set `OSM_NOMINATIM_URL` similarly if you operate a Nominatim instance. Public OSM raster tiles also have limited best-effort capacity: keep visible attribution, honor tile caching, avoid bulk downloads, and use a tile service you operate for higher traffic.

The backend Python route implementation is in `backend/app/services/route_service.py`. A standalone Streamlit version is included as `examples/streamlit_osm_route.py`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-streamlit.txt
$env:OSM_USER_AGENT = "TrafficSense-Streamlit/1.0 (maintainer@example.org)"
streamlit run examples/streamlit_osm_route.py
```

The Streamlit example uses a submitted form (no autocomplete), caches place results, shows a Folium map and red route line, and lists OSRM driving steps. OpenStreetMap data is ODbL and requires attribution; standard OSM tiles also require policy-compliant caching.

### Prepare risk datasets and train classifiers

The seven prepared CSVs are checked in for reproducibility. Recreate them with:

```bash
cd backend
python datasets/prepare_training_datasets.py
```

In the app, open **Traffic Risk Intelligence**, choose **Train both models**, then **Generate predictions**. The backend saves fitted artifacts under `backend/models` and stores measured holdout metrics and predictions in SQLite. The notebook [traffic_risk_training.ipynb](notebooks/traffic_risk_training.ipynb) runs the same preparation and training service.

### 3. Streamlit companion

The optional `streamlit_app.py` provides a cloud-friendly chat and dataset view backed by the same FastAPI service:

```bash
python -m pip install -r requirements.txt
streamlit run streamlit_app.py     # http://localhost:8501
```

For local use it defaults to `http://127.0.0.1:8000`. For Streamlit Community Cloud, set `TRAFFICSENSE_API_URL` in app secrets to the deployed HTTPS API URL. The companion supports CSV/XLSX/JSON datasets, PDF/DOCX/TXT and image chat attachments, saved dataset chats, dashboard metrics, and an optional OIDC-protected admin monitoring view. Configure the example in `.streamlit/secrets.toml.example`; never commit the real secrets file. Streamlit Cloud hosts this front end only: the FastAPI service and its persistent data directory must be deployed separately.

### Container deployment

The root `Dockerfile` builds the React app and serves it with FastAPI from one image. Provide the backend settings as runtime environment variables and mount a persistent volume at `/data` with `ROOT_DIR=/data` so SQLite, uploads, reports, and models survive restarts. Set `GEMINI_API_KEY` as a platform secret. The image listens on `PORT` (default `8000`).

## Gemini configuration

Put the key only in `backend/.env` (never in frontend code — it is git-ignored):

```env
GEMINI_API_KEY=your_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

- `GEMINI_MODEL` is read at startup, so changing the model is a one-line `.env` edit — no code change.
- `GEMINI_API_KEY_2` and `GEMINI_API_KEY_3` are optional backup credentials. Keys may share project quota, so quota fallback across keys is off unless `GEMINI_KEYS_INDEPENDENT_QUOTAS=true`.
- A hosted HTTPS Ollama endpoint can be configured with `OLLAMA_REMOTE_URL` and `OLLAMA_MODEL`. A generic OpenAI-compatible provider requires `ALLOW_PAID_FALLBACK=true` plus its URL, key, and model; this remains disabled by default.
- `GET /api/ai/monitoring` returns key-free request, error, provider switch, and provider configuration metrics only when `ADMIN_MONITORING_TOKEN` is configured and supplied as `X-Admin-Token`.
- Errors are handled with clear messages: missing key → "Gemini is not configured"; rejected key → "the API key was rejected"; quota → "quota reached for this model"; network → retry message. The key is never returned by an endpoint, never logged and never written into a report.
- The chatbot answers from an **evidence bundle** the backend builds from real analysis results (dataset profile, top locations, congestion summary, latest model metrics, recent forecast). The prompt requires the model to use only numbers from that evidence and to say when the answer is not in the data.

### Optional route lookup

The chatbot uses OpenStreetMap tiles, Nominatim for user-submitted place lookup, and OSRM for worldwide driving routes. It needs no API key, credit card, or billing account. Route cards include road distance, estimated duration, turn-by-turn directions, and an interactive Leaflet route map; estimates are based on OSM road data and are not live traffic. Public Nominatim is limited to one request per second, requires a descriptive `OSM_USER_AGENT`, and must not be used for autocomplete; the app caches results and geocodes only after a user submits a question. The public OSRM demo server is best-effort and intended for reasonable, non-commercial use. For heavier or commercial deployments, run your own Nominatim/OSRM instances or use another provider you operate. Keep visible OpenStreetMap attribution and follow the ODbL. Configure endpoints with `OSM_NOMINATIM_URL` and `OSRM_BASE_URL` in `backend/.env`.
- The agent is a LangGraph tool loop over six Python tools — `analyze_dataset`, `predict_traffic`, `classify_congestion`, `evaluate_models`, `analyze_location`, `generate_report`. All numbers come from Python; a numeric check rejects an answer that cites a number absent from tool output and asks the model to redo it once.
- Without a key or another configured provider, the analytics application still runs and the assistant reports that AI is not configured.

## Datasets

- **Bundled sample** — `backend/datasets/sample_traffic.csv`: **synthetic sample data** (5,040 rows: 10 weeks × 24 h × 3 locations), generated by `datasets/generate_sample.py`. It is labelled "sample data — synthetic, not live traffic" everywhere in the UI and is never presented as live traffic.
- **UCI Metro Interstate Traffic Volume** — the public starting dataset: hourly traffic volume for westbound I-94, Minneapolis–St Paul, 2012–2018, with weather and holiday fields (`backend/datasets/uci_interstate_traffic_2017_extract.csv` is the 2017 year, 10,605 rows; run `python datasets/fetch_uci.py` for the full file). It has **no accident/crash labels**, so the Accident Risk page shows an *unavailable* status with the reason — it never invents predictions.
- **Your own uploads** — CSV, Excel (`.xlsx`) or JSON (list of records, or `{"data": [...]}`). Column names are detected automatically (timestamp, traffic volume, location, latitude/longitude, weather, road condition, accident label) and you can correct the mapping on the Traffic Data Analysis page before saving.

See [docs/DATASETS.md](docs/DATASETS.md) for column mapping rules and validation behaviour.

## What the models do — and what they do not claim

- **Time-ordered split**: the most recent 20% of the series is held out; a model is never scored on data it has memorised.
- **Naive baseline**: "same hour yesterday, else previous hour" is reported next to every model; a model that does not beat it is shown as not beating it.
- **Metrics**: MAE, MSE, RMSE and R² on the holdout, for Linear Regression, Random Forest, Gradient Boosting and XGBoost. The best model's file and metadata (features, metrics, timestamp) are saved in `trained_models/` and SQLite.
- **Horizons**: hourly, daily and weekly switch on only when the timestamps and length of the series support them.
- **Congestion**: Low / Medium / High from the dataset's own volume percentiles (default P50 / P85, adjustable in Settings) — not a universal traffic standard.
- **Confidence**: forecasts are point estimates. No confidence figure is shown unless a method justifies one.
- **Accident risk**: a classifier (Gradient Boosting) is trained only when the dataset has an accident/crash label column with at least two classes and enough examples per class. Its output is described as estimated risk scores — not calibrated accident probabilities (the API returns `calibrated: false` and the Brier score).

## API overview

Interactive docs: `http://127.0.0.1:8000/docs`. Full reference: [docs/API.md](docs/API.md).

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | Health check |
| GET / POST | `/api/datasets`, `/api/datasets/upload`, `/api/datasets/sample` | List, upload (CSV/XLSX/JSON), load sample |
| GET / PATCH / DELETE | `/api/datasets/{id}`, `/api/datasets/{id}/mapping` | Profile + preview, fix column mapping, delete |
| GET | `/api/eda/{id}` | EDA report (stats, missing, duplicates, outliers, correlations, time profiles) |
| GET | `/api/dashboard/{id}` | Dashboard summary |
| GET | `/api/predict/horizons/{id}` | Supported horizons |
| POST | `/api/predict/train`, `/api/predict/forecast` | Train & compare models; forecast future points |
| GET | `/api/predict/models/{id}`, `/api/predict/forecasts/{id}` | Saved models and forecasts |
| GET | `/api/congestion/{id}` | Congestion analysis |
| GET | `/api/accident-risk/{id}` | Accident-risk model or unavailable status |
| GET | `/api/risk/{id}` | Saved model metrics and prediction summary |
| POST | `/api/risk/train` | Train and save congestion and road-risk Random Forest models |
| POST | `/api/risk/{id}/predict` | Generate and persist predictions for a dataset |
| GET | `/api/ai/status` | Gemini configured status |
| POST | `/api/chat`, `/api/agent/run` | Chatbot and LangGraph agent |
| GET | `/api/chat/sessions/{id}`, `/api/chat/sessions/{sid}/messages`, `/api/agent/runs/{id}` | Chat & agent history |
| POST / GET | `/api/reports`, `/api/reports/list/{id}`, `/api/reports/download/{report_id}` | Generate / list / download reports |
| GET / DELETE | `/api/history`, `/api/history/datasets/{id}`, `/api/history/items/{kind}/{id}` | History overview and deletion |
| GET / PUT | `/api/settings` | Congestion thresholds + Gemini status |

## Tests

```bash
cd backend
pytest -q
```

The suite covers data ingestion and validation, EDA, forecasting, congestion, accident risk, traffic-risk training and predictions, reports, history, chatbot and agent behaviour, provider fallback, document extraction, and numeric verification. The frontend build runs TypeScript checking before Vite.

## Design decisions

- **One backend owns the numbers.** The React app never computes statistics; it calls FastAPI, which calls a service, which reads the dataset or a saved artefact.
- **Two sources of truth are avoided.** The chatbot and the agent use the same evidence/tools as the dashboard, so their numbers agree.
- **Clean deletes.** Deleting a dataset removes its model files, forecasts, reports, chat sessions and agent runs; a sample dataset's source file stays.
- **Sample data stays labelled.** Every screen that shows the sample dataset marks it as synthetic sample data.

## Data attribution

UCI Machine Learning Repository — *Metro Interstate Traffic Volume* dataset (hourly I-94 westbound traffic volume, Minneapolis–St Paul, with weather and holiday fields): https://archive.ics.uci.edu/ml/datasets/metro+interstate+traffic+volume


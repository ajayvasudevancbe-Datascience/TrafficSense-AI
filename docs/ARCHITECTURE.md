# Architecture

TrafficSense AI uses FastAPI services for data processing and a React frontend that displays backend results. SQLAlchemy stores uploaded dataset metadata, forecast/model history, chats, reports, and road-risk prediction records.

## Data flow

- Dataset uploads are validated and profiled by `dataset_service`; pandas based EDA and reports compute values in backend services.
- Existing traffic volume forecasting remains in `prediction_service` and saves artifacts under `backend/trained_models`.
- `risk_service` cleans and deduplicates the seven prepared CSVs, uses sklearn imputation/encoding, makes chronological splits, trains Random Forest classifiers, computes holdout metrics, and saves artifacts under `backend/models`.
- Congestion labels use P50/P85 volume cutoffs learned from training rows. Traffic volume is excluded from classifier features. Road-risk features exclude the target labels and synthetic target score.
- `risk_model_runs` stores model metadata, metrics, confusion matrices, source, sample counts, and artifact path. `risk_prediction_records` stores each selected-dataset prediction batch with separate observed volume/congestion fields.
- `traffic_knowledge_service` loads traffic, road, vehicle, accident, weather, signal, and curated knowledge CSVs. The chatbot gets Python-computed summaries and matching records, selected dataset SQL evidence, saved model metrics, and optional verified route-provider output.
- Chat answers are checked against numeric evidence; unsupported numerical claims trigger one correction pass and are replaced with an unavailable response if they still cannot be verified.
- Reports preserve PDF, Excel, and CSV export and add a Traffic risk workbook section / PDF summary when predictions or model runs exist.

## Data provenance

The 2017 UCI traffic extract provides observed traffic and weather. Generated road, vehicle, signal, and incident records use a fixed seed and are labeled `record_source=synthetic`; curated knowledge uses `record_source=curated`. Road-risk metrics therefore describe a synthetic holdout, not real-world accident accuracy. Validate against local observed incident labels before operational decisions. Uploaded accident counts are only described as observed when a mapped accident label exists.

The backend does not display a traffic map. Road distance/time can be returned only from the configured Google Routes provider; straight-line distance is not substituted.

## Running

See [README](../README.md) for installation, data preparation, training, tests, and app startup.

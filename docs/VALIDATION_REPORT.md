# Validation report

Date: 2026-12-27

## Verified results

- Generated and loaded all seven reference CSVs. Traffic data has 8,713 observed UCI rows; supporting vehicle and accident records are labeled synthetic; knowledge rows are labeled curated.
- Trained both Random Forest models and calculated metrics on chronological 20% holdouts. See [MODEL_EVALUATION.md](MODEL_EVALUATION.md) for metric values, sample counts, and confusion matrices.
- Exercised the training and prediction API handler functions against an isolated SQLite database. The bundled sample produced 5,040 stored prediction rows; 252 observed-volume threshold alerts and 1 robust-MAD anomaly flag were generated. The model assigned 3,631 rows Low, 1,409 Medium, and 0 High; its road grouping classified 0 roads High in that sample batch. These outputs are model estimates and expose the current model/input limitations.
- Confirmed dashboard aggregation returned both model runs and the latest persisted prediction batch.
- Confirmed chatbot evidence included all seven CSV summaries and connected SQL dataset evidence. The provider call was stubbed for this check; this validates evidence assembly, not generated answer quality from a live Gemini/Ollama provider.
- Generated PDF, XLSX, and CSV reports and confirmed each file existed. XLSX includes a Traffic risk sheet; PDF includes risk model and prediction summaries.
- Frontend TypeScript check and Vite production build passed. Vite emitted a bundle-size advisory for the existing single bundle.
- Python modules compiled and the training notebook JSON parsed successfully.

## Sample evidence checks

These results come from computed service/API data, not a live language-model response:

| Question | Checked result |
|---|---|
| How many traffic rows are in the bundled sample? | 5,040 rows |
| Which prepared CSVs are available to chat? | Traffic, road details, vehicle, accident, weather, traffic signals, and traffic knowledge (7 files) |
| Does the bundled sample contain observed accident labels? | No mapped accident label; observed accident counts are unavailable |
| How many risk predictions were saved for the sample? | 5,040 rows in the latest batch (3,631 Low, 1,409 Medium, 0 High predicted congestion) |
| What is the road-risk training provenance? | Synthetic road, vehicle, weather, signal, and incident-derived labels; evaluation is not real-world accident accuracy |

## Verification limitation

The pytest `TestClient` startup stalled before completing application lifespan, and Uvicorn did not become reachable in this environment. Therefore the full HTTP test suite was not completed. The risk training/prediction handlers, dashboard, chatbot evidence assembly, and all report formats were exercised directly against an isolated database instead. A live routing-provider request was not made; road distance is returned only when the Google Routes provider is configured and reachable.

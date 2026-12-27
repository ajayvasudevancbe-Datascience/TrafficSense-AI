# Traffic risk model evaluation

Training date (UTC): 2026-12-27T11:30:39.738208+00:00

Metrics were calculated by `risk_service.train_all_models()` using an 80/20 chronological holdout. Split boundaries keep identical timestamps on the same side of the holdout. Application metrics are not hardcoded.

## RandomForestClassifier - Congestion

- Algorithm: Random Forest Classifier
- Training rows: 6,970
- Testing rows: 1,743
- Training source: Observed UCI Metro Interstate traffic and weather; congestion labels are derived from training-only P50/P85 traffic-volume thresholds.
- Artifact: `backend/models\congestion_random_forest.joblib`

| Metric | Value |
|---|---:|
| Accuracy | 0.8956 |
| Precision | 0.8475 |
| Recall | 0.9021 |
| F1 | 0.8675 |

Confusion matrix (rows are actual Low, Medium, High; columns are predicted Low, Medium, High):

| Actual / Predicted | Low | Medium | High |
|---|---:|---:|---:|
| Low | 856 | 57 | 22 |
| Medium | 19 | 500 | 72 |
| High | 0 | 12 | 205 |

## RandomForestClassifier - Road Risk

- Algorithm: Random Forest Classifier
- Training rows: 2,304
- Testing rows: 576
- Training source: Synthetic, labeled road/vehicle/weather/signal/incident records. Metrics measure this synthetic holdout only; validate against real local incident labels before operational use.
- Artifact: `backend/models\road_risk_random_forest.joblib`

| Metric | Value |
|---|---:|
| Accuracy | 0.7535 |
| Precision | 0.5014 |
| Recall | 0.5063 |
| F1 | 0.5038 |

Confusion matrix (rows are actual Low, Medium, High; columns are predicted Low, Medium, High):

| Actual / Predicted | Low | Medium | High |
|---|---:|---:|---:|
| Low | 244 | 69 | 0 |
| Medium | 66 | 190 | 1 |
| High | 0 | 6 | 0 |

## Interpretation

The congestion model uses observed UCI traffic and weather, with cutoffs estimated on training rows. The road-risk model uses synthetic road, vehicle, weather, signal, and incident-derived labels. Its evaluation describes separation of those synthetic labels only; it is not measured real-world accident prediction performance. The bundled sample has no mapped accident labels, so observed accident counts remain unavailable.

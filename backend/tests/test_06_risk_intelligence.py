"""End-to-end risk model training and prediction persistence."""


def test_train_and_predict_risk_models(client, sample_id):
    trained = client.post("/api/risk/train")
    assert trained.status_code == 200, trained.text
    models = trained.json()["models"]
    assert {model["model_type"] for model in models} == {"congestion", "road_risk"}
    for model in models:
        assert model["algorithm"] == "Random Forest Classifier"
        assert model["train_samples"] > 0 and model["test_samples"] > 0
        assert set(model["metrics"]) == {"accuracy", "precision", "recall", "f1"}
        assert len(model["confusion_matrix"]) == 3
        assert model["has_artifact"] is True

    response = client.post(f"/api/risk/{sample_id}/predict")
    assert response.status_code == 200, response.text
    prediction = response.json()["prediction"]
    assert prediction["total_predictions"] == 5040
    assert sum(row["count"] for row in prediction["risk_distribution"]) == 5040
    assert prediction["road_comparison"]
    assert prediction["records"]
    assert "predicted_risk" in prediction["records"][0]
    assert "actual_volume" in prediction["records"][0]


def test_risk_prediction_requires_trained_models(client, sample_id):
    response = client.get(f"/api/risk/{sample_id}")
    assert response.status_code == 200
    assert "training_datasets" in response.json()

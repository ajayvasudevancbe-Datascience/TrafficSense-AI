"""History listing and deletion."""
from __future__ import annotations


def test_history_lists_datasets_and_artefacts(client, sample_id):
    hist = client.get("/api/history").json()["datasets"]
    entry = next(d for d in hist if d["id"] == sample_id)
    for key in ("models", "predictions", "reports", "chats", "agent_runs", "activities"):
        assert key in entry
    assert entry["source"] == "sample"


def test_delete_single_report_item(client, sample_id):
    rep = client.post("/api/reports", json={"dataset_id": sample_id, "kind": "csv"}).json()["report"]
    d = client.delete(f"/api/history/items/report/{rep['id']}")
    assert d.status_code == 200
    hist = client.get("/api/history").json()["datasets"]
    entry = next(x for x in hist if x["id"] == sample_id)
    assert all(x["id"] != rep["id"] for x in entry["reports"])
    # downloading a deleted report is a 404
    assert client.get(f"/api/reports/download/{rep['id']}").status_code == 404


def test_delete_dataset_cascades_its_records(client, hourly_csv_factory):
    up = client.post("/api/datasets/upload", files={"file": ("hist_del.csv", hourly_csv_factory(days=4), "text/csv")}).json()["dataset"]
    did = up["id"]
    client.post("/api/predict/train", json={"dataset_id": did, "horizon": "hourly"})
    client.post("/api/reports", json={"dataset_id": did, "kind": "csv"})
    d = client.delete(f"/api/history/datasets/{did}")
    assert d.status_code == 200
    assert client.get(f"/api/datasets/{did}").status_code == 404
    hist = client.get("/api/history").json()["datasets"]
    assert all(x["id"] != did for x in hist)
    # deleting again → 404
    assert client.delete(f"/api/history/datasets/{did}").status_code == 404

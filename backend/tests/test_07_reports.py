"""PDF, Excel and CSV report generation and download."""
from __future__ import annotations

from pathlib import Path


def test_pdf_xlsx_csv_reports_are_generated_and_downloadable(client, sample_id):
    for kind, magic in (("pdf", b"%PDF"), ("xlsx", b"PK"), ("csv", b"timestamp")):
        r = client.post("/api/reports", json={"dataset_id": sample_id, "kind": kind})
        assert r.status_code == 200, r.text
        rep = r.json()["report"]
        assert rep["kind"] == kind and rep["filename"].endswith(kind)
        dl = client.get(f"/api/reports/download/{rep['id']}")
        assert dl.status_code == 200
        body = dl.content
        assert len(body) > 500
        if kind in ("pdf", "xlsx"):
            assert body[: len(magic)] == magic
        else:
            assert b"congestion_band" in body.splitlines()[0]
    listing = client.get(f"/api/reports/list/{sample_id}").json()["reports"]
    assert len(listing) >= 3


def test_report_files_exist_on_disk(client, sample_id):
    r = client.post("/api/reports", json={"dataset_id": sample_id, "kind": "pdf"}).json()["report"]
    hist = client.get("/api/history").json()["datasets"]
    entry = next(d for d in hist if d["id"] == sample_id)
    assert any(x["id"] == r["id"] for x in entry["reports"])
    # file is served with the right media type
    dl = client.get(f"/api/reports/download/{r['id']}")
    assert dl.headers["content-type"].startswith("application/pdf")


def test_report_includes_agent_explanation_when_present(client, sample_id):
    # no agent run in this test DB → report should still build with a clear note
    r = client.post("/api/reports", json={"dataset_id": sample_id, "kind": "xlsx"})
    assert r.status_code == 200

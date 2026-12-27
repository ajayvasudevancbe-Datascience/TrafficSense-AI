"""Gemini chatbot and LangGraph agent behaviour without a key, with a mocked model, and the agent tools."""
from __future__ import annotations

import json

import pytest


def test_ai_status_reports_not_configured(client):
    s = client.get("/api/ai/status").json()
    assert s["configured"] is False


def test_chat_without_key_returns_clear_error(client, sample_id):
    r = client.post("/api/chat", json={"dataset_id": sample_id, "message": "Which location has the highest traffic?"})
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "not_configured"
    assert "GEMINI_API_KEY" in r.json()["detail"]["message"]


def test_agent_without_key_returns_clear_error(client, sample_id):
    r = client.post("/api/agent/run", json={"dataset_id": sample_id, "request": "Summarise the dataset"})
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "not_configured"


def test_chat_with_mocked_gemini_grounds_answer_and_saves_session(client, sample_id, monkeypatch):
    from app.services import gemini_service

    captured = {}

    def fake_call(prompt: str, image=None) -> str:
        captured["prompt"] = prompt
        return "North Junction has the highest average traffic volume in this sample dataset."

    monkeypatch.setattr(gemini_service, "_call_gemini", fake_call)
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)

    r = client.post("/api/chat", json={"dataset_id": sample_id, "message": "Which location has the highest traffic?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "North Junction" in body["answer"]
    assert "EVIDENCE" in captured["prompt"]
    assert "North Junction" in captured["prompt"]  # the evidence actually contains the real answer
    msgs = client.get(f"/api/chat/sessions/{body['session_id']}/messages").json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    sessions = client.get(f"/api/chat/sessions/{sample_id}").json()["sessions"]
    assert any(s["id"] == body["session_id"] for s in sessions)


def test_chat_rejects_numeric_claims_missing_from_evidence(client, sample_id, monkeypatch):
    from app.services import gemini_service

    calls = []
    def fake_call(prompt: str, image=None) -> str:
        calls.append(prompt)
        return "The sample has 999999 traffic rows." if len(calls) == 1 else "The evidence does not include that requested measurement."

    monkeypatch.setattr(gemini_service, "_call_gemini", fake_call)
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    response = client.post("/api/chat", json={"dataset_id": sample_id, "message": "What is the traffic row count?"})
    assert response.status_code == 200, response.text
    assert len(calls) == 2
    assert "999999" not in response.json()["answer"]


def test_numeric_answer_guard():
    from app.services.gemini_service import unverified_numbers

    evidence = '{"traffic_volume": {"mean": 1234.5}, "rows": 5040}'
    assert unverified_numbers("The mean is 1,234.5 across 5,040 rows.", evidence) == []
    assert unverified_numbers("The mean is 9999.0.", evidence) == ["9999.0"]


def test_chat_without_dataset_uses_client_history(client, monkeypatch):
    from app.services import gemini_service

    captured = {}

    def fake_call(prompt: str, image=None) -> str:
        captured["prompt"] = prompt
        return "TrafficSense includes traffic analysis and reporting."

    monkeypatch.setattr(gemini_service, "_call_gemini", fake_call)
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    response = client.post("/api/chat", json={"message": "What else can it do?", "history": [{"role": "user", "content": "What is TrafficSense?"}, {"role": "assistant", "content": "A traffic analytics app."}]})
    assert response.status_code == 200, response.text
    assert response.json()["session_id"] is None
    assert "A traffic analytics app." in captured["prompt"]


def test_chat_history_with_route_card_metadata_does_not_return_422(client, monkeypatch):
    from app.services import gemini_service

    captured = {}
    def fake_call(prompt: str, image=None) -> str:
        captured["prompt"] = prompt
        return "The route estimate is available in the prior answer."

    monkeypatch.setattr(gemini_service, "_call_gemini", fake_call)
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    response = client.post("/api/chat", json={
        "message": "Compare that route with another option.",
        "history": [
            {"role": "user", "content": "Find a route from A to B."},
            {"role": "assistant", "content": "Route estimate returned.", "route": {"status": "ok", "routes": [{"distance_meters": 12000}]}},
        ],
    })
    assert response.status_code == 200, response.text
    assert "Route estimate returned." in captured["prompt"]
    assert '"distance_meters"' not in captured["prompt"]


def test_chat_source_router_covers_question_catalog():
    from pathlib import Path
    from app.services.chat_source_router import plan_sources

    catalog = json.loads((Path(__file__).parent / "fixtures" / "chatbot_question_catalog.json").read_text(encoding="utf-8"))
    assert len(catalog) >= 100
    for item in catalog:
        plan = plan_sources(item["question"])
        assert item["expected_source"] in plan["requested_sources"], item["id"]


def test_chat_source_router_marks_unavailable_live_and_legal_sources():
    from app.services.chat_source_router import plan_sources

    weather = plan_sources("Is it raining right now?")
    assert any(item["source"] == "live_weather_provider" for item in weather["unavailable_sources"])
    regulation = plan_sources("What is the current speed limit?")
    assert any(item["source"] == "official_regulations" for item in regulation["unavailable_sources"])


def test_chat_extracts_and_uses_uploaded_text_document(client, monkeypatch):
    from app.services import gemini_service

    captured = {}

    def fake_call(prompt: str, image=None) -> str:
        captured["prompt"] = prompt
        return "The document says traffic safety needs better visibility."

    monkeypatch.setattr(gemini_service, "_call_gemini", fake_call)
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    import base64

    text = "The report recommends better visibility at intersections."
    response = client.post("/api/chat", json={"message": "What does the report recommend?", "document_filename": "notes.txt", "document_base64": base64.b64encode(text.encode()).decode()})
    assert response.status_code == 200, response.text
    assert "better visibility at intersections" in captured["prompt"]


def test_chat_session_can_be_cleared(client, sample_id, monkeypatch):
    from app.services import gemini_service

    monkeypatch.setattr(gemini_service, "_call_gemini", lambda prompt, image=None: "hello")
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    response = client.post("/api/chat", json={"dataset_id": sample_id, "message": "hello"})
    session_id = response.json()["session_id"]
    assert client.delete(f"/api/chat/sessions/{session_id}").status_code == 200
    assert client.get(f"/api/chat/sessions/{session_id}/messages").status_code == 404


def test_monitoring_requires_admin_token(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "admin_monitoring_token", "private-test-token")
    assert client.get("/api/ai/monitoring").status_code == 403
    response = client.get("/api/ai/monitoring", headers={"X-Admin-Token": "private-test-token"})
    assert response.status_code == 200
    body = response.json()
    assert "request_count" in body
    assert "provider_switches" in body
    assert "private-test-token" not in response.text


def test_chat_maps_invalid_key_and_quota_errors(client, sample_id, monkeypatch):
    from app.services import gemini_service

    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)

    def boom(prompt: str, image=None) -> str:
        raise gemini_service.GeminiError("invalid_key", "The Gemini API key was rejected. Check GEMINI_API_KEY in backend/.env.")

    monkeypatch.setattr(gemini_service, "_call_gemini", boom)
    r = client.post("/api/chat", json={"dataset_id": sample_id, "message": "hello"})
    assert r.status_code == 502
    assert r.json()["detail"]["code"] == "invalid_key"

    def quota(prompt: str, image=None) -> str:
        raise gemini_service.GeminiError("quota", "quota reached")

    monkeypatch.setattr(gemini_service, "_call_gemini", quota)
    r = client.post("/api/chat", json={"dataset_id": sample_id, "message": "hello"})
    assert r.status_code == 502
    assert r.json()["detail"]["code"] == "quota"


def test_error_classifier():
    from app.services.gemini_service import GeminiError, _classify_exception

    assert _classify_exception(Exception("401 UNAUTHENTICATED: API key not valid")).code == "invalid_key"
    assert _classify_exception(Exception("429 RESOURCE_EXHAUSTED quota")).code == "quota"
    assert _classify_exception(Exception("connection timeout")).code == "network"
    assert _classify_exception(Exception("weird")).code == "error"


def test_route_pair_cleans_between_to_distance_phrase():
    from app.api.ai import _route_pair

    assert _route_pair("What is the distance between Chennai to Coimbatore?") == ("Chennai", "Coimbatore")


def test_chat_route_lookup_reports_unknown_location(client, monkeypatch):
    from app.services import gemini_service, route_service

    monkeypatch.setattr(route_service, "_geocode", lambda place: None)
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    monkeypatch.setattr(gemini_service, "_call_gemini", lambda prompt, image=None: "Please include a city and country.")
    response = client.post("/api/chat", json={"message": "How far is it from Sulur to Coimbatore Railway Station?"})
    assert response.status_code == 200, response.text
    assert response.json()["route_info"]["status"] == "not_found"
    assert "Sulur" in response.json()["route_info"]["reason"]


def test_route_lookup_uses_provider_result(client, monkeypatch):
    from app.services import gemini_service, route_service

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"code": "Ok", "routes": [{"distance": 12000, "duration": 900, "geometry": "abc", "legs": [{"steps": []}]}]}

    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured["params"] = kwargs["params"]
        return Response()

    monkeypatch.setattr(route_service, "_geocode", lambda place: {"latitude": 11.0, "longitude": 77.0, "display_name": place})
    monkeypatch.setattr(route_service, "_ROUTE_CACHE", {})
    monkeypatch.setattr(route_service.httpx, "get", fake_get)
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    monkeypatch.setattr(gemini_service, "_call_gemini", lambda prompt, image=None: "Provider route found.")
    response = client.post("/api/chat", json={"message": "Find the fastest route from Sulur to Coimbatore."})
    assert response.status_code == 200, response.text
    result = response.json()["route_info"]
    assert result["status"] == "ok"
    assert result["routes"][0]["distance_meters"] == 12000
    assert result["routes"][0]["distance_km"] == 12
    assert result["routes"][0]["duration_minutes"] == 15
    assert result["provider"] == "OSRM + OpenStreetMap"
    assert captured["url"].startswith("https://router.project-osrm.org/route/v1/driving/")
    assert captured["params"]["steps"] == "true"


def test_chat_distance_from_to_phrase_uses_route_provider(client, monkeypatch):
    from app.services import gemini_service, route_service

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"code": "Ok", "routes": [{"distance": 3400, "duration": 600, "geometry": "abc", "legs": [{"steps": []}]}]}

    monkeypatch.setattr(route_service, "_geocode", lambda place: {"latitude": 11.0, "longitude": 77.0, "display_name": place})
    monkeypatch.setattr(route_service, "_ROUTE_CACHE", {})
    monkeypatch.setattr(route_service.httpx, "get", lambda url, **kwargs: Response())
    monkeypatch.setattr(gemini_service, "is_configured", lambda: True)
    monkeypatch.setattr(gemini_service, "_call_gemini", lambda prompt, image=None: "Route distance found.")

    response = client.post("/api/chat", json={"message": "Check distance from Sulur to Coimbatore."})

    assert response.status_code == 200, response.text
    result = response.json()["route_info"]
    assert result["status"] == "ok"
    assert result["routes"][0]["distance_km"] == 3.4


def test_numeric_guard_flags_invented_numbers():
    from app.services.agent_service import find_unverified_numbers

    assert find_unverified_numbers("North Junction averages 2224.38 with 5040 records.", ['{"mean_volume": 2224.38, "records": 5040}']) == []
    bad = find_unverified_numbers("North Junction averages 999.99 with 5040 records.", ['{"mean_volume": 2224.38, "records": 5040}'])
    assert "999.99" in bad
    # small counts are ignored
    assert find_unverified_numbers("There are 3 locations and 4 models.", []) == []


def test_agent_tools_run_python(client, sample_id):
    from app.agents.tools import analyze_dataset, classify_congestion, evaluate_models, analyze_location, generate_report, TOOLS

    assert len(TOOLS) == 6
    out = json.loads(analyze_dataset.invoke({"dataset_id": sample_id}))
    assert out["dataset"]["rows"] == 5040
    assert out["target"]["mean"] > 0

    cong = json.loads(classify_congestion.invoke({"dataset_id": sample_id}))
    assert len(cong["distribution"]) == 3

    loc = json.loads(analyze_location.invoke({"dataset_id": sample_id, "location": "North Junction"}))
    assert loc["location"] == "North Junction"
    assert loc["mean_volume"] > 0

    missing = json.loads(analyze_location.invoke({"dataset_id": sample_id, "location": "Does Not Exist"}))
    assert "error" in missing

    models = json.loads(evaluate_models.invoke({"dataset_id": sample_id}))
    assert "models_by_horizon" in models

    rep = json.loads(generate_report.invoke({"dataset_id": sample_id, "kind": "csv"}))
    assert rep["report_id"] > 0

    err = json.loads(analyze_dataset.invoke({"dataset_id": 999999}))
    assert "error" in err


def test_agent_predict_tool(client, sample_id):
    from app.agents.tools import predict_traffic

    out = json.loads(predict_traffic.invoke({"dataset_id": sample_id, "horizon": "hourly"}))
    assert out["best_model"] in {"LinearRegression", "RandomForest", "GradientBoosting", "XGBoost"}
    assert len(out["forecast_preview"]) == 12
    assert out["best_metrics"]["rmse"] > 0

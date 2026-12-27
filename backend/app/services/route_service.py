"""Optional, provider-backed route lookups for the traffic chatbot."""
from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.core.config import settings


class RouteProviderError(Exception):
    pass


def compute_route(origin: str, destination: str, mode: str = "DRIVE") -> dict:
    """Return route summaries from Google Routes; never synthesize missing facts."""
    key = settings.google_maps_api_key.strip()
    if not key:
        return {
            "status": "unavailable",
            "reason": "Route lookup is not configured. Add GOOGLE_MAPS_API_KEY with Google Routes API enabled to backend/.env.",
            "provider": None,
        }
    mode = mode.upper()
    if mode not in {"DRIVE", "TWO_WHEELER", "WALK", "TRANSIT"}:
        mode = "DRIVE"
    body = {
        "origin": {"address": origin},
        "destination": {"address": destination},
        "travelMode": mode,
        "computeAlternativeRoutes": True,
    }
    if mode == "DRIVE":
        body["routingPreference"] = "TRAFFIC_AWARE_OPTIMAL"
        body["departureTime"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    mask = "routes.distanceMeters,routes.duration,routes.staticDuration,routes.description,routes.polyline.encodedPolyline"
    try:
        response = httpx.post(
            "https://routes.googleapis.com/directions/v2:computeRoutes",
            headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": mask, "Content-Type": "application/json"},
            json=body,
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise RouteProviderError("The configured routing provider could not return a route. Please try again later.") from exc
    routes = payload.get("routes") or []
    if not routes:
        return {"status": "not_found", "reason": "The routing provider did not find a route for these locations.", "provider": "Google Routes"}
    summaries = []
    for index, route in enumerate(routes[:3]):
        summaries.append({
            "index": index,
            "description": route.get("description") or ("Recommended route" if index == 0 else f"Alternative {index}"),
            "distance_meters": route.get("distanceMeters"),
            "duration": route.get("duration"),
            "static_duration": route.get("staticDuration"),
            "encoded_polyline": (route.get("polyline") or {}).get("encodedPolyline"),
        })
    return {
        "status": "ok",
        "provider": "Google Routes",
        "origin": origin,
        "destination": destination,
        "travel_mode": mode,
        "traffic_aware": mode == "DRIVE",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "routes": summaries,
    }

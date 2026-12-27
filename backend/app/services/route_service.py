"""Free OSM geocoding and OSRM driving routes for the traffic chatbot."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import settings


class RouteProviderError(Exception):
    """Raised when the free geocoder/router cannot complete a lookup."""


_GEOCODE_CACHE: dict[str, tuple[float, dict[str, Any] | None]] = {}
_GEOCODE_LOCK = threading.Lock()
_LAST_GEOCODE_REQUEST = 0.0
_ROUTE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_ROUTE_LOCK = threading.Lock()
_LAST_ROUTE_REQUEST = 0.0
_CACHE_TTL_SECONDS = 30 * 24 * 60 * 60


def _geocode(place: str) -> dict[str, Any] | None:
    """Resolve a user-entered place with cached, rate-limited Nominatim calls."""
    global _LAST_GEOCODE_REQUEST
    key = " ".join(place.casefold().split())
    now = time.monotonic()
    with _GEOCODE_LOCK:
        cached = _GEOCODE_CACHE.get(key)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]

        wait_seconds = 1.05 - (now - _LAST_GEOCODE_REQUEST)
        if wait_seconds > 0:
            time.sleep(wait_seconds)
        try:
            response = httpx.get(
                f"{settings.osm_nominatim_url.rstrip('/')}/search",
                params={"q": place, "format": "jsonv2", "limit": 1},
                headers={"User-Agent": settings.osm_user_agent},
                timeout=20,
            )
            response.raise_for_status()
            results = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RouteProviderError("OpenStreetMap place lookup is temporarily unavailable. Try again later or include a city and country.") from exc
        finally:
            _LAST_GEOCODE_REQUEST = time.monotonic()

        result = None
        if isinstance(results, list) and results:
            item = results[0]
            try:
                result = {
                    "latitude": float(item["lat"]),
                    "longitude": float(item["lon"]),
                    "display_name": item.get("display_name") or place,
                }
            except (KeyError, TypeError, ValueError):
                result = None
        _GEOCODE_CACHE[key] = (time.monotonic(), result)
        if len(_GEOCODE_CACHE) > 5000:
            oldest = min(_GEOCODE_CACHE, key=lambda cache_key: _GEOCODE_CACHE[cache_key][0])
            _GEOCODE_CACHE.pop(oldest, None)
        return result


def _instruction(step: dict[str, Any]) -> str:
    maneuver = step.get("maneuver") or {}
    kind = str(maneuver.get("type") or "continue").replace("_", " ")
    modifier = str(maneuver.get("modifier") or "").replace("_", " ")
    road = str(step.get("name") or "the road")
    if kind == "arrive":
        return "Arrive at the destination"
    if kind == "depart":
        return f"Head {modifier + ' ' if modifier else ''}onto {road}"
    if kind == "roundabout":
        exit_number = maneuver.get("exit")
        return f"At the roundabout, take exit {exit_number} onto {road}" if exit_number else f"Continue through the roundabout onto {road}"
    if kind in {"turn", "fork", "end of road", "on ramp", "off ramp", "merge", "exit roundabout"}:
        action = "Take the ramp" if kind in {"on ramp", "off ramp"} else f"{kind.capitalize()} {modifier}".strip()
        return f"{action} onto {road}"
    if kind in {"new name", "continue", "notification"}:
        return f"Continue on {road}"
    return f"{kind.capitalize()} on {road}"


def compute_route(origin: str, destination: str, mode: str = "DRIVE") -> dict[str, Any]:
    """Return worldwide OSM/OSRM driving route distance, ETA, geometry and steps."""
    global _LAST_ROUTE_REQUEST
    mode = mode.upper()
    if mode not in {"DRIVE", "DRIVING"}:
        return {
            "status": "unavailable",
            "reason": "The free public OSRM endpoint currently provides driving routes only in this app.",
            "provider": "OSRM + OpenStreetMap",
        }

    start = _geocode(origin)
    if not start:
        return {"status": "not_found", "reason": f"OpenStreetMap could not find an unambiguous match for {origin}. Include a city or country.", "provider": "Nominatim"}
    end = _geocode(destination)
    if not end:
        return {"status": "not_found", "reason": f"OpenStreetMap could not find an unambiguous match for {destination}. Include a city or country.", "provider": "Nominatim"}

    cache_key = f"{origin.casefold().strip()}|{destination.casefold().strip()}"
    with _ROUTE_LOCK:
        cached_route = _ROUTE_CACHE.get(cache_key)
        if cached_route and time.monotonic() - cached_route[0] < _CACHE_TTL_SECONDS:
            return cached_route[1]

    coordinates = f"{start['longitude']},{start['latitude']};{end['longitude']},{end['latitude']}"
    base_url = settings.osrm_base_url.rstrip("/")
    url = f"{base_url}/route/v1/driving/{quote(coordinates, safe=',;.-')}"
    with _ROUTE_LOCK:
        cached_route = _ROUTE_CACHE.get(cache_key)
        if cached_route and time.monotonic() - cached_route[0] < _CACHE_TTL_SECONDS:
            return cached_route[1]
        wait_seconds = 1.05 - (time.monotonic() - _LAST_ROUTE_REQUEST)
        if wait_seconds > 0:
            time.sleep(wait_seconds)
        try:
            response = httpx.get(
                url,
                params={"alternatives": "true", "steps": "true", "geometries": "polyline", "overview": "full"},
                headers={"User-Agent": settings.osm_user_agent},
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RouteProviderError("The free OSRM route service is temporarily unavailable. Try again later.") from exc
        finally:
            _LAST_ROUTE_REQUEST = time.monotonic()

    routes = payload.get("routes") or []
    if payload.get("code") != "Ok" or not routes:
        return {"status": "not_found", "reason": "OSRM could not find a driving route between these locations.", "provider": "OSRM + OpenStreetMap"}

    summaries = []
    for index, route in enumerate(routes[:3]):
        distance_meters = route.get("distance")
        duration_seconds = route.get("duration")
        legs = route.get("legs") or []
        directions = []
        for leg in legs:
            for step in leg.get("steps") or []:
                distance = float(step.get("distance") or 0)
                duration = float(step.get("duration") or 0)
                directions.append({
                    "instruction": _instruction(step),
                    "distance_meters": round(distance),
                    "distance_km": round(distance / 1000, 2),
                    "duration_seconds": round(duration),
                    "duration_minutes": round(duration / 60, 1),
                })
        summaries.append({
            "index": index,
            "description": "Recommended driving route" if index == 0 else f"Alternative {index}",
            "distance_meters": round(float(distance_meters)) if distance_meters is not None else None,
            "distance_km": round(float(distance_meters) / 1000, 2) if distance_meters is not None else None,
            "duration": f"{duration_seconds}s" if duration_seconds is not None else None,
            "duration_minutes": round(float(duration_seconds) / 60, 1) if duration_seconds is not None else None,
            "static_duration": None,
            "static_minutes": None,
            "encoded_polyline": route.get("geometry"),
            "directions": directions,
        })

    result = {
        "status": "ok",
        "provider": "OSRM + OpenStreetMap",
        "origin": origin,
        "destination": destination,
        "resolved_origin": start["display_name"],
        "resolved_destination": end["display_name"],
        "travel_mode": "DRIVE",
        "traffic_aware": False,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "notice": "Distance and travel time are OSRM estimates based on OpenStreetMap road data, not live traffic conditions.",
        "routes": summaries,
    }
    with _ROUTE_LOCK:
        _ROUTE_CACHE[cache_key] = (time.monotonic(), result)
    return result

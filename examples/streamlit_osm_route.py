"""Small keyless Streamlit route finder using OSM Nominatim and OSRM."""
from __future__ import annotations

import os
import threading
import time
from typing import Any

import folium
import requests
import streamlit as st
from streamlit_folium import st_folium


NOMINATIM_URL = os.getenv("OSM_NOMINATIM_URL", "https://nominatim.openstreetmap.org").rstrip("/")
OSRM_BASE_URL = os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org").rstrip("/")
USER_AGENT = os.getenv("OSM_USER_AGENT", "TrafficSense-Streamlit/1.0 (set a maintainer contact)")
REQUEST_TIMEOUT = 25
_geocode_lock = threading.Lock()
_last_geocode_request = 0.0


@st.cache_data(ttl=60 * 60 * 24 * 30, show_spinner=False)
def geocode_place(place: str) -> dict[str, Any] | None:
    """Submit one explicit place search; this is not autocomplete."""
    global _last_geocode_request
    with _geocode_lock:
        wait_seconds = 1.05 - (time.monotonic() - _last_geocode_request)
        if wait_seconds > 0:
            time.sleep(wait_seconds)
        response = requests.get(
            f"{NOMINATIM_URL}/search",
            params={"q": place, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        _last_geocode_request = time.monotonic()
    response.raise_for_status()
    results = response.json()
    if not results:
        return None
    item = results[0]
    return {"lat": float(item["lat"]), "lon": float(item["lon"]), "label": item.get("display_name", place)}


def route_between(origin: str, destination: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    start = geocode_place(origin)
    end = geocode_place(destination)
    if start is None:
        raise ValueError(f"Could not find origin: {origin}. Add a city or country.")
    if end is None:
        raise ValueError(f"Could not find destination: {destination}. Add a city or country.")

    coordinates = f"{start['lon']},{start['lat']};{end['lon']},{end['lat']}"
    response = requests.get(
        f"{OSRM_BASE_URL}/route/v1/driving/{coordinates}",
        params={"alternatives": "true", "steps": "true", "overview": "full", "geometries": "geojson"},
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise ValueError("OSRM could not find a driving route between those places.")
    return start, end, payload["routes"][0]


def step_text(step: dict[str, Any]) -> str:
    maneuver = step.get("maneuver") or {}
    kind = str(maneuver.get("type") or "continue").replace("_", " ")
    modifier = str(maneuver.get("modifier") or "").replace("_", " ")
    road = step.get("name") or "the road"
    if kind == "arrive":
        instruction = "Arrive at the destination"
    elif kind == "depart":
        instruction = f"Head {modifier + ' ' if modifier else ''}onto {road}"
    elif kind == "roundabout":
        exit_no = maneuver.get("exit")
        instruction = f"At the roundabout, take exit {exit_no} onto {road}" if exit_no else f"Continue through the roundabout onto {road}"
    elif kind in {"turn", "fork", "end of road", "merge", "on ramp", "off ramp"}:
        action = "Take the ramp" if kind in {"on ramp", "off ramp"} else f"{kind.capitalize()} {modifier}".strip()
        instruction = f"{action} onto {road}"
    else:
        instruction = f"Continue on {road}"
    return instruction


def main() -> None:
    st.set_page_config(page_title="Free OSM Route Finder", page_icon="🗺️", layout="wide")
    st.title("Free worldwide road route")
    st.caption("OpenStreetMap place search + OSRM driving route. Results are estimates, not live traffic.")
    with st.form("route-search"):
        origin = st.text_input("Start location", placeholder="Coimbatore, India")
        destination = st.text_input("Destination", placeholder="Chennai, India")
        submitted = st.form_submit_button("Find driving route", type="primary")

    if not submitted:
        st.info("Enter two places and submit. Searches happen only on submit; there is no autocomplete.")
        return
    if not origin.strip() or not destination.strip():
        st.error("Enter both a start location and a destination.")
        return

    try:
        with st.spinner("Finding places and calculating the route…"):
            start, end, route = route_between(origin.strip(), destination.strip())
    except (requests.RequestException, ValueError) as exc:
        st.error(str(exc))
        return

    distance_km = route["distance"] / 1000
    duration_minutes = route["duration"] / 60
    col1, col2 = st.columns(2)
    col1.metric("Road distance", f"{distance_km:,.2f} km")
    col2.metric("Estimated driving time", f"{duration_minutes:,.0f} min")
    st.write(f"**From:** {start['label']}")
    st.write(f"**To:** {end['label']}")

    coordinates = route["geometry"]["coordinates"]
    locations = [(lat, lon) for lon, lat in coordinates]
    center = [sum(point[0] for point in locations) / len(locations), sum(point[1] for point in locations) / len(locations)]
    map_view = folium.Map(location=center, zoom_start=6, tiles="OpenStreetMap", control_scale=True)
    folium.PolyLine(locations, color="#ef4444", weight=6, opacity=0.9, tooltip=f"{distance_km:.2f} km · {duration_minutes:.0f} min").add_to(map_view)
    folium.Marker(locations[0], tooltip="Start", popup=start["label"], icon=folium.Icon(color="green")).add_to(map_view)
    folium.Marker(locations[-1], tooltip="Destination", popup=end["label"], icon=folium.Icon(color="red")).add_to(map_view)
    map_view.fit_bounds(locations)
    st_folium(map_view, use_container_width=True, height=520, returned_objects=[])

    st.subheader("Driving directions")
    steps = [step for leg in route.get("legs", []) for step in leg.get("steps", [])]
    for index, step in enumerate(steps, start=1):
        distance = float(step.get("distance") or 0) / 1000
        minutes = float(step.get("duration") or 0) / 60
        st.write(f"{index}. {step_text(step)} — {distance:.2f} km, about {minutes:.1f} min")
    st.caption("Map data © OpenStreetMap contributors · ODbL. Routing by OSRM. Neither service provides live traffic or an uptime guarantee on its public endpoint.")


if __name__ == "__main__":
    main()

"""Two-Wheeler Routes & Nearby Parking service for EcoRide (Motorbikes & Scooters).

Supports:
- Google Maps Platform Geocoding API (address -> lat/lng)
- Google Maps Platform Routes API using ``TWO_WHEELER`` travel mode
- Google Maps Platform Places API (New) nearby parking search

Design guarantees:
- API keys are loaded ONLY from environment variables or ``st.secrets`` (never hardcoded).
- Never fabricates routes, distances, durations, parking availability, or station coordinates.
- Labels general vehicle parking honestly as ``General Parking`` unless the source
  explicitly identifies it as motorcycle/scooter/two-wheeler parking.
"""

from __future__ import annotations

import math
import os
from typing import Any

import requests

GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
PLACES_NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"


class MapServiceError(Exception):
    """Raised when a mapping API call cannot be completed cleanly."""


def get_google_maps_api_key() -> str:
    """Read ``GOOGLE_MAPS_API_KEY`` from environment variables or Streamlit secrets."""
    env_key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        import streamlit as st  # Local import keeps unit tests independent of Streamlit runtime

        secret_key = str(st.secrets.get("GOOGLE_MAPS_API_KEY", "")).strip()
        if secret_key:
            return secret_key
    except Exception:
        pass
    return ""


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute straight-line distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode a Google encoded polyline string into ``[(lat, lng), ...]`` points."""
    points: list[tuple[float, float]] = []
    index = lat = lng = 0
    length = len(encoded or "")

    while index < length:
        for is_lng in (False, True):
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        points.append((lat / 1e5, lng / 1e5))
    return points


def _parse_duration_seconds(raw_duration: str | None) -> int:
    if not raw_duration:
        return 0
    cleaned = str(raw_duration).strip().rstrip("s")
    try:
        return int(float(cleaned))
    except ValueError:
        return 0


def format_duration(seconds: int) -> str:
    """Format seconds as a friendly duration string such as ``24 mins`` or ``1 hr 12 mins``."""
    mins = max(1, round(seconds / 60)) if seconds > 0 else 0
    if mins < 60:
        return f"{mins} min" if mins == 1 else f"{mins} mins"
    hours, rem = divmod(mins, 60)
    return f"{hours} hr {rem} mins" if rem else f"{hours} hr"


def geocode_address(
    address: str,
    api_key: str | None = None,
    timeout: int = 10,
) -> dict[str, Any]:
    """Convert an address/locality into coordinates using Google Geocoding API."""
    clean = (address or "").strip()
    if not clean:
        raise MapServiceError("Please enter a valid address or destination.")
    key = (api_key if api_key is not None else get_google_maps_api_key()).strip()
    if not key:
        raise MapServiceError(
            "GOOGLE_MAPS_API_KEY is not configured. Add it to your environment or .streamlit/secrets.toml."
        )

    try:
        resp = requests.get(
            GEOCODE_URL,
            params={"address": clean, "key": key, "region": "in"},
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise MapServiceError(f"Geocoding request failed: {exc}") from exc

    status = payload.get("status")
    results = payload.get("results") or []
    if status != "OK" or not results:
        raise MapServiceError(
            f"Could not find coordinates for '{clean}' (status: {status or 'NO_RESULTS'})."
        )

    loc = results[0]["geometry"]["location"]
    return {
        "lat": float(loc["lat"]),
        "lng": float(loc["lng"]),
        "formatted_address": results[0].get("formatted_address", clean),
    }


def compute_two_wheeler_route(
    origin: tuple[float, float],
    destination: tuple[float, float],
    api_key: str | None = None,
    alternatives: bool = True,
    timeout: int = 12,
) -> list[dict[str, Any]]:
    """Request motorbike/scooter route(s) from Google Routes API using ``TWO_WHEELER`` mode."""
    key = (api_key if api_key is not None else get_google_maps_api_key()).strip()
    if not key:
        raise MapServiceError(
            "GOOGLE_MAPS_API_KEY is not configured. Configure your key to calculate live TWO_WHEELER routes."
        )

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline,routes.description",
    }
    body = {
        "origin": {"location": {"latLng": {"latitude": origin[0], "longitude": origin[1]}}},
        "destination": {"location": {"latLng": {"latitude": destination[0], "longitude": destination[1]}}},
        "travelMode": "TWO_WHEELER",
        "routingPreference": "TRAFFIC_AWARE",
        "computeAlternativeRoutes": bool(alternatives),
        "units": "METRIC",
    }

    try:
        resp = requests.post(ROUTES_URL, json=body, headers=headers, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise MapServiceError(f"Route API request failed: {exc}") from exc

    raw_routes = payload.get("routes") or []
    if not raw_routes:
        raise MapServiceError(
            "No TWO_WHEELER route could be calculated for the selected points. "
            "Try a different destination or check regional TWO_WHEELER support."
        )

    parsed: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_routes, start=1):
        meters = int(r.get("distanceMeters", 0) or 0)
        secs = _parse_duration_seconds(r.get("duration"))
        encoded = (r.get("polyline") or {}).get("encodedPolyline", "")
        parsed.append(
            {
                "route_number": idx,
                "description": r.get("description") or f"Route {idx} (Two-Wheeler)",
                "distance_km": round(meters / 1000.0, 2),
                "duration_seconds": secs,
                "duration_text": format_duration(secs),
                "coordinates": decode_polyline(encoded) if encoded else [origin, destination],
                "travel_mode": "TWO_WHEELER",
            }
        )
    return parsed


def _classify_parking_type(name: str, types: list[str]) -> str:
    """Classify parking honestly without inventing two-wheeler confirmation."""
    text = (name or "").lower()
    keywords = ("two wheeler", "two-wheeler", "2 wheeler", "2-wheeler", "bike parking", "scooter", "motorcycle")
    if any(k in text for k in keywords) or "motorcycle_parking" in types:
        return "Two-Wheeler Parking"
    return "General Parking"


def find_nearby_parking(
    center: tuple[float, float],
    radius_meters: int = 1500,
    max_results: int = 10,
    api_key: str | None = None,
    timeout: int = 12,
) -> list[dict[str, Any]]:
    """Search nearby parking locations using Google Places API (New)."""
    key = (api_key if api_key is not None else get_google_maps_api_key()).strip()
    if not key:
        raise MapServiceError(
            "GOOGLE_MAPS_API_KEY is not configured. Configure your key to search live nearby parking."
        )

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": (
            "places.displayName,places.formattedAddress,places.location,"
            "places.types,places.regularOpeningHours"
        ),
    }
    body = {
        "includedTypes": ["parking"],
        "maxResultCount": min(20, max(1, int(max_results))),
        "locationRestriction": {
            "circle": {
                "center": {"latitude": center[0], "longitude": center[1]},
                "radius": float(radius_meters),
            }
        },
    }

    try:
        resp = requests.post(PLACES_NEARBY_URL, json=body, headers=headers, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise MapServiceError(f"Nearby parking search failed: {exc}") from exc

    places = payload.get("places") or []
    results: list[dict[str, Any]] = []
    for place in places:
        loc = place.get("location") or {}
        lat = loc.get("latitude")
        lng = loc.get("longitude")
        if lat is None or lng is None:
            continue
        name = (place.get("displayName") or {}).get("text", "Unnamed Parking")
        types = place.get("types") or []
        hours_obj = place.get("regularOpeningHours") or {}
        weekday_desc = hours_obj.get("weekdayDescriptions") or []
        results.append(
            {
                "name": name,
                "address": place.get("formattedAddress", "Address not provided"),
                "lat": float(lat),
                "lng": float(lng),
                "distance_km": haversine_km(center[0], center[1], float(lat), float(lng)),
                "category": _classify_parking_type(name, types),
                "opening_hours": "; ".join(weekday_desc[:2]) if weekday_desc else "Not provided",
                "availability_note": (
                    "Live parking availability is not provided by the selected data source. "
                    "Please confirm availability with the parking operator."
                ),
            }
        )

    # Prioritize confirmed Two-Wheeler Parking first, then sort by distance.
    results.sort(key=lambda r: (0 if r["category"] == "Two-Wheeler Parking" else 1, r["distance_km"]))
    return results


# ---------------------------------------------------------------------------
# Free, Real-Time OpenStreetMap APIs (No API Key Required)
# Nominatim (geocoding) + Overpass (EV charging & parking) + OSRM (routing)
# ---------------------------------------------------------------------------

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OSRM_ROUTE_URL = "https://router.project-osrm.org/route/v1/driving"
OSM_HEADERS = {"User-Agent": "EcoRide-Student-Project/1.0"}


def osm_geocode_address(address: str, timeout: int = 10) -> dict[str, Any]:
    """Geocode an address/landmark using free real-time OpenStreetMap Nominatim."""
    clean = (address or "").strip()
    if not clean:
        raise MapServiceError("Please enter a valid address or destination.")
    try:
        resp = requests.get(
            NOMINATIM_URL,
            params={"q": clean, "format": "json", "limit": 1, "countrycodes": "in"},
            headers=OSM_HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        results = resp.json()
    except requests.RequestException as exc:
        raise MapServiceError(f"Live geocoding failed: {exc}") from exc

    if not results:
        raise MapServiceError(f"Could not find coordinates for '{clean}'.")
    first = results[0]
    return {
        "lat": float(first["lat"]),
        "lng": float(first["lon"]),
        "formatted_address": first.get("display_name", clean),
    }


def osm_compute_route(
    origin: tuple[float, float],
    destination: tuple[float, float],
    timeout: int = 12,
) -> list[dict[str, Any]]:
    """Calculate a real-time road route via OSRM (free, no API key required)."""
    url = f"{OSRM_ROUTE_URL}/{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
    try:
        resp = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson", "alternatives": "true"},
            headers=OSM_HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise MapServiceError(f"Live route request failed: {exc}") from exc

    raw_routes = payload.get("routes") or []
    if not raw_routes:
        raise MapServiceError("No route found between the selected points.")

    parsed: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_routes, start=1):
        coords_geojson = (r.get("geometry") or {}).get("coordinates") or []
        coords = [(float(pt[1]), float(pt[0])) for pt in coords_geojson]
        meters = float(r.get("distance", 0.0) or 0.0)
        secs = int(float(r.get("duration", 0.0) or 0.0))
        parsed.append(
            {
                "route_number": idx,
                "description": f"Live Route {idx} (OpenStreetMap / OSRM)",
                "distance_km": round(meters / 1000.0, 2),
                "duration_seconds": secs,
                "duration_text": format_duration(secs),
                "coordinates": coords if coords else [origin, destination],
                "travel_mode": "ROAD (OSRM estimate)",
            }
        )
    return parsed


def _overpass_search(
    center: tuple[float, float],
    radius_meters: int,
    amenity: str,
    max_results: int = 15,
    timeout: int = 15,
) -> list[dict[str, Any]]:
    query = (
        f"[out:json][timeout:12];"
        f"("
        f'node["amenity"="{amenity}"](around:{int(radius_meters)},{center[0]},{center[1]});'
        f'way["amenity"="{amenity}"](around:{int(radius_meters)},{center[0]},{center[1]});'
        f");out center {int(max_results)};"
    )
    try:
        resp = requests.post(OVERPASS_URL, data={"data": query}, headers=OSM_HEADERS, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise MapServiceError(f"Real-time {amenity} search failed: {exc}") from exc
    return payload.get("elements") or []


def osm_find_nearby_charging_stations(
    center: tuple[float, float],
    radius_meters: int = 2500,
    max_results: int = 15,
) -> list[dict[str, Any]]:
    """Find real-time nearby EV charging stations via OpenStreetMap Overpass API."""
    elements = _overpass_search(center, radius_meters, "charging_station", max_results=max_results)
    results: list[dict[str, Any]] = []
    for el in elements:
        lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if lat is None or lng is None:
            continue
        tags = el.get("tags") or {}
        name = tags.get("name") or tags.get("operator") or "EV Charging Station"
        addr_parts = [tags.get("addr:street"), tags.get("addr:suburb"), tags.get("addr:city")]
        address = ", ".join(p for p in addr_parts if p) or "See map pin for exact location"
        results.append(
            {
                "name": name,
                "operator": tags.get("operator", "Not specified"),
                "address": address,
                "lat": float(lat),
                "lng": float(lng),
                "distance_km": haversine_km(center[0], center[1], float(lat), float(lng)),
                "socket": tags.get("socket:type2") or tags.get("capacity") or "Not specified",
                "opening_hours": tags.get("opening_hours", "Not provided"),
            }
        )
    results.sort(key=lambda r: r["distance_km"])
    return results


def osm_find_nearby_parking(
    center: tuple[float, float],
    radius_meters: int = 1500,
    max_results: int = 15,
) -> list[dict[str, Any]]:
    """Find real-time nearby parking spots via OpenStreetMap Overpass API."""
    elements = _overpass_search(center, radius_meters, "parking", max_results=max_results)
    results: list[dict[str, Any]] = []
    for el in elements:
        lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if lat is None or lng is None:
            continue
        tags = el.get("tags") or {}
        name = tags.get("name") or "Parking Area"
        is_two_wheeler = (
            tags.get("motorcycle") == "yes"
            or "two wheeler" in name.lower()
            or "scooter" in name.lower()
            or "bike" in name.lower()
        )
        addr_parts = [tags.get("addr:street"), tags.get("addr:suburb"), tags.get("addr:city")]
        address = ", ".join(p for p in addr_parts if p) or "See map pin for exact location"
        results.append(
            {
                "name": name,
                "address": address,
                "lat": float(lat),
                "lng": float(lng),
                "distance_km": haversine_km(center[0], center[1], float(lat), float(lng)),
                "category": "Two-Wheeler Parking" if is_two_wheeler else "General Parking",
                "opening_hours": tags.get("opening_hours", "Not provided"),
                "availability_note": (
                    "Live parking availability is not provided by OpenStreetMap. "
                    "Please confirm availability with the parking operator."
                ),
            }
        )
    results.sort(key=lambda r: (0 if r["category"] == "Two-Wheeler Parking" else 1, r["distance_km"]))
    return results

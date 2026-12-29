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
    waypoints: list[tuple[float, float]] | None = None,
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
        "X-Goog-FieldMask": (
            "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline,"
            "routes.description,routes.legs.steps.navigationInstruction"
        ),
    }
    body: dict[str, Any] = {
        "origin": {"location": {"latLng": {"latitude": origin[0], "longitude": origin[1]}}},
        "destination": {"location": {"latLng": {"latitude": destination[0], "longitude": destination[1]}}},
        "travelMode": "TWO_WHEELER",
        "routingPreference": "TRAFFIC_AWARE",
        "computeAlternativeRoutes": bool(alternatives and not waypoints),
        "units": "METRIC",
    }
    if waypoints:
        body["intermediates"] = [
            {"location": {"latLng": {"latitude": wp[0], "longitude": wp[1]}}}
            for wp in waypoints
        ]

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
        steps: list[str] = []
        for leg in r.get("legs") or []:
            for step in leg.get("steps") or []:
                instr = (step.get("navigationInstruction") or {}).get("instructions")
                if instr:
                    steps.append(str(instr).strip())
        parsed.append(
            {
                "route_number": idx,
                "description": r.get("description") or f"Route {idx} (Google TWO_WHEELER)",
                "distance_km": round(meters / 1000.0, 2),
                "duration_seconds": secs,
                "duration_text": format_duration(secs),
                "coordinates": decode_polyline(encoded) if encoded else [origin, destination],
                "travel_mode": "TWO_WHEELER",
                "provider": "Google Routes API",
                "steps": steps,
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


def osm_search_locations(
    query: str,
    limit: int = 8,
    timeout: int = 8,
    origin: tuple[float, float] | None = None,
) -> list[dict[str, Any]]:
    """Return Google Maps-style autocomplete suggestions sorted closest → farthest from ``origin``."""
    clean = (query or "").strip()
    if len(clean) < 3:
        return []
    try:
        resp = requests.get(
            NOMINATIM_URL,
            params={"q": clean, "format": "json", "limit": int(limit), "countrycodes": "in"},
            headers=OSM_HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        rows = resp.json() or []
    except requests.RequestException:
        return []

    suggestions: list[dict[str, Any]] = []
    for item in rows:
        lat = float(item["lat"])
        lng = float(item["lon"])
        dist = haversine_km(origin[0], origin[1], lat, lng) if origin is not None else None
        suggestions.append(
            {
                "lat": lat,
                "lng": lng,
                "formatted_address": item.get("display_name", clean),
                "distance_km": dist,
            }
        )
    if origin is not None:
        suggestions.sort(key=lambda s: float(s["distance_km"]))
    return suggestions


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
    waypoints: list[tuple[float, float]] | None = None,
    timeout: int = 12,
) -> list[dict[str, Any]]:
    """Calculate a real-time road route via OSRM (supports optional intermediate waypoints)."""
    points: list[tuple[float, float]] = [origin] + list(waypoints or []) + [destination]
    coord_str = ";".join(f"{pt[1]},{pt[0]}" for pt in points)
    url = f"{OSRM_ROUTE_URL}/{coord_str}"
    try:
        resp = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson", "alternatives": "true" if not waypoints else "false"},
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


# ---------------------------------------------------------------------------
# Route-Based Energy (EV Charging) & Fuel (Petrol/Diesel) Station Discovery
# ---------------------------------------------------------------------------

_ROUTE_STATION_CACHE: dict[tuple[Any, ...], list[dict[str, Any]]] = {}


def sample_route_points(
    route_coords: list[tuple[float, float]],
    interval_km: float = 6.0,
    max_samples: int = 8,
) -> list[tuple[float, float]]:
    """Sample points evenly along the entire route geometry (always includes start & end)."""
    if not route_coords:
        return []
    if len(route_coords) == 1:
        return [route_coords[0]]

    # Cumulative distances along the polyline
    cum_km = [0.0]
    for i in range(1, len(route_coords)):
        cum_km.append(
            cum_km[-1]
            + haversine_km(
                route_coords[i - 1][0],
                route_coords[i - 1][1],
                route_coords[i][0],
                route_coords[i][1],
            )
        )
    total_km = cum_km[-1]
    if total_km <= interval_km:
        return [route_coords[0], route_coords[-1]]

    num_segments = min(max_samples - 1, max(2, int(math.ceil(total_km / max(1.0, interval_km)))))
    targets = [total_km * (i / num_segments) for i in range(num_segments + 1)]

    samples: list[tuple[float, float]] = []
    idx = 0
    for target in targets:
        while idx < len(cum_km) - 2 and cum_km[idx + 1] < target:
            idx += 1
        samples.append(route_coords[idx])
    samples[-1] = route_coords[-1]
    return samples


def distance_and_position_along_route(
    point: tuple[float, float],
    route_coords: list[tuple[float, float]],
) -> tuple[float, float, float]:
    """Return ``(distance_from_route_km, distance_along_route_km, total_route_km)``.

    Uses true point-to-segment projection so stations beside long straight
    road segments are measured accurately against the route corridor.
    """
    if not route_coords:
        return 0.0, 0.0, 0.0
    if len(route_coords) == 1:
        return haversine_km(point[0], point[1], route_coords[0][0], route_coords[0][1]), 0.0, 0.0

    cum = 0.0
    best_dist = float("inf")
    best_along = 0.0
    px, py = point[1], point[0]

    for i in range(1, len(route_coords)):
        a = route_coords[i - 1]
        b = route_coords[i]
        seg_len = haversine_km(a[0], a[1], b[0], b[1])
        ax, ay = a[1], a[0]
        bx, by = b[1], b[0]
        dx, dy = bx - ax, by - ay
        denom = dx * dx + dy * dy
        t = 0.0 if denom == 0.0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
        proj_lat = ay + t * dy
        proj_lng = ax + t * dx
        d = haversine_km(point[0], point[1], proj_lat, proj_lng)
        if d < best_dist:
            best_dist = d
            best_along = cum + (t * seg_len)
        cum += seg_len

    return round(best_dist, 2), round(best_along, 2), round(cum, 2)


def _extract_ev_details(tags: dict[str, Any]) -> tuple[str, str]:
    """Extract EV connector types & charging power honestly from OSM tags."""
    connectors = []
    for key, label in [
        ("socket:type2", "Type 2"),
        ("socket:ccs", "CCS"),
        ("socket:chademo", "CHAdeMO"),
        ("socket:indian_type_3pin", "3-Pin"),
        ("socket:type_g", "Type G"),
    ]:
        if tags.get(key) and str(tags.get(key)).lower() not in ("no", "0"):
            connectors.append(label)
    power = tags.get("socket:type2:output") or tags.get("output") or tags.get("power") or "Not specified"
    conn_str = ", ".join(connectors) if connectors else "Not specified"
    return conn_str, str(power)


def _extract_fuel_types(tags: dict[str, Any]) -> tuple[list[str], bool]:
    """Extract fuel types honestly; NEVER assumes diesel unless explicitly tagged."""
    fuels: list[str] = []
    has_diesel = False
    has_petrol = False
    for key, label in [
        ("fuel:petrol", "Petrol"),
        ("fuel:octane_91", "Petrol"),
        ("fuel:octane_95", "Petrol"),
        ("fuel:diesel", "Diesel"),
        ("fuel:cng", "CNG"),
        ("fuel:lpg", "LPG"),
    ]:
        val = str(tags.get(key, "")).strip().lower()
        if val == "yes":
            if label not in fuels:
                fuels.append(label)
            if label == "Diesel":
                has_diesel = True
            if label == "Petrol":
                has_petrol = True
    # Only flag diesel if explicitly tagged fuel:diesel=yes!
    return fuels, has_diesel


def _parse_overpass_station_element(el: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize a single OSM Overpass charging_station or fuel element."""
    lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
    lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
    if lat is None or lng is None:
        return None
    tags = el.get("tags") or {}
    amenity = str(tags.get("amenity", "")).strip().lower()
    osm_id = f"{el.get('type', 'node')}:{el.get('id', f'{lat:.5f},{lng:.5f}')}"

    addr_parts = [tags.get("addr:street"), tags.get("addr:suburb"), tags.get("addr:city")]
    address = ", ".join(p for p in addr_parts if p) or "See map pin for exact location"
    brand = tags.get("brand") or tags.get("operator") or "Unknown"
    hours = tags.get("opening_hours") or "Not provided"
    phone = tags.get("phone") or tags.get("contact:phone") or "Not provided"

    if amenity == "charging_station":
        name = tags.get("name") or tags.get("operator") or "EV Charging Station"
        connectors, power = _extract_ev_details(tags)
        return {
            "station_uid": osm_id,
            "name": name,
            "category": "EV Charging",
            "categories": ["EV Charging"],
            "has_diesel": False,
            "operator": brand,
            "address": address,
            "lat": float(lat),
            "lng": float(lng),
            "opening_hours": hours,
            "phone": phone,
            "connector_types": connectors,
            "charging_power": power,
            "fuel_types": "N/A",
            "live_info_note": "Live charger availability & pricing are not provided by OpenStreetMap.",
        }

    if amenity == "fuel":
        name = tags.get("name") or tags.get("brand") or "Fuel Station"
        fuels, has_diesel = _extract_fuel_types(tags)
        cats = ["Petrol Pumps"]
        if has_diesel:
            cats.append("Diesel Fuel Stations")
        fuel_label = ", ".join(fuels) if fuels else "Not specified (confirm at station)"
        return {
            "station_uid": osm_id,
            "name": name,
            "category": "Petrol & Diesel" if has_diesel else "Petrol Pump",
            "categories": cats,
            "has_diesel": has_diesel,
            "operator": brand,
            "address": address,
            "lat": float(lat),
            "lng": float(lng),
            "opening_hours": hours,
            "phone": phone,
            "connector_types": "N/A",
            "charging_power": "N/A",
            "fuel_types": fuel_label,
            "live_info_note": "Live fuel prices & availability are not provided by OpenStreetMap.",
        }
    return None


def find_stations_along_route(
    route_coords: list[tuple[float, float]],
    corridor_km: float = 5.0,
    sample_interval_km: float = 6.0,
    include_outside_corridor: bool = False,
    timeout: int = 18,
    use_cache: bool = True,
) -> list[dict[str, Any]]:
    """Discover both EV charging and petrol/diesel fuel stations along the ENTIRE route.

    1. Samples the full OSRM route geometry at ``sample_interval_km``.
    2. Issues a single batched Overpass query covering all sampled corridors.
    3. Deduplicates by OSM element ID and near-duplicate coordinates (~30m).
    4. Computes distance-from-route and approximate position along the route.
    5. Filters to ``corridor_km`` (unless ``include_outside_corridor=True``).
    6. Sorts strictly by position along the route (origin -> destination).
    """
    if not route_coords:
        return []

    corridor = max(0.5, float(corridor_km))
    radius_m = int(min(15000, max(1000, corridor * 1000)))
    samples = sample_route_points(route_coords, interval_km=sample_interval_km, max_samples=8)

    cache_key = (
        tuple((round(p[0], 3), round(p[1], 3)) for p in samples),
        radius_m,
        bool(include_outside_corridor),
    )
    if use_cache and cache_key in _ROUTE_STATION_CACHE:
        return list(_ROUTE_STATION_CACHE[cache_key])

    # Run balanced per-sample Overpass corridor queries (bounded batch) so start,
    # middle, and end segments ALL return stations instead of one end filling the cap!
    per_sample_limit = 80
    elements: list[dict[str, Any]] = []
    last_error: Exception | None = None
    for lat, lng in samples:
        query = (
            f"[out:json][timeout:12];("
            f'node["amenity"="charging_station"](around:{radius_m},{lat:.5f},{lng:.5f});'
            f'way["amenity"="charging_station"](around:{radius_m},{lat:.5f},{lng:.5f});'
            f'node["amenity"="fuel"](around:{radius_m},{lat:.5f},{lng:.5f});'
            f'way["amenity"="fuel"](around:{radius_m},{lat:.5f},{lng:.5f});'
            f");out center {per_sample_limit};"
        )
        try:
            resp = requests.post(OVERPASS_URL, data={"data": query}, headers=OSM_HEADERS, timeout=timeout)
            resp.raise_for_status()
            elements.extend((resp.json() or {}).get("elements") or [])
        except requests.RequestException as exc:
            last_error = exc
            continue

    if not elements and last_error is not None:
        raise MapServiceError(f"Route station discovery failed (Overpass API): {last_error}") from last_error
    seen_ids: set[str] = set()
    seen_coords: list[tuple[float, float]] = []
    results: list[dict[str, Any]] = []

    for el in elements:
        parsed = _parse_overpass_station_element(el)
        if parsed is None:
            continue
        if parsed["station_uid"] in seen_ids:
            continue
        pt = (parsed["lat"], parsed["lng"])
        if any(haversine_km(pt[0], pt[1], sc[0], sc[1]) < 0.03 for sc in seen_coords):
            continue
        seen_ids.add(parsed["station_uid"])
        seen_coords.append(pt)

        dist_from_route, dist_along, total_km = distance_and_position_along_route(pt, route_coords)
        if not include_outside_corridor and dist_from_route > corridor:
            continue

        parsed["distance_from_route_km"] = dist_from_route
        parsed["distance_along_route_km"] = dist_along
        parsed["remaining_route_km"] = round(max(0.0, total_km - dist_along), 2)
        parsed["total_route_km"] = total_km
        parsed["in_corridor"] = dist_from_route <= corridor
        results.append(parsed)

    # Sort strictly by approximate position along the route (origin -> destination)
    results.sort(key=lambda s: (s["distance_along_route_km"], s["distance_from_route_km"], s["name"]))
    if use_cache:
        _ROUTE_STATION_CACHE[cache_key] = list(results)
    return results


def build_google_maps_nav_url(lat: float, lng: float, name: str = "") -> str:
    """Build a direct external Google Maps directions URL for a station."""
    return f"https://www.google.com/maps/dir/?api=1&destination={lat:.6f},{lng:.6f}"


# ---------------------------------------------------------------------------
# Google Places API (New): Autocomplete + Route-Wide EV & Fuel Discovery
# ---------------------------------------------------------------------------

PLACES_AUTOCOMPLETE_URL = "https://places.googleapis.com/v1/places:autocomplete"


def google_places_autocomplete(
    query: str,
    api_key: str | None = None,
    origin: tuple[float, float] | None = None,
    timeout: int = 8,
) -> list[dict[str, Any]]:
    """Fetch place predictions via Google Places API (New) Autocomplete."""
    clean = (query or "").strip()
    if len(clean) < 3:
        return []
    key = (api_key if api_key is not None else get_google_maps_api_key()).strip()
    if not key:
        raise MapServiceError("GOOGLE_MAPS_API_KEY is not configured.")

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
    }
    body: dict[str, Any] = {
        "input": clean,
        "includedRegionCodes": ["in"],
    }
    if origin is not None:
        body["origin"] = {"latitude": origin[0], "longitude": origin[1]}
    try:
        resp = requests.post(PLACES_AUTOCOMPLETE_URL, json=body, headers=headers, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise MapServiceError(f"Google Places Autocomplete failed: {exc}") from exc

    preds: list[dict[str, Any]] = []
    for item in payload.get("suggestions") or []:
        pred = item.get("placePrediction") or {}
        text = ((pred.get("text") or {}).get("text") or "").strip()
        place_id = str(pred.get("placeId", "")).strip()
        if text:
            preds.append({"place_id": place_id, "formatted_address": text, "distance_km": None})
    return preds


def google_find_stations_along_route(
    route_coords: list[tuple[float, float]],
    corridor_km: float = 5.0,
    sample_interval_km: float = 6.0,
    api_key: str | None = None,
    include_outside_corridor: bool = False,
    timeout: int = 12,
) -> list[dict[str, Any]]:
    """Discover EV charging & fuel stations along the route via Google Places API (New)."""
    key = (api_key if api_key is not None else get_google_maps_api_key()).strip()
    if not key:
        raise MapServiceError("GOOGLE_MAPS_API_KEY is not configured.")
    if not route_coords:
        return []

    corridor = max(0.5, float(corridor_km))
    radius_m = float(min(50000, max(1000, corridor * 1000)))
    samples = sample_route_points(route_coords, interval_km=sample_interval_km, max_samples=6)

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,places.location,"
            "places.types,places.regularOpeningHours,places.rating,places.nationalPhoneNumber"
        ),
    }

    seen_ids: set[str] = set()
    results: list[dict[str, Any]] = []
    last_err: Exception | None = None

    for lat, lng in samples:
        body = {
            "includedTypes": ["electric_vehicle_charging_station", "gas_station"],
            "maxResultCount": 20,
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lng},
                    "radius": radius_m,
                }
            },
        }
        try:
            resp = requests.post(PLACES_NEARBY_URL, json=body, headers=headers, timeout=timeout)
            resp.raise_for_status()
            places = (resp.json() or {}).get("places") or []
        except requests.RequestException as exc:
            last_err = exc
            continue

        for p in places:
            pid = str(p.get("id", "")).strip()
            if not pid or pid in seen_ids:
                continue
            loc = p.get("location") or {}
            plat, plng = loc.get("latitude"), loc.get("longitude")
            if plat is None or plng is None:
                continue
            seen_ids.add(pid)
            types = p.get("types") or []
            is_ev = "electric_vehicle_charging_station" in types
            name = (p.get("displayName") or {}).get("text", "EV Charging Station" if is_ev else "Fuel Station")
            hours_list = (p.get("regularOpeningHours") or {}).get("weekdayDescriptions") or []
            dist_off, dist_along, total_km = distance_and_position_along_route((float(plat), float(plng)), route_coords)
            if not include_outside_corridor and dist_off > corridor:
                continue
            results.append(
                {
                    "station_uid": f"gplace:{pid}",
                    "name": name,
                    "category": "EV Charging" if is_ev else "Petrol Pump",
                    "categories": ["EV Charging"] if is_ev else ["Petrol Pumps"],
                    "has_diesel": False,
                    "operator": "Google Places",
                    "address": p.get("formattedAddress", "See map pin for exact location"),
                    "lat": float(plat),
                    "lng": float(plng),
                    "opening_hours": "; ".join(hours_list[:2]) if hours_list else "Not provided",
                    "phone": p.get("nationalPhoneNumber") or "Not provided",
                    "rating": p.get("rating"),
                    "connector_types": "Not specified",
                    "charging_power": "Not specified",
                    "fuel_types": "Not specified (confirm at station)" if not is_ev else "N/A",
                    "distance_from_route_km": dist_off,
                    "distance_along_route_km": dist_along,
                    "remaining_route_km": round(max(0.0, total_km - dist_along), 2),
                    "total_route_km": total_km,
                    "in_corridor": dist_off <= corridor,
                    "live_info_note": "Live fuel prices & charger availability are not provided by Google Places.",
                }
            )

    if not results and last_err is not None:
        raise MapServiceError(f"Google Places route search failed: {last_err}") from last_err

    results.sort(key=lambda s: (s["distance_along_route_km"], s["distance_from_route_km"], s["name"]))
    return results

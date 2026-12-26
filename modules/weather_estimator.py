"""Features 3 & 5: Live Open-Meteo Weather Badge & Trip Cost/Battery Estimator."""

from __future__ import annotations

import math
import time
from datetime import datetime
from typing import Any

import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
_WEATHER_CACHE: dict[tuple[float, float], tuple[float, dict[str, Any]]] = {}

WMO_WEATHER_MAP: dict[int, tuple[str, str]] = {
    0: ("Clear", "☀️"),
    1: ("Mainly Clear", "🌤️"),
    2: ("Partly Cloudy", "⛅"),
    3: ("Cloudy", "☁️"),
    45: ("Fog", "🌫️"),
    48: ("Depositing Rime Fog", "🌫️"),
    51: ("Light Drizzle", "🌦️"),
    53: ("Drizzle", "🌦️"),
    55: ("Heavy Drizzle", "🌧️"),
    61: ("Light Rain", "🌧️"),
    63: ("Rain", "🌧️"),
    65: ("Heavy Rain", "⛈️"),
    71: ("Light Snow", "❄️"),
    73: ("Snow", "❄️"),
    75: ("Heavy Snow", "❄️"),
    80: ("Rain Showers", "🌦️"),
    81: ("Moderate Showers", "🌧️"),
    82: ("Violent Showers", "⛈️"),
    95: ("Thunderstorm", "⛈️"),
    96: ("Thunderstorm + Hail", "⛈️"),
    99: ("Severe Thunderstorm", "⛈️"),
}


def map_wmo_code(code: int | None) -> tuple[str, str]:
    """Map an Open-Meteo WMO weather code to ``(condition_label, icon)``."""
    if code is None:
        return ("Unknown", "🌡️")
    return WMO_WEATHER_MAP.get(int(code), ("Variable Conditions", "🌤️"))


def build_weather_advisory(
    weather_code: int,
    wind_kmh: float,
    precipitation_mm: float,
) -> str | None:
    """Return an informational safety advisory when conditions may affect riders."""
    if weather_code >= 95:
        return "⚠️ Thunderstorm reported nearby — consider delaying your ride or taking shelter."
    if weather_code in (65, 82) or precipitation_mm >= 4.0:
        return "🌧️ Heavy rain reported — wet roads reduce braking grip; ride cautiously."
    if precipitation_mm > 0.2 or weather_code in (51, 53, 55, 61, 63, 80, 81):
        return "🌦️ Light precipitation reported — carry rain gear and maintain safe stopping distance."
    if wind_kmh >= 35.0:
        return f"💨 Strong wind ({wind_kmh:.1f} km/h) reported — watch for crosswinds on open roads."
    return None


def fetch_live_weather(
    lat: float,
    lng: float,
    ttl_seconds: int = 600,
    timeout: int = 8,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch current weather from Open-Meteo (free, no API key) with TTL caching."""
    cache_key = (round(float(lat), 3), round(float(lng), 3))
    now_ts = time.time()

    if not force_refresh and cache_key in _WEATHER_CACHE:
        cached_at, cached_data = _WEATHER_CACHE[cache_key]
        if now_ts - cached_at <= ttl_seconds:
            return {**cached_data, "from_cache": True}

    params = {
        "latitude": float(lat),
        "longitude": float(lng),
        "current": "temperature_2m,precipitation,weather_code,wind_speed_10m",
        "timezone": "auto",
    }
    try:
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        if cache_key in _WEATHER_CACHE:
            _, stale_data = _WEATHER_CACHE[cache_key]
            return {
                **stale_data,
                "from_cache": True,
                "is_stale": True,
                "error": f"Live refresh failed (showing stale cache): {exc}",
            }
        raise RuntimeError(f"Weather service unavailable: {exc}") from exc

    cur = payload.get("current") or {}
    code = int(cur.get("weather_code", 0) or 0)
    temp_c = float(cur.get("temperature_2m", 0.0) or 0.0)
    wind_kmh = float(cur.get("wind_speed_10m", 0.0) or 0.0)
    precip_mm = float(cur.get("precipitation", 0.0) or 0.0)
    label, icon = map_wmo_code(code)

    result = {
        "lat": float(lat),
        "lng": float(lng),
        "temperature_c": round(temp_c, 1),
        "wind_speed_kmh": round(wind_kmh, 1),
        "precipitation_mm": round(precip_mm, 2),
        "weather_code": code,
        "condition": label,
        "icon": icon,
        "advisory": build_weather_advisory(code, wind_kmh, precip_mm),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "from_cache": False,
        "is_stale": False,
        "error": None,
    }
    _WEATHER_CACHE[cache_key] = (now_ts, result)
    return result


def estimate_trip_cost_and_battery(
    route_distance_km: float,
    rental_duration_hours: float,
    hourly_rate: float,
    battery_capacity_kwh: float,
    current_battery_pct: float,
    energy_kwh_per_km: float,
    config: dict[str, Any],
    round_trip: bool = False,
) -> dict[str, Any]:
    """Compute EV rental cost vs petrol cab estimate, CO₂ saved, and battery feasibility."""
    dist_one_way = float(route_distance_km)
    if dist_one_way <= 0:
        raise ValueError("Route distance must be greater than 0 km.")
    duration = float(rental_duration_hours)
    if duration <= 0:
        raise ValueError("Rental duration must be greater than 0 hours.")

    effective_dist = round(dist_one_way * (2.0 if round_trip else 1.0), 2)
    ev_rental_cost = round(float(hourly_rate) * duration, 2)

    cab_base = float(config.get("petrol_cab_base_fare", 50.0))
    cab_per_km = float(config.get("petrol_cab_per_km", 18.0))
    cab_min = float(config.get("petrol_cab_min_fare", 80.0))
    est_cab_cost = round(max(cab_min, cab_base + (effective_dist * cab_per_km)), 2)

    savings = round(est_cab_cost - ev_rental_cost, 2)

    # Battery energy math
    cap = max(0.1, float(battery_capacity_kwh))
    pct = min(100.0, max(0.0, float(current_battery_pct)))
    kwh_per_km = max(0.005, float(energy_kwh_per_km))
    reserve_pct = float(config.get("battery_safety_reserve_pct", 15.0))

    available_kwh = round(cap * (pct / 100.0), 3)
    est_range_km = round(available_kwh / kwh_per_km, 1)
    required_kwh = round(effective_dist * kwh_per_km, 3)
    recommended_start_pct = min(100.0, round((required_kwh / cap) * 100.0 + reserve_pct, 1))
    feasible = available_kwh >= required_kwh

    # CO₂ estimate (consistent with Feature 4 baseline)
    petrol_co2 = effective_dist * float(config.get("petrol_car_kg_co2_per_km", 0.171))
    ev_co2 = required_kwh * float(config.get("grid_kg_co2_per_kwh", 0.70))
    net_co2_saved = round(max(0.0, petrol_co2 - ev_co2), 3)

    return {
        "one_way_distance_km": round(dist_one_way, 2),
        "effective_distance_km": effective_dist,
        "round_trip": round_trip,
        "rental_duration_hours": duration,
        "ev_rental_cost": ev_rental_cost,
        "estimated_petrol_cab_cost": est_cab_cost,
        "estimated_savings": savings,
        "ev_is_cheaper": savings >= 0,
        "battery_capacity_kwh": cap,
        "current_battery_pct": pct,
        "available_energy_kwh": available_kwh,
        "estimated_range_km": est_range_km,
        "required_trip_energy_kwh": required_kwh,
        "recommended_start_charge_pct": recommended_start_pct,
        "safety_reserve_pct": reserve_pct,
        "trip_feasible": feasible,
        "estimated_co2_saved_kg": net_co2_saved,
        "cab_assumptions": f"Base ₹{cab_base:.0f} + ₹{cab_per_km:.0f}/km (min ₹{cab_min:.0f}) — estimate only",
    }

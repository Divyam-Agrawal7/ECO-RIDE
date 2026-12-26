"""Feature 4: Carbon Footprint Tracker & Privacy-Safe Green Rider Leaderboard."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pandas as pd

from modules.constants import normalize_id, now_str, parse_datetime
from modules.rentals import generate_next_id


def calculate_carbon_savings(
    distance_km: float,
    energy_kwh_per_km: float,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Compute net operational CO₂ saved for a completed electric-bike trip."""
    dist = max(0.0, float(distance_km))
    kwh_per_km = max(0.0, float(energy_kwh_per_km))
    petrol_factor = float(config.get("petrol_car_kg_co2_per_km", 0.171))
    grid_factor = float(config.get("grid_kg_co2_per_kwh", 0.70))
    method_ver = str(config.get("carbon_methodology_version", "v1-simplified-ev-vs-petrol-car"))

    electricity_kwh = round(dist * kwh_per_km, 4)
    petrol_avoided = round(dist * petrol_factor, 4)
    ev_emissions = round(electricity_kwh * grid_factor, 4)
    net_saved = round(max(0.0, petrol_avoided - ev_emissions), 4)

    return {
        "distance_km": round(dist, 2),
        "electricity_kwh": electricity_kwh,
        "petrol_co2_avoided_kg": petrol_avoided,
        "ev_operational_co2_kg": ev_emissions,
        "net_co2_saved_kg": net_saved,
        "petrol_car_kg_co2_per_km": petrol_factor,
        "grid_kg_co2_per_kwh": grid_factor,
        "methodology_version": method_ver,
    }


def record_trip_green_impact_once(
    green_log: list[dict[str, Any]],
    booking: dict[str, Any],
    distance_km: float,
    energy_kwh_per_km: float,
    config: dict[str, Any],
    distance_source: str = "estimated",
) -> dict[str, Any]:
    """Record environmental impact once for a completed booking (excludes cancelled/active)."""
    if str(booking.get("status", "")).strip() != "Completed":
        return {"skipped": True, "reason": "Only Completed bookings count toward Green Impact."}

    target_bid = normalize_id(booking.get("booking_id", "")).lower()
    for existing in green_log:
        if normalize_id(existing.get("booking_id", "")).lower() == target_bid:
            return {"skipped": True, "reason": "Impact already recorded for this booking.", "entry": existing}

    calc = calculate_carbon_savings(distance_km, energy_kwh_per_km, config)
    imp_id = generate_next_id(green_log, "impact_id", "GRN-", start=1001)
    entry = {
        "impact_id": imp_id,
        "booking_id": booking["booking_id"],
        "customer_id": booking["customer_id"],
        "bike_id": booking["bike_id"],
        "trip_date": str(booking.get("start_time", now_str()))[:10],
        "distance_source": distance_source,
        **calc,
        "recorded_at": now_str(),
    }
    green_log.append(entry)
    return {"skipped": False, "entry": entry}


def _privacy_safe_alias(full_name: str, customer_id: str) -> str:
    """Return a privacy-safe leaderboard alias (first name + last initial, never phone/email)."""
    parts = (full_name or "").replace("[DEMO]", "").strip().split()
    if not parts:
        return f"Rider {customer_id[-4:]}"
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[-1][0].upper()}."


def _milestone_badge(co2_kg: float) -> str:
    if co2_kg >= 50.0:
        return "🌍 Eco Champion"
    if co2_kg >= 20.0:
        return "🌳 Forest Guardian"
    if co2_kg >= 5.0:
        return "🌿 Green Commuter"
    if co2_kg > 0:
        return "🌱 Eco Starter"
    return "—"


def get_customer_green_impact(green_log: list[dict[str, Any]], customer_id: str) -> dict[str, Any]:
    """Compute lifetime and current-month environmental impact for one customer."""
    target = normalize_id(customer_id).lower()
    cur_month = datetime.now().strftime("%Y-%m")
    mine = [e for e in green_log if normalize_id(e.get("customer_id", "")).lower() == target]

    total_co2 = round(sum(float(e.get("net_co2_saved_kg", 0.0)) for e in mine), 2)
    total_km = round(sum(float(e.get("distance_km", 0.0)) for e in mine), 2)
    total_petrol_avoided = round(sum(float(e.get("petrol_co2_avoided_kg", 0.0)) for e in mine), 2)
    month_co2 = round(
        sum(float(e.get("net_co2_saved_kg", 0.0)) for e in mine if str(e.get("trip_date", "")).startswith(cur_month)),
        2,
    )
    return {
        "total_co2_saved_kg": total_co2,
        "monthly_co2_saved_kg": month_co2,
        "total_distance_km": total_km,
        "total_petrol_avoided_kg": total_petrol_avoided,
        "completed_eco_trips": len(mine),
        "badge": _milestone_badge(total_co2),
    }


def get_fleet_green_impact(green_log: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate fleet-wide Green Impact totals and monthly trend for Admin Analytics."""
    if not green_log:
        return {
            "total_km": 0.0,
            "total_eco_trips": 0,
            "total_net_co2_saved_kg": 0.0,
            "avg_co2_per_trip_kg": 0.0,
            "monthly_df": pd.DataFrame(columns=["month", "eco_trips", "distance_km", "co2_saved_kg"]),
        }

    total_km = round(sum(float(e.get("distance_km", 0.0)) for e in green_log), 2)
    total_co2 = round(sum(float(e.get("net_co2_saved_kg", 0.0)) for e in green_log), 2)
    monthly: dict[str, dict[str, Any]] = {}
    for e in green_log:
        m = str(e.get("trip_date", ""))[:7]
        if len(m) != 7:
            continue
        row = monthly.setdefault(m, {"month": m, "eco_trips": 0, "distance_km": 0.0, "co2_saved_kg": 0.0})
        row["eco_trips"] += 1
        row["distance_km"] = round(row["distance_km"] + float(e.get("distance_km", 0.0)), 2)
        row["co2_saved_kg"] = round(row["co2_saved_kg"] + float(e.get("net_co2_saved_kg", 0.0)), 2)

    monthly_df = pd.DataFrame([monthly[k] for k in sorted(monthly.keys())]) if monthly else pd.DataFrame(columns=["month", "eco_trips", "distance_km", "co2_saved_kg"])
    return {
        "total_km": total_km,
        "total_eco_trips": len(green_log),
        "total_net_co2_saved_kg": total_co2,
        "avg_co2_per_trip_kg": round(total_co2 / len(green_log), 2),
        "monthly_df": monthly_df,
    }


def get_green_rider_leaderboard(
    green_log: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    period: str = "all_time",
) -> pd.DataFrame:
    """Rank top riders by net CO₂ saved using privacy-safe aliases (no phone/email)."""
    cols = ["rank", "rider", "co2_saved_kg", "distance_km", "eco_trips", "badge"]
    if not green_log:
        return pd.DataFrame(columns=cols)

    now = datetime.now()
    cutoff = None
    if period == "weekly":
        cutoff = (now - timedelta(days=7)).date()
    elif period == "monthly":
        cutoff = (now - timedelta(days=30)).date()

    cust_map = {normalize_id(c.get("customer_id", "")).lower(): c for c in customers}
    agg: dict[str, dict[str, Any]] = {}

    for e in green_log:
        if cutoff is not None:
            try:
                td = parse_datetime(str(e.get("trip_date", ""))).date()
                if td < cutoff:
                    continue
            except ValueError:
                continue
        cid = normalize_id(e.get("customer_id", ""))
        key = cid.lower()
        cust = cust_map.get(key, {})
        alias = _privacy_safe_alias(str(cust.get("full_name", "")), cid)
        row = agg.setdefault(key, {"rider": alias, "co2_saved_kg": 0.0, "distance_km": 0.0, "eco_trips": 0})
        row["co2_saved_kg"] += float(e.get("net_co2_saved_kg", 0.0))
        row["distance_km"] += float(e.get("distance_km", 0.0))
        row["eco_trips"] += 1

    if not agg:
        return pd.DataFrame(columns=cols)

    ranked = sorted(agg.values(), key=lambda x: (-x["co2_saved_kg"], -x["distance_km"], x["rider"]))
    rows = []
    for idx, r in enumerate(ranked, start=1):
        co2 = round(r["co2_saved_kg"], 2)
        rows.append(
            {
                "rank": idx,
                "rider": r["rider"],
                "co2_saved_kg": co2,
                "distance_km": round(r["distance_km"], 2),
                "eco_trips": r["eco_trips"],
                "badge": _milestone_badge(co2),
            }
        )
    return pd.DataFrame(rows, columns=cols)
